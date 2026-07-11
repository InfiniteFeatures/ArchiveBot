from discord.ext import commands
import discord
import asyncio
import os
import json
import sys
import traceback
from math import ceil
from itertools import chain, product
from cogs.database import ROLES, MAGS, ICONS, MONTH_MAP, ARCHIVE_COLOUR, MTK_COLOUR, Issue, Database

class Kirara_Text(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    def db(self) -> Database:
        db = self.bot.get_cog("Database")
        if db != None:
            return db
        raise LookupError("Database cog not found.")

    @commands.command(
        name="make_thumb",
        aliases=['mt']
    )
    @commands.is_owner()
    async def mk_thumb_command(self, ctx: commands.Context):
        await self.db().make_thumbnails(ctx)

    @commands.command(
        name="set_ip"
    )
    @commands.is_owner()
    async def set_ip(self, ctx: commands.Context, ip: str):
        self.db().current_ip = ip
        await ctx.send(f"Syncing IP set to {ip}")

    @commands.command(
        name="reset_get"
    )
    @commands.is_owner()
    async def reset_get(self, ctx: commands.Context):
        self.db().get_running = False
        await ctx.send(f"Running flag reset.")

    @commands.group(
        name="mtk",
        invoke_without_command=True
    )
    @commands.guild_only()
    async def mtk_command(self, ctx: commands.Context, *, arg: str=""):
        msg = None

        series = self.db().get_series_by_alias(arg.lower())
        series_mode = False
        if series:
            issues = list(map(lambda b: Issue(blob=b), series["issues"]))
            issue = issues[0]
            series_mode = True
        else:
            mag = year = month = ""
            args = arg.split(' ')
            args = [a for a in args if a != '']
            if len(args) > 0:
                mag = args[0]
            if len(args) > 1:
                year = args[1]
            if len(args) > 2:
                month = args[2]
            mag = mag.lower().capitalize()
            if mag not in MAGS:
                content = f"Invalid magazine or series: `{arg}`. Showing default explorer."
                embed = discord.Embed(title="__Manga Time Kirara Magazines__",
                                      colour=discord.Colour(MTK_COLOUR),
                                      description="**1** - Manga Time Kirara\n"
                                                  "**2** - Manga Time Kirara Max\n"
                                                  "**3** - Manga Time Kirara Carat\n"
                                                  "**4** - Manga Time Kirara Forward")
                embed.set_thumbnail(url=ICONS["Kirara"])
                embed.set_footer(text="Use '!mtk help' for more info on how to use this command!")

                msg = await (ctx.send(embed=embed) if arg == "" else ctx.send(content=content, embed=embed))
                await msg.add_reaction('1⃣')
                await msg.add_reaction('2⃣')
                await msg.add_reaction('3⃣')
                await msg.add_reaction('4⃣')

                def check(r, u):
                    e = str(r.emoji)
                    return (e.startswith('1⃣') or e.startswith('2⃣') or e.startswith("3⃣") or e.startswith("4⃣")) and \
                        r.message.id == msg.id and not self.bot.user == u

                try:
                    react, user = await self.bot.wait_for('reaction_add', check=check, timeout=30)
                except asyncio.TimeoutError:
                    await msg.clear_reactions()
                    return
                else:
                    if str(react.emoji).startswith("1⃣"):
                        mag = "Kirara"
                    elif str(react.emoji).startswith("2⃣"):
                        mag = "Max"
                    elif str(react.emoji).startswith("3⃣"):
                        mag = "Carat"
                    elif str(react.emoji).startswith("4⃣"):
                        mag = "Forward"
                    await msg.clear_reactions()

            issues = list(map(lambda b: Issue(blob=b), sorted(os.listdir(os.path.join(self.db().root, Issue(mag=mag).magf)), reverse=True)))

            try:
                year = int(year)
            except ValueError:
                year = 0
            if year < 2000:
                year += 2000

            try:
                month = int(month)
            except ValueError:
                month = month.lower().capitalize()
                month = MONTH_MAP[month] if month in [*MONTH_MAP] else 0

            issue = Issue(mag=mag, year=year, month=month)

        issue_mode = issue not in issues or series_mode
        cover_mode = not issue_mode
        p_size = 10
        max_page = len(issues) if cover_mode else ceil(len(issues) / p_size)
        page = issues.index(issue) + 1 if cover_mode else 1

        def draw_ipage_text(p: int):
            start = p_size * (p - 1)
            end = start + p_size

            desc = ""

            if series_mode:
                for iss in issues[start:end]:
                    desc += f"{iss.mag} {MONTH_MAP[int(iss.month)]} {iss.year}"
                    chapters = sum(ch['name'] == series['series'] for ch in iss.toc())
                    if chapters > 1:
                        desc += f"  ({chapters})"
                    desc += "\n"

                em = discord.Embed(title=f"__{series['series']} Chapters__",
                                   colour=discord.Colour(MTK_COLOUR),
                                   description=desc)
            else:
                for iss in issues[start:end]:
                    desc += f"{MONTH_MAP[int(iss.month)]} {iss.year}\n"

                em = discord.Embed(title=f"__Manga Time {issues[start].mag} Issues__",
                                   colour=discord.Colour(MTK_COLOUR),
                                   description=desc)
            em.set_thumbnail(url=ICONS[issues[start].mag])
            em.set_footer(text=f"Page {p}/{max_page} • Click the loop arrow to switch to cover mode")
            return em

        def draw_ipage_cover(p: int):
            iss = issues[p - 1]
            em = discord.Embed(title=f"__Manga Time {iss.mag} {MONTH_MAP[int(iss.month)]} {iss.year} Issue__",
                               colour=discord.Colour(MTK_COLOUR))
            em.set_image(url=self.db().thumb_urls[f"{issues[p - 1]}"])
            em.set_footer(text=f"{p}/{len(issues)} • Click the loop arrow to switch to compact mode")
            return em

        def draw_toc_text():
            desc = "```\n"
            toc = issue.toc()
            width = 46
            for chapter in toc:
                pg = str(chapter['start'])
                line = f"{chapter['name']}..."
                if len(line) + len(pg) < width:
                    line += (width - len(line) - len(pg))*'.'
                elif len(line) + len(pg) > width:
                    lind = line.rindex(' ')
                    line += (width - len(line[lind+1:]) - len(pg))*'.'
                desc += line + pg + ("\n" if toc.index(chapter) < len(toc) - 1 else "")
            desc += "```"

            em = discord.Embed(
                    title=f"__Manga Time {issue.mag} {MONTH_MAP[int(issue.month)]} {issue.year} Issue__",
                    colour=discord.Colour(MTK_COLOUR),
                    description=desc)
            em.set_thumbnail(url=self.db().thumb_urls[f"{issue}"])
            em.set_footer(text="Use '!mtk get' to grab a chapter or click the up arrow to return to issue selection")
            return em

        while True:
            if issue_mode:
                embed = draw_ipage_cover(page) if cover_mode else draw_ipage_text(page)
                if msg is None:
                    msg = await ctx.send(embed=embed)
                else:
                    await msg.edit(embed=embed)

                if max_page != 1:
                    await msg.add_reaction('⬅')
                    await msg.add_reaction('➡')
                await msg.add_reaction('🔄')
                if cover_mode:
                    await msg.add_reaction('⬇')

                def check(r, u):
                    e = str(r.emoji)
                    return ((((e.startswith('⬅') or e.startswith('➡')) and max_page > 1) or
                             e.startswith('🔄') or
                            (cover_mode and e.startswith('⬇'))) and
                            r.message.id == msg.id and not self.bot.user == u)

                while True:
                    try:
                        react, user = await self.bot.wait_for('reaction_add', check=check, timeout=60)
                    except asyncio.TimeoutError:
                        await msg.clear_reactions()
                        return
                    else:
                        if str(react.emoji).startswith('⬅'):
                            page = page - 1 if page - 1 >= 1 else max_page
                        elif str(react.emoji).startswith('➡'):
                            page = page + 1 if page + 1 <= max_page else 1
                        elif str(react.emoji).startswith('🔄'):
                            if cover_mode:
                                cover_mode = False
                                page = ceil(page/p_size)
                                max_page = ceil(len(issues) / p_size)
                                await msg.clear_reactions()
                            else:
                                cover_mode = True
                                page = (page*p_size)-p_size+1
                                max_page = len(issues)
                                await msg.clear_reactions()
                        elif str(react.emoji).startswith('⬇'):
                            issue = issues[page - 1]
                            issue_mode = False
                            await msg.clear_reactions()
                            break

                        embed = draw_ipage_cover(page) if cover_mode else draw_ipage_text(page)
                        await msg.edit(embed=embed)
                        if max_page != 1:
                            await msg.add_reaction('⬅')
                            await msg.add_reaction('➡')
                        await msg.add_reaction('🔄')
                        if cover_mode:
                            await msg.add_reaction('⬇')
            else:
                embed = draw_toc_text()

                if msg is None:
                    msg = await ctx.send(embed=embed)
                else:
                    await msg.edit(embed=embed)

                await msg.add_reaction('⬆')

                def check(r, u):
                    e = str(r.emoji)
                    return e.startswith('⬆') and r.message.id == msg.id and not self.bot.user == u

                while True:
                    try:
                        react, user = await self.bot.wait_for('reaction_add', check=check, timeout=60)
                    except asyncio.TimeoutError:
                        await msg.clear_reactions()
                        return
                    else:
                        if str(react.emoji).startswith('⬆'):
                            issue_mode = True
                            await msg.clear_reactions()
                            break

    @mtk_command.error
    async def mtk_error(self, ctx: commands.Context, error):
        if isinstance(error, commands.NoPrivateMessage):
            await ctx.send("This bot's commands (except `help`) only work inside a server. "
                           "Please use the appropriate channel.")

    @mtk_command.command(
        name="update",
    )
    @commands.is_owner()
    async def mtk_update_command(self, ctx: commands.Context):
        await self.db().update(ctx)

    @mtk_command.command(
        name="refresh",
    )
    @commands.is_owner()
    async def mtk_refresh_command(self, ctx: commands.Context):
        await self.db().refresh(ctx)

    @mtk_command.command(
        name="search",
        aliases=['s']
    )
    @commands.guild_only()
    async def mtk_search_command(self, ctx: commands.Context, *, arg: str=""):
        results = self.db().search_series(arg, 5)

        embed = discord.Embed(title="Search Results",
                              colour=discord.Colour(ARCHIVE_COLOUR),
                              description="Top 5 results shown.\n\n**__Top Match__**")
        embed.set_thumbnail(url=self.bot.user.display_avatar.url)

        name = self.db().get_series_by_alias(results[0][0])["series"]
        value = f"Match: {results[0][1]}%"
        if not name.lower() == results[0][0]:
            value += f" (with *{results[0][0]}*)"

        value += "\n\n----------------------------------\n\n**__Other Matches__**\n\n"

        for res in results[1:5]:
            series = self.db().get_series_by_alias(res[0])['series']
            value += f"{series} - {res[1]}%"
            if not series.lower() == res[0]:
                value += f" (with *{res[0]}*)"
            value += "\n"

        embed.add_field(name=name, value=value)
        await ctx.send(embed=embed)

    @mtk_search_command.error
    async def search_error(self, ctx: commands.Context, error):
        if isinstance(error, commands.NoPrivateMessage):
            await ctx.send("This bot's commands (except `help`) only work inside a server. "
                           "Please use the appropriate channel.")

    @mtk_command.command(
        name="get"
    )
    @commands.guild_only()
    async def mtk_get_command(self, ctx: commands.Context, mag: str, year: str, month:str, *, arg: str):
        if self.db().get_running:
            await ctx.send("There is already a get command running. Please wait for it to finish before issuing more.")
            return
        self.db().get_running = True

        mag = mag.lower().capitalize()
        if mag not in MAGS:
            await ctx.send(f"Invalid magazine: `{mag}`. Use one of: `Kirara`, `Carat`, `Max`, `Forward`.\n"
                           "\nCommand usage:\n`!mtk get <magazine> <year> <month> <series alias>`\n"
                           "`!mtk get <magazine> <year> <month> <page range>`")
            return

        def m_int(val: str) -> int:
            try:
                val = int(val)
            except ValueError:
                if val.lower().capitalize() in [*MONTH_MAP]:
                    val = MONTH_MAP[val.lower().capitalize()]
                else:
                    raise ValueError
            return val

        def parse_range(rng: str, *, m=False) -> range:
            parts = rng.split('-')
            if not (1 <= len(parts) <= 2):
                raise ValueError(f"Bad range: '{rng}'")
            parts = [m_int(p) if m else int(p) for p in parts]
            start = parts[0]
            end = start if len(parts) == 1 else parts[1]
            if start > end:
                end, start = start, end
            return range(start, end + 1)

        years_ranges = year.split(',')
        years = []
        inv = []
        for i in range(len(years_ranges)):
            try:
                years.append(parse_range(years_ranges[i]))
            except ValueError:
                inv.append(years_ranges[i])
        years = sorted(y if y >= 2000 else y + 2000 for y in set(chain(*years)))
        if len(inv) > 0:
            await ctx.send(f"Invalid year range{'s' if len(inv) > 1 else ''}: `{', '.join(i for i in inv)}`, skipping.")

        months_ranges = month.split(',')
        months = []
        inv = []
        for i in range(len(months_ranges)):
            try:
                months.append(parse_range(months_ranges[i], m=True))
            except ValueError:
                inv.append(months_ranges[i])
        months = sorted(set(chain(*months)))
        if len(inv) > 0:
            await ctx.send(f"Invalid month range{'s' if len(inv) > 1 else ''}: `{', '.join(i for i in inv)}`, skipping.")

        dates = list(product(years, months))
        inv:list[str] = []
        packs:list[Issue] = []
        for year, month in dates:
            iss = Issue(mag=mag, year=year, month=month)
            if not iss.toc_exists():
                inv.append(f"{iss}")
                continue
            packs.append(iss)
        if len(inv) > 0:
            if len(inv) > 1:
                br = '\n'
                await ctx.send(f"Missing magazine issues skipped:\n```\n{br.join(i for i in inv)}```")
            else:
                await ctx.send(f"Missing magazine issue skipped: `{inv[0]}`")

        series = self.db().get_series_by_alias(arg.lower())
        if series:
            series = series["series"]
        fetched = 0
        fetch_msg = await ctx.send("Collecting files <a:loading:611824314995703829>")
        for issue in packs:
            iss = str(issue)
            if series:
                toc = issue.toc()
                chapters = []
                for c in toc:
                    if c["name"] == series:
                        chapters.append((iss, f"{c['start']}-{c['end']}"))
                if len(chapters) > 1 and len(packs) < 2:
                    msgwait = await ctx.send(f"There are {len(chapters)} chapters of `{series}` in the `{iss}` issue.\n"
                                             "Please enter the number of the chapter you want to get, or `all`.")

                    def check(m: discord.Message):
                        try:
                            n = int(m.content)
                        except ValueError:
                            if m.content == "all":
                                return m.channel == ctx.channel and m.author == ctx.message.author
                            return False
                        if 0 <= n - 1 < len(chapters):
                            return m.channel == ctx.channel and m.author == ctx.message.author
                        return False

                    try:
                        msg:discord.Message = await self.bot.wait_for('message', check=check, timeout=20)
                    except asyncio.TimeoutError:
                        await msgwait.edit(content=f"**Timed out**\n~~{msgwait.content}~~")
                        continue
                    else:
                        if msg.content != "all":
                            chapters = [(iss, chapters[int(msg.content) - 1][1])]
                elif len(chapters) == 0:
                    await ctx.send(f"There are no chapters of `{series}` in the `{iss}` issue.")
                    continue
            else:
                chapters = [(iss, arg)]
            fetched += await self.db().upload_chapters(ctx, ctx.guild.filesize_limit, chapters, series)
        await fetch_msg.delete()
        if len(packs) > 1 or fetched > 1:
            await ctx.send(f"Packs fetched: {fetched}")
        self.db().get_running = False

    @mtk_get_command.after_invoke
    async def get_after(self, ctx: commands.Context):
        self.db().get_running = False
        for file in os.listdir():
            if ".zip" in file:
                os.remove(file)

    @mtk_get_command.error
    async def get_error(self, ctx: commands.Context, error):
        if isinstance(error, commands.NoPrivateMessage):
            await ctx.send("This bot's commands (except `help`) only work inside a server. "
                           "Please use the appropriate channel.")
        elif isinstance(error, commands.MissingRequiredArgument):
            await ctx.send("The command is missing a required argument.\n\n"
                           "Usage:\n`!mtk get <magazine> <year> <month> <series alias>`\n"
                           "`!mtk get <magazine> <year> <month> <page range>`")
        elif isinstance(error, commands.CommandInvokeError):
            print("CommandInvokeError in command: Get")
            print('Ignoring exception in command {}:'.format(ctx.command), file=sys.stderr)
            exceptionstr = ''.join(traceback.format_exception(type(error), error, error.__traceback__))
            print(exceptionstr, file=sys.stderr)
            if "FileNotFoundError" in exceptionstr:
                await ctx.send("A file system error occured during processing the command. Damn you 7zip.")
            elif "HTTPException" in exceptionstr:
                await ctx.send("Command returned an HTTP exception. The discord servers are probably being fucky.")
            else:
                await ctx.send("There was an unexpected error while processing the command. "
                               "Ping the owner of the bot so she can fix it.")
        else:
            print("Error in command: Get")
            print('Ignoring exception in command {}:'.format(ctx.command), file=sys.stderr)
            traceback.print_exception(type(error), error, error.__traceback__, file=sys.stderr)
            await ctx.send("There was an unexpected error while processing the command. "
                           "Ping the owner of the bot so she can fix it.")
        await self.get_after(ctx)

    @mtk_command.command(
        name="help"
    )
    async def mtk_help_command(self, ctx: commands.Context):
        p1 = discord.Embed(
            title="The Manga Time Kirara Archive",
            colour=discord.Colour(ARCHIVE_COLOUR),
            description="Welcome to the Archive, your one stop for Manga Time Kirara Magazine raws.\n\n"
                        "➤ **Slash Commands**\n◆ Legacy commands\n◆ Mod commands\n--------------------------\n"
                        "Slash commands are the recommended way of using the bot since they're clearer and have a user-friendly UI."
                        "For the old text commands, look at page 2, Legacy Commands."
        )
        p1.set_thumbnail(url=self.bot.user.display_avatar.url)
        p1.set_footer(text="Page 1/3 - Slash Commands")
        p1.add_field(name="/series",
                     value="Usage:\n`/series [<magazine>]`\n\n"
                           "See the series published in certain magazines "
                           "(or all of them) and find what you're looking for.\n"
                           "Magazines: Kirara, Max, Carat, Forward", inline=False)
        p1.add_field(name="/content",
                     value="Usage: `/content [<magazine>] [<year>] [<month>]`\n\n"
                           "See the table of contents of a specific "
                           "magazine issue.", inline=False)
        p1.add_field(name="/chapters",
                     value="Usage: `/chapters <series>`\n\n"
                           "See what chapters of a series are available "
                           "in the archive.", inline=False)
        p1.add_field(name="/get",
                     value="Usage: `/get chapter <series> [<issue>] [<end issue>]`\n"
                           "`/get pages <magazine> <pages> [<issue>] [<end issue>]`\n\n"
                           "Request raw chapters of a series, or pages of a magazine.\n"
                           "Pages can be specified as ranges e.g. '1,3,5-8,14'.", inline=False)
        p1.add_field(name="/list_alias",
                     value="Usage: `/list_alias <series>`\n\n"
                           "Display a list of all the aliases a series has.",
                           inline=False)
        
        p2 = discord.Embed(
            title="The Manga Time Kirara Archive",
            colour=discord.Colour(ARCHIVE_COLOUR),
            description="Welcome to `!mtk`, your one stop for Manga Time Kirara Magazine raws.\n\n"
                        "◆ Slash Commands\n➤ **Legacy commands**\n◆ Mod commands\n--------------------------\n"
                        "The old way to use the bot. Still works but a bit clunky."
        )
        p2.set_thumbnail(url=self.bot.user.display_avatar.url)
        p2.set_footer(text="Page 2/3 - Legacy commands")
        p2.add_field(name="!mtk",
                     value="Usage:\n`!mtk [<magazine>] [<year>] [<month>]`\n"
                           "`!mtk [<series alias>]`\n\n"
                           "Used to browse the Manga Time Kirara magazines and "
                           "find what you're looking for.\n"
                           "Magazines: Kirara, Max, Carat, Forward", inline=False)
        p2.add_field(name="!mtk search",
                     value="Usage: `!mtk search <search query>`\nAlias: `s`\n\n"
                           "Search for a series in particular from an incomplete name. "
                           "Returns the five best matches.", inline=False)
        p2.add_field(name="!mtk get",
                     value="Usage:\n`!mtk get <magazine> <year> <month> <series alias>`\n"
                           "`!mtk get <magazine> <year> <month> <page range>`\n\n"
                           "Request raw pages from the bot, either by specifying a certain "
                           "chapter or from a range in the form e.g. '1,3,5-8,14'. "
                           "You can request multiple years and months by separating "
                           "them with a comma.", inline=False)
        p2.add_field(name="!mtk help",
                     value="Usage: `!mtk help`\n\nThis command!", inline=False)
        p2.add_field(name="!mtk list_series",
                     value="Usage: `!mtk list_series [<magazine>]`\nAlias: `ls`\n\n"
                           "Display a list of all the available series. "
                           "If a magazine is specified, lists all the series in "
                           "that magazine.", inline=False)
        p2.add_field(name="!mtk list_alias",
                     value="Usage: `!mtk list_alias <series alias>`\nAlias: `la`\n\n"
                           "Display a list of all the aliases a series has")

        p3 = discord.Embed(
            title="The Manga Time Kirara Archive",
            colour=discord.Colour(ARCHIVE_COLOUR),
            description="Welcome to `!mtk`, your one stop for Manga Time Kirara Magazine raws.\n\n"
                        "◆ Slash Commands\n◆ Legacy commands\n➤ **Mod commands**\n--------------------------"
        )
        p3.set_thumbnail(url=self.bot.user.display_avatar.url)
        p3.set_footer(text="Page 3/3 - Mod commands")
        p3.add_field(name="!mtk add_alias",
                     value="Usage: `!mtk add_alias <series alias> <new alias>`\nAlias: `aa`\n\n"
                           "Add an alias for a series.")
        p3.add_field(name="!mtk remove_alias",
                     value="Usage:`!mtk remove_alias <alias> [<series alias>]`\nAlias: `ra`\n\n"
                           "Remove an alias from a series.")
        p3.add_field(name="Slash",
                     value="Both of these commands also have a slash version, usable through `/tech`.\n"
                           "`/tech add_alias` and `/tech remove_alias` respectively.")

        pages = [p1, p2, p3]
        page = 0
        max_page = len(pages) - 1
        msg = await ctx.send(embed=pages[page])
        await msg.add_reaction('⬅')
        await msg.add_reaction('➡')

        def check(r, u):
            e = str(r.emoji)
            return (e.startswith('⬅') or e.startswith('➡')) and r.message.id == msg.id and not self.bot.user == u

        while True:
            try:
                react, user = await self.bot.wait_for('reaction_add', check=check, timeout=30)
            except asyncio.TimeoutError:
                await msg.clear_reactions()
                break
            else:
                if str(react.emoji).startswith('⬅'):
                    page = page - 1 if page - 1 >= 0 else max_page
                elif str(react.emoji).startswith('➡'):
                    page = page + 1 if page + 1 <= max_page else 0

                await msg.edit(embed=pages[page])

    @mtk_command.command(
        name="add_alias",
        aliases=['aa']
    )
    @commands.has_any_role(*ROLES)
    async def add_alias_command(self, ctx: commands.Context, series: str, alias: str):
        a_low = alias.lower()
        series = self.db().get_series_by_alias(series.lower())["series"]
        if not series:
            series = ""
        for s in self.db().series:
            if a_low in s["aliases"]:
                if s["series"] == series:
                    await ctx.send(f"`{series}` already has alias `{alias}`")
                    return
                else:
                    await ctx.send(f"Alias `{alias}` is already in use by series `{s['series']}`")
                    return
            elif s["series"] == series:
                s["aliases"].append(a_low)
                await ctx.send(f"Alias `{alias}` added for series `{series}`")
                self.db().save_series()
                return
        await ctx.send(f"Series `{series}` doesn't exist")

    @mtk_command.command(
        name="list_alias",
        aliases=['la']
    )
    @commands.guild_only()
    async def list_alias_command(self, ctx: commands.Context, *, alias: str):
        a_low = alias.lower()
        for s in self.db().series:
            if a_low in s["aliases"]:
                content = ""
                for alias in s["aliases"]:
                    content += f"{alias}\n"
                await ctx.send(f"Aliases for series `{s['series']}`:\n```\n{content}```")
                return
        await ctx.send(f"No series found for alias `{alias}`")

    @list_alias_command.error
    async def list_alias_error(self, ctx: commands.Context, error):
        if isinstance(error, commands.NoPrivateMessage):
            await ctx.send("This bot's commands (except `help`) only work inside a server. "
                           "Please use the appropriate channel.")

    @mtk_command.command(
        name="list_series",
        aliases=['ls']
    )
    @commands.guild_only()
    async def list_series_command(self, ctx: commands.Context, mag: str=""):
        content = []
        mag = mag.lower().capitalize()

        if mag in MAGS:
            content = [f"**{s['series']}** ({len([i for i in s['issues'] if Issue(blob=i).mag == mag])} ch)" for s in self.db().series if mag in s["mags"]]
            content.sort()
        else:
            if mag != "":
                await ctx.send(f"Unknown magazine: {mag}. Displaying all series.\n"
                               f"For magazine specific series, use one of `Kirara`, `Carat`, `Max`, `Forward`")
            content = [f"**{s['series']}** ({len(s['issues'])} ch)" for s in self.db().series]
            content.sort()

        page = 1
        max_page = ceil(len(content)/20)

        def draw_page(p):
            start = 20 * (p - 1)
            end = start + 20

            desc = ""
            for series in content[start:end]:
                desc += "{}\n".format(series)

            e = discord.Embed(title=f"All Series{f' in {mag}' if mag in MAGS else ''}",
                              colour=discord.Colour(MTK_COLOUR),
                              description=desc)
            e.set_footer(text=f"Page {p}/{max_page}")
            return e

        embed = draw_page(page)
        msg = await ctx.send(embed=embed)
        if max_page == 1:
            return
        await msg.add_reaction('⬅')
        await msg.add_reaction('➡')

        def check(r, u):
            e = str(r.emoji)
            return (e.startswith('⬅') or e.startswith('➡')) and r.message.id == msg.id and not self.bot.user == u

        while True:
            try:
                react, user = await self.bot.wait_for('reaction_add', check=check, timeout=90)
            except asyncio.TimeoutError:
                await msg.clear_reactions()
                break
            else:
                if str(react.emoji).startswith('⬅'):
                    page = page - 1 if page - 1 >= 1 else max_page
                elif str(react.emoji).startswith('➡'):
                    page = page + 1 if page + 1 <= max_page else 1

                embed = draw_page(page)
                await msg.edit(embed=embed)

    @list_series_command.error
    async def list_series_error(self, ctx: commands.Context, error):
        if isinstance(error, commands.NoPrivateMessage):
            await ctx.send("This bot's commands (except `help`) only work inside a server. "
                           "Please use the appropriate channel.")

    @mtk_command.command(
        name="remove_alias",
        aliases=['ra']
    )
    @commands.has_any_role(*ROLES)
    async def remove_alias_command(self, ctx: commands.Context, alias: str, series=""):
        a_low = alias.lower()
        series = self.db().get_series_by_alias(series.lower())
        if series is not None:
            series = series["series"]
        for s in self.db().series:
            if a_low in s["aliases"]:
                if s["series"] == series:
                    s["aliases"].remove(a_low)
                    await ctx.send(f"Alias `{alias}` removed for series `{series}`")
                    self.db().save_series()
                    return
                else:
                    await ctx.send(f"Alias `{alias}` is used by series `{s['series']}`, delete anyways?")

                    def check(m):
                        return ((m.content.lower() == "y" or m.content.lower() == "n") and
                                m.channel == ctx.channel and
                                m.author == ctx.message.author)

                    try:
                        msg = await self.bot.wait_for('message', check=check, timeout=10)
                    except asyncio.TimeoutError:
                        return
                    else:
                        if msg.content.lower() == "y":
                            s["aliases"].remove(a_low)
                            await ctx.send(f"Alias `{alias}` removed for series `{s['series']}`")
                            self.db().save_series()
                        return
        await ctx.send(f"Alias `{alias}` doesn't exist")


async def setup(bot: commands.Bot):
    await bot.add_cog(Kirara_Text(bot))
