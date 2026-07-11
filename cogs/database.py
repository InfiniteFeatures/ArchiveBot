from __future__ import annotations
import json
import os
import pickle
import subprocess
import sys
import time
import discord
import unicodedata
from typing import Iterator
from io import BytesIO
from itertools import chain
from math import ceil
from zipfile import ZipFile
from discord.ext import commands
from PIL import Image
from fuzzywuzzy import fuzz
from aiohttp import ClientConnectionError

TESTING_GUILD = discord.Object(id=431162393993936917)
OWNER = discord.Object(id=207675792434397194)
ARCHIVE_COLOUR = 0xCABBE5
MTK_COLOUR = 0xED008C
TOC_FOLDER = "mtk/toc"
ROLES = ["tester", "Boss", "Kirara", "Technician", "Archivist"]
MAGS = ["Kirara", "Max", "Forward", "Carat"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
ICONS = {
    "Kirara": "https://i.imgur.com/DDofT35.png",
    "Max": "https://i.imgur.com/oQ9TSd4.png",
    "Carat": "https://i.imgur.com/xdDK6p0.png",
    "Forward": "https://i.imgur.com/tX9IdXC.png"
}
PING_ROLES = {
    "Kirara": 1078856833613181039,
    "Max": 1078856786070732931,
    "Carat": 1078856809235886091,
    "Forward": 1078856700636958821
}
MONTH_MAP = {
    1: "January",
    2: "February",
    3: "March",
    4: "April",
    5: "May",
    6: "June",
    7: "July",
    8: "August",
    9: "September",
    10: "October",
    11: "November",
    12: "December",
    "January": 1,
    "February": 2,
    "March": 3,
    "April": 4,
    "May": 5,
    "June": 6,
    "July": 7,
    "August": 8,
    "September": 9,
    "October": 10,
    "November": 11,
    "December": 12,
    "Jan": 1,
    "Feb": 2,
    "Mar": 3,
    "Apr": 4,
    "Jun": 6,
    "Jul": 7,
    "Aug": 8,
    "Sep": 9,
    "Oct": 10,
    "Nov": 11,
    "Dec": 12
}

def nkfd_plus(input_str: str):
    nfkd_form = unicodedata.normalize('NFKD', input_str)
    return u"".join([c for c in nfkd_form if not unicodedata.combining(c)])

def normalize(s: str):
    return nkfd_plus(nkfd_plus(s).casefold())

def parse_range(rng: str) -> range:
    parts = rng.split('-')
    if not (1 <= len(parts) <= 2):
        raise ValueError("Bad range: '%s'" % (rng,))
    parts = [int(p) for p in parts]
    start = parts[0]
    end = start if len(parts) == 1 else parts[1]
    if start > end:
        end, start = start, end
    return range(start, end + 1)

def parse_range_list(rngs: str) -> list[int]:
    return sorted(set(chain(*[parse_range(rng) for rng in rngs.split(',')])))

class Issue:
    def __init__(self, *, blob: str="", mag: str="", year: int=0, month: int=0):
        if not blob == "":
            blob = blob.split('_')
            if len(blob) == 4:
                mag = blob[1]
                magf = '_'.join(blob[0:2])
                year = int(blob[2])
                month = int(blob[3])
            elif len(blob) == 3:
                mag = magf = blob[0]
                year = int(blob[1])
                month = int(blob[2])
        else:
            if not mag.startswith("Kirara"):
                magf = "Kirara_" + mag
            else:
                magf = mag
        if year < 2000:
            year += 2000
        self.mag = mag
        self.magf = magf
        self.year = year
        self.month = month

    def mag_full(self) -> str:
        if not self.mag.startswith("Kirara"):
            return "Kirara " + self.mag
        return self.mag
    
    def toc_path(self) -> str:
        return os.path.join(TOC_FOLDER, f"{self}.json")
    
    def toc_exists(self) -> bool:
        return os.path.isfile(self.toc_path())
    
    def toc(self) -> list:
        if not self.toc_exists():
            return None
        with open(self.toc_path()) as f:
            toc = json.load(f)
        return toc

    def str_short(self) -> str:
        return '_'.join([self.mag, str(self.year), str(self.month) if self.month > 9 else f'0{self.month}'])

    def __str__(self):
        return '_'.join([self.magf, str(self.year), str(self.month) if self.month > 9 else f'0{self.month}'])

    def __eq__(self, other: Issue):
        if not isinstance(other, Issue): return NotImplemented
        return self.mag == other.mag and self.year == other.year and self.month == other.month

    def __hash__(self):
        return hash((self.mag, self.year, self.month))

class Database(commands.Cog):
    series = {}
    issues_set: set[Issue] = []
    thumb_urls = {}
    ext = [".png", ".jpeg", ".jpg"]
    root = "manga/raw"
    thumb_file = "mtk/thumb_urls.db"
    series_file = "mtk/aliases.json"
    get_running = False
    current_ip = ""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

        if not sys.platform.startswith('linux'):
            self.root = "S:/Documents/Manga/FUZ Rips/RAW"

        self.load_thumbs()
        self.load_series()

    @property
    def alias_list(self) -> Iterator[str]:
        for alias in chain.from_iterable(s["aliases"] for s in self.series):
            yield alias

    def load_thumbs(self):
        try:
            with open(self.thumb_file, "rb") as data:
                try:
                    self.thumb_urls = pickle.load(data)
                except EOFError:
                    self.thumb_urls = {}
        except FileNotFoundError:
            self.thumb_urls = {}
            self.save_thumbs()

    def load_series(self):
        with open(self.series_file, "rt", encoding='utf-8') as aliases:
            self.series = json.load(aliases)
        self.issues_set = {Issue(blob=i) for i in chain.from_iterable(s["issues"] for s in self.series)}

    def save_thumbs(self):
        with open(self.thumb_file, "wb") as data:
            pickle.dump(self.thumb_urls, data)

    def save_series(self):
        with open(self.series_file, "wt", encoding='utf-8') as file:
            json.dump(self.series, file, indent=2)
        self.load_series()

    def get_series_by_alias(self, alias: str) -> dict:
        a_low = alias.lower()
        for s in self.series:
            if a_low in s["aliases"]:
                return s
        return None

    def search_series(self, query: str, count: int) -> list[tuple[str, int]]:
        query = normalize(query)
        results = []
        for alias in self.alias_list:
            results.append((alias, fuzz.token_set_ratio(query, normalize(alias))))
        results.sort(key=lambda r: r[1], reverse=True)
        for i in range(count):
            series = self.get_series_by_alias(results[i][0])["series"]
            deltarget = []
            for j in range(i + 1, len(results)):
                if self.get_series_by_alias(results[j][0])["series"] == series:
                    deltarget.append(results[j])
            for val in deltarget:
                results.remove(val)
        return results

    async def make_thumbnails(self, res: discord.abc.Messageable):
        for mag in os.listdir(self.root):
            for issue in os.listdir(os.path.join(self.root, mag)):
                if issue in [*self.thumb_urls]:
                    continue

                base = os.path.join(self.root, mag, issue)
                img = Image.open(os.path.join(base, sorted(os.listdir(base))[0]))
                img.thumbnail((img.width*0.3, img.height*0.3))
                with BytesIO() as temp:
                    img.save(temp, format="PNG")
                    temp.seek(0)
                    tempf = discord.File(temp, "cover.png")
                    msg = await res.send(file=tempf)
                url = msg.attachments[0].url
                self.thumb_urls[issue] = url
        self.save_thumbs()

    def generate_aliases(self):
        with open(self.series_file, "rt") as file:
            aliases = json.load(file)

        read = []

        for filename in os.listdir(TOC_FOLDER):
            with open(f"{TOC_FOLDER}/{filename}") as file:
                toc = json.load(file)
            s = [g["series"] for g in aliases]
            for chapter in toc:
                if chapter["name"] not in s:
                    series = {"series": chapter["name"],
                            "aliases": [
                                chapter["name"].lower()
                            ],
                            "issues": [],
                            "mags": []}
                    aliases.append(series)
                    s.append(chapter["name"])
                else:
                    series = aliases[s.index(chapter["name"])]
                    if "issues" not in [*series]:
                        series["issues"] = []
                    if "mags" not in [*series]:
                        series["mags"] = []
                cleanname = chapter["name"].lower().translate({
                    ord('!'): None,
                    ord('?'): None,
                    ord(','): None,
                    ord(':'): None
                })
                if cleanname.endswith('.'):
                    cleanname = cleanname[:-1]
                if cleanname not in series["aliases"]:
                    series["aliases"].append(cleanname)
                if filename[:-5] not in series["issues"]:
                    series["issues"].append(filename[:-5])
                p = filename[:-5].split('_')
                if len(p) > 3:
                    mag = p[1]
                else:
                    mag = p[0]
                if mag not in series["mags"]:
                    series["mags"].append(mag)
                if series["series"] not in read:
                    read.append(series["series"])

        delete = []
        for a in aliases:
            if a["series"] not in read:
                delete.append(a)
                continue
            a["issues"].sort(key=lambda i: i[-7:], reverse=True)
        for a in delete:
            aliases.remove(a)

        aliases.sort(key=lambda g: g["series"])

        with open(self.series_file, 'wt') as file:
            json.dump(aliases, file, indent=2, ensure_ascii=False)
        self.load_series()

    async def upload_chapters(self, res: discord.abc.Messageable, filesize_limit: int, chapters: list[tuple[str, str]], series: str = None) -> int:        
        fetched = 0
        for num, chapter in enumerate(chapters):
            iss, page_range = chapter
            try:
                pages = parse_range_list(page_range)
            except ValueError:
                await res.send(f"Couldn't get the pages for `{page_range}`, invalid page range.")
                continue

            issue = Issue(blob=iss)
            folder = os.path.join(self.root, issue.magf, iss)
            last = len(os.listdir(folder))
            head = os.listdir(folder)[0]
            ext = head[head.index('.'):]
            if len(pages) == 1 and pages[0] > last:
                await res.send(f"The requested page is out of range. Getting the last page: `{last}`")
                pages[0] = last
            pages = [os.path.join(folder, f"{iss}_{(4-len(str(p)))*'0'}{p}{ext}") for p in pages if p <= last]
            if len(pages) == 0:
                await res.send(f"The requested range didn't return any valid pages. The last page is `{last}`")
                continue
            size = 0
            for page in pages:
                if os.path.isfile(page):
                    size += os.path.getsize(page)
                else:
                    pages.remove(page)
            size = size*1.001

            if series:
                fname = series.translate({ord(' '): '_',
                                          ord('!'): None,
                                          ord('?'): None,
                                          ord('/'): None,
                                          ord('\''): '_',
                                          ord('.'): None})
            else:
                fname = "Pages"

            numbered = ""
            if len(chapters) > 1:
                numbered = f"_{num+1}"

            file_name = f"{iss}_{fname}{numbered}.zip"

            if size > filesize_limit:
                split_part = ceil(size / filesize_limit)
                split_size = ceil(size / split_part)

                msg = await res.send(
                    content=f"Note: Since the file size limit in this server is {filesize_limit/1048576}mb, "
                            f"your file will be split into {split_part} parts.")

                page_files = ""
                for page in pages:
                    page_files += f"\"./{page}\" "

                cmd_7z = f"7z a -v{str(split_size)}b -y {file_name} {page_files}-mx0"
                subprocess.call(cmd_7z, shell=True)

                for i in range(split_part):
                    path = '{}.{:03d}'.format(file_name, i + 1)
                    file = discord.File(path)
                    await res.send(file=file)
                    os.remove(path)
                await msg.delete()
            elif len(pages) > 1:
                with ZipFile(file_name, 'w') as zipObj:
                    for page in pages:
                        zipObj.write(page, os.path.basename(page))
                file = discord.File(file_name)
                await res.send(file=file)
                os.remove(file_name)
            else:
                file = discord.File(pages[0])
                await res.send(file=file)
            fetched += 1
        return fetched

    async def update(self, ctx: commands.Context):
        msg = await ctx.send("Starting up update <a:loading:611824314995703829>")
        print("Updating")
        current_toc = os.listdir(TOC_FOLDER)
        knownissues = tuple(t[:-5] for t in current_toc)

        filelist = []
        for root, folders, files in os.walk(self.root):
            skip = False
            for folder in folders:
                if folder.endswith(knownissues):
                    filelist.append(os.path.join(root, folder))
                else:
                    skip = True
            if not skip:
                for file in files:
                    filelist.append(os.path.join(root, file))
        filelist = sorted(filelist)
        lasttime = time.time()
        knownfolder = True
        currfolder = ""
        newfiles = []
        done = False
        msgtext = msg.content
        cmd_sync = f"sync_files {self.current_ip}"
        cmd_cleanup = "cleanup_mtk"
        with subprocess.Popen(cmd_sync, shell=True, stderr=subprocess.PIPE, bufsize=1, universal_newlines=True) as p:
            for line in p.stderr:
                print(line, end=None)
                if not done:
                    if line.startswith("FINISHED"):
                        done = True
                        print("FINISHED")
                        await msg.edit(content="Finishing up <a:loading:611824314995703829>")
                        continue
                    elif line.find('.listing’ saved') != -1 and (currfolder in filelist or not knownfolder):
                        newfiles = []
                        with open(os.path.join(currfolder, '.listing'), "r") as listing:
                            for lline in listing:
                                newfiles.append(os.path.join(currfolder, lline[lline.index('Kir'):-1]))
                    elif line.startswith("==> CWD") and len(line.split('/')) > 2:
                        currfolder = self.root + line[12:line.index(' ', 12)]
                        if currfolder in filelist:
                            knownfolder = True
                            totalpercent = round((filelist.index(currfolder)/len(filelist))*100, 2)
                            msgtext = f"Checking files - {totalpercent}% <a:loading:611824314995703829>"
                        else:
                            knownfolder = False
                    elif line.startswith("File ‘"):
                        currfile = line[line.index('manga'):line.index('’')]
                        totalpercent = round((filelist.index(currfile)/len(filelist))*100, 2)
                        msgtext = f"Checking files - {totalpercent}% <a:loading:611824314995703829>"
                    elif line.startswith("--") and any(e in line for e in self.ext):
                        currfile = os.path.join(self.root, line[line.index('Kir'):-1])
                        if knownfolder:
                            msgtext = f"Updating file - `{currfile.split('/')[-1]}` <a:loading:611824314995703829>"
                        else:
                            msgtext = (f"Downloading new files - {newfiles.index(currfile)}/"
                                       f"{len(newfiles)} <a:loading:611824314995703829>")
                    if time.time() - lasttime > 1.5 and msg.content != msgtext:
                        try:
                            await msg.edit(content=msgtext)
                        except ClientConnectionError as err:
                            print(f"{type(err)} :: {err}", file=sys.stderr)
                            continue
                        lasttime = time.time()

        if p.returncode == 1:
            await msg.edit(content="The update failed, connection timed out.")
            return
        subprocess.call(cmd_cleanup, shell=True)
        new_toc = os.listdir(TOC_FOLDER)
        self.generate_aliases()
        await msg.edit(content="Update completed.")
        if sorted(current_toc) == sorted(new_toc):
            await msg.edit(content="Update completed. No new issue.")
            return
        new_iss = [Issue(blob=i[0:-5]) for i in new_toc if i not in current_toc]
        msgtext = f"Update completed! New issue{'s' if len(new_iss) > 1 else ''}: **"
        await self.notify(ctx, new_iss, msgtext)
        await self.make_thumbnails(ctx)

    async def refresh(self, ctx: commands.Context):
        msg = await ctx.send("Refreshing metadata <a:loading:611824314995703829>")
        print("Refreshing")
        current_toc = os.listdir(TOC_FOLDER)
        cmd_sync = f"sync_toc {self.current_ip}"
        cmd_cleanup = "cleanup_mtk"
        returncode = subprocess.call(cmd_sync, shell=True)
        if returncode == 1:
            await msg.edit(content="Couldn't refresh metadata, connection timed out.")
        subprocess.call(cmd_cleanup, shell=True)
        new_toc = os.listdir(TOC_FOLDER)
        self.generate_aliases()
        await msg.edit(content="Refresh completed.")
        if sorted(current_toc) != sorted(new_toc):
            new_iss = [Issue(blob=i[0:-5]) for i in new_toc if i not in current_toc]
            msgtext = f"New issue{'s' if len(new_iss) > 1 else ''}: **"
            await self.notify(ctx, new_iss, msgtext)
            await self.make_thumbnails(ctx)
            
    async def notify(self, ctx: commands.Context, new_iss: list[Issue], msgtext: str):
        magset = set()
        for i, issue in enumerate(new_iss):
            magset.add(issue.mag)
            msgtext += f"{issue.mag} {MONTH_MAP[issue.month]} {issue.year}"
            if i < len(new_iss) - 1:
                msgtext += ", "
        msgtext += "**"
        msgpings = ""
        roleset: set[discord.Role] = set()
        for mag in magset:
            role = ctx.guild.get_role(PING_ROLES[mag])
            if role is not None:
                roleset.add(role)
                msgpings += f"{role.mention} "
        if len(roleset) > 0:
            msgtext += f"\n{msgpings}"
            for role in roleset:
                await role.edit(mentionable=True)
        await ctx.send(msgtext)
        for role in roleset:
            await role.edit(mentionable=False)


async def setup(bot: commands.Bot):
    await bot.add_cog(Database(bot))
