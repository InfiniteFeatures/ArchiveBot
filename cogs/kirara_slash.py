from __future__ import annotations
import discord
import json
import os
import textwrap
from datetime import datetime
from discord import app_commands
from discord.app_commands import Choice
from discord.ext import commands
from discord.ext.commands.errors import NotOwner
from math import ceil
from typing import Callable
from cogs.database import TESTING_GUILD, OWNER, MAGS, MONTHS, ICONS, MONTH_MAP, ARCHIVE_COLOUR, MTK_COLOUR, Issue, Database

def is_owner():
    async def predicate(itx: discord.Interaction) -> bool:
        if itx.user.id != OWNER.id:
            raise NotOwner("You don't own this bot")
        return True
    return app_commands.check(predicate)

class Paginator(discord.ui.View):
    message: discord.InteractionMessage

    def __init__(self, draw_embed: Callable[[int], discord.Embed], page: int, max_page: int):
        super().__init__(timeout=30)
        self.page = page
        self.draw_embed = draw_embed
        self.max_page = max_page

    async def on_timeout(self) -> None:
        await self.message.edit(view=None)

    async def update(self, itx: discord.Interaction):
        await self.message.edit(embed=self.draw_embed(self.page))
        await itx.response.defer()

    @discord.ui.button(label='⬅', style=discord.ButtonStyle.grey)
    async def back(self, itx: discord.Interaction, button: discord.ui.Button):
        self.page = self.page - 1 if self.page - 1 >= 1 else self.max_page
        await self.update(itx)

    @discord.ui.button(label='➡', style=discord.ButtonStyle.grey)
    async def forward(self, itx: discord.Interaction, button: discord.ui.Button):
        self.page = self.page + 1 if self.page + 1 <= self.max_page else 1
        await self.update(itx)

class IssueSelect(discord.ui.Select):    
    async def callback(self, itx: discord.Interaction):
        await itx.response.defer()
        if isinstance(self.view, IssuePicker) or isinstance(self.view, IssueRangePicker):
            await self.view.update()

class IssuePicker(discord.ui.View):
    message: discord.WebhookMessage
    issues: set[Issue]
    magazine: str
    year: int
    month: int
    mag_select: IssueSelect
    year_select: IssueSelect
    month_select: IssueSelect
    result: bool

    def __init__(self, issues: set[Issue], magazine: str = None, year: int = None, month: int = None):
        super().__init__(timeout=60)
        self.result = False
        self.issues = issues
        self.magazine = magazine
        self.year = year
        self.month = month

        if self.year != None and self.year < 2000:
            self.year += 2000

        self.mag_select = IssueSelect(placeholder="Magazine", row=1)
        self.year_select = IssueSelect(placeholder="Year", row=2)
        self.month_select = IssueSelect(placeholder="Month", row=3)

        self.get_mag_select_options()
        self.get_year_select_options()
        self.get_month_select_options()

        self.add_item(self.mag_select)
        self.add_item(self.year_select)
        self.add_item(self.month_select)

    async def on_timeout(self) -> None:
        await self.message.edit(content="Timed out.", view=None)

    async def update(self):
        if len(self.mag_select.values):
            self.magazine = self.mag_select.values[0]
        if len(self.year_select.values):
            self.year = int(self.year_select.values[0])
        if len(self.month_select.values):
            self.month = int(self.month_select.values[0])
        self.get_mag_select_options()
        self.get_year_select_options()
        self.get_month_select_options()
        await self.message.edit(view=self)

    def get_mag_select_options(self) -> None:
        mags: set[str] = set()
        for issue in self.issues:
            if self.year != None and issue.year != self.year:
                continue
            if self.month != None and issue.month != self.month:
                continue
            mags.add(issue.mag)
        self.mag_select.options = []
        for mag in [m for m in MAGS if m in mags]:
            self.mag_select.add_option(label=mag, default=mag==self.magazine)

    def get_year_select_options(self) -> None:
        years: set[int] = set()
        for issue in self.issues:
            if self.magazine != None and issue.mag != self.magazine:
                continue
            if self.month != None and issue.month != self.month:
                continue
            years.add(issue.year)
        self.year_select.options = []
        for year in years:
            self.year_select.add_option(label=str(year), default=year==self.year)

    def get_month_select_options(self) -> None:
        months: set[int] = set()
        for issue in self.issues:
            if self.magazine != None and issue.mag != self.magazine:
                continue
            if self.year != None and issue.year != self.year:
                continue
            months.add(issue.month)
        self.month_select.options = []
        for month in months:
            self.month_select.add_option(label=MONTH_MAP[month], value=str(month), default=month==self.month)

    @discord.ui.button(label='Confirm', style=discord.ButtonStyle.green, row=4)
    async def confirm(self, itx: discord.Interaction, button: discord.ui.Button = None):
        self.result = self.magazine != None and self.year != None and self.month != None
        await itx.response.defer()
        await self.message.edit(content="Done." if self.result else "No issue selected.", view=None)
        self.stop()

    @discord.ui.button(label='Cancel', style=discord.ButtonStyle.red, row=4)
    async def cancel(self, itx: discord.Interaction, button: discord.ui.Button = None):
        self.result = False
        await itx.response.defer()
        await self.message.edit(content="Cancelled.", view=None)
        self.stop()

class IssueRangePicker(discord.ui.View):
    message: discord.InteractionMessage
    issues: list[Issue]
    start_year: IssueSelect
    start_month: IssueSelect
    end_year: IssueSelect
    end_month: IssueSelect
    result: bool

    def __init__(self, issues: list[Issue]):
        super().__init__(timeout=60)
        self.result = False
        self.issues = issues
        years = set(i.year for i in issues)

        self.start_year = IssueSelect(placeholder="Start year", options=[discord.SelectOption(label=str(y)) for y in years])
        self.start_month = IssueSelect(placeholder="Start month", options=[discord.SelectOption(label="EMPTY")])
        self.start_month.disabled = True
        self.add_item(self.start_year)
        self.add_item(self.start_month)

        self.end_year = IssueSelect(placeholder="End year", options=[discord.SelectOption(label=str(y)) for y in years])
        self.end_month = IssueSelect(placeholder="End month", options=[discord.SelectOption(label="EMPTY")])
        self.end_month.disabled = True
        self.add_item(self.end_year)
        self.add_item(self.end_month)

    async def on_timeout(self) -> None:
        await self.message.edit(content="Timed out.", view=None)

    async def update(self) -> None:
        if len(self.start_year.values):
            year = self.start_year.values[0]
            for opt in self.start_year.options:
                opt.default = opt.value == year
            months = set(i.month for i in self.issues if str(i.year) == year)
            default = len(self.start_month.values) > 0
            self.start_month.options = [discord.SelectOption(label=MONTH_MAP[m], value=str(m), default=default and str(m)==self.start_month.values[0]) for m in months]
            self.start_month.disabled = False
        if len(self.end_year.values):
            year = self.end_year.values[0]
            for opt in self.end_year.options:
                opt.default = opt.value == year
            months = set(i.month for i in self.issues if str(i.year) == year)
            default = len(self.end_month.values) > 0
            self.end_month.options = [discord.SelectOption(label=MONTH_MAP[m], value=str(m), default=default and str(m)==self.end_month.values[0]) for m in months]
            self.end_month.disabled = False
        await self.message.edit(view=self)

    @discord.ui.button(label='Confirm', style=discord.ButtonStyle.green, row=4)
    async def confirm(self, itx: discord.Interaction, button: discord.ui.Button = None):
        self.result = len(self.start_year.values) and len(self.start_month.values)
        await itx.response.defer()
        await self.message.edit(content="Done." if self.result else "No chapter selected.", view=None)
        self.stop()

    @discord.ui.button(label='Cancel', style=discord.ButtonStyle.red, row=4)
    async def cancel(self, itx: discord.Interaction, button: discord.ui.Button = None):
        self.result = False
        await itx.response.defer()
        await self.message.edit(content="Cancelled.", view=None)
        self.stop()

class Kirara_Slash(commands.Cog):    
    @app_commands.guild_only()
    class Group(app_commands.Group):
            pass

    get_group = Group(name="get", description="Get commands")
    tech_group = Group(name="tech", description="Tech commands")

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    def db(self) -> Database:
        db = self.bot.get_cog("Database")
        if db != None:
            return db
        raise LookupError("Database cog not found.")
    
    def debug_log(self, message: str):
        print(f"[{datetime.today().strftime('%Y-%m-%d %H:%M:%S')}] {message}")

    async def send_or_edit(self, itx: discord.Interaction, content: str):
        if itx.response.is_done():
            await itx.edit_original_response(content=content)
        else:
            await itx.response.send_message(content)

    async def send_or_followup(self, itx: discord.Interaction, content: str, ephemeral: bool = False):
        if itx.response.is_done():
            await itx.followup.send(content, ephemeral=ephemeral)
        else:
            await itx.response.send_message(content, ephemeral=ephemeral)

    async def paginate(self, itx: discord.Interaction, draw_embed: Callable[[int], discord.Embed], page: int, max_page: int):
        if (max_page <= 1):
            if itx.response.is_done():
                await itx.edit_original_response(content=None, embed=draw_embed(page))
            else:
                await itx.response.send_message(embed=draw_embed(page))
        else:
            view = Paginator(draw_embed, page, max_page)
            if itx.response.is_done():
                await itx.edit_original_response(content=None, embed=draw_embed(page), view=view)
            else:
                await itx.response.send_message(embed=draw_embed(page), view=view)
            view.message = await itx.original_response()
            await view.wait()

    @app_commands.command(name="set-ip")
    @app_commands.guilds(TESTING_GUILD)
    @is_owner()
    async def set_ip(self, itx: discord.Interaction, ip: str):
        self.db().current_ip = ip
        await itx.response.send_message(f"Syncing IP set to {ip}")


    @app_commands.command(
        name="series",
        description="See the series published in certain magazines (or all of them)."
    )
    @app_commands.describe(magazine="One of the Kirara magazines. Leave empty to see all series.")
    @app_commands.choices(magazine=[Choice(name=v, value=v) for v in MAGS])
    async def series_command(self, itx: discord.Interaction, magazine: Choice[str] = None):
        self.debug_log(f"[series_command] magazine: {magazine.value}")
        mag = magazine.value.lower().capitalize()

        content = []
        if mag in MAGS:
            content = [f"**{s['series']}** ({len([i for i in s['issues'] if Issue(blob=i).mag == mag])} ch)" for s in self.db().series if mag in s['mags']]
        else:
            content = [f"**{s['series']}** ({len(s['issues'])} ch)" for s in self.db().series]
        content.sort()

        page = 1
        cpp = 20
        max_page = ceil(len(content)/cpp)

        def draw_page(p: int) -> discord.Embed:
            start = cpp * (p - 1)
            end = start + cpp

            desc = ""
            for series in content[start:end]:
                desc += "{}\n".format(series)

            e = discord.Embed(
                    title=f"All Series{f' in {mag}' if mag in MAGS else ''}",
                    colour=discord.Colour(MTK_COLOUR),
                    description=desc)
            e.set_footer(text=f"Page {p}/{max_page}")
            return e

        await self.paginate(itx, draw_page, page, max_page)

    @app_commands.command(
        name="content",
        description="See the table of contents of a magazine issue. Call with no arguments for a picker dialog."
    )
    @app_commands.describe(
        magazine="One of the Kirara magazines.",
        year="Either full year (e.g. 2019) or decade (e.g. 19)",
        month="Month of the year.",
    )
    @app_commands.choices(magazine=[Choice(name=v, value=v) for v in MAGS])
    @app_commands.choices(month=[Choice(name=v, value=v) for v in MONTHS])
    async def content_command(self, itx: discord.Interaction, magazine: Choice[str] = None, year: int = None, month: Choice[str] = None):
        self.debug_log(f"[content_command] magazine: {magazine.value} | year: {year} | month: {month.value}")
        if magazine != None:
            magazine = magazine.value
        if month != None:
            month = MONTH_MAP[month.value]
        if magazine is None or year is None or month is None:
            await itx.response.send_message("Selecting issue...")
            view = IssuePicker(self.db().issues_set, magazine, year, month)
            view.message = await itx.followup.send(view=view, ephemeral=True, wait=True)
            await view.wait()
            if view.result == False:
                await itx.edit_original_response(content="No issue selected.")
                return
            else:
                magazine = view.magazine
                year = view.year
                month = view.month

        issue = Issue(mag=magazine, year=year, month=month)
        issues = [Issue(blob=b) for b in sorted(os.listdir(os.path.join(self.db().root, issue.magf)), reverse=True)]
        page = issues.index(issue) + 1

        def draw_page(p: int) -> discord.Embed:
            issue = issues[p - 1]
            desc = "```\n"
            toc = issue.toc()
            width = 46
            for chapter in toc:
                pg = str(chapter['start'])
                title = f"{chapter['name']}..."
                lines = textwrap.wrap(title, width - len(pg))
                lines[-1] += (width - len(lines[-1]) - len(pg))*'.'
                desc += '\n'.join(lines) + pg + ("\n" if toc.index(chapter) < len(toc) - 1 else "")
            desc += "```"

            em = discord.Embed(
                    title=f"__Manga Time {issue.mag} {MONTH_MAP[int(issue.month)]} {issue.year} Issue__",
                    colour=discord.Colour(MTK_COLOUR),
                    description=desc)
            em.set_thumbnail(url=self.db().thumb_urls[f"{issue}"])
            em.set_footer(text="Use '/get chapter' to grab a chapter")
            return em

        await self.paginate(itx, draw_page, page, len(issues))

    @app_commands.command(
        name="chapters",
        description="See what chapters of a series are available."
    )
    @app_commands.describe(series="The name or alias of the series.")
    async def chapters_command(self, itx: discord.Interaction, series: str):
        self.debug_log(f"[chapters_command] series: {series}")
        series_obj = self.db().get_series_by_alias(series.lower())
        if (series_obj is None):
            await self.series_not_found(itx, series)
            return

        issues = [Issue(blob=b) for b in series_obj['issues']]
        p_size = 10
        max_page = ceil(len(issues) / p_size)
        page = 1

        def draw_page(p: int) -> discord.Embed:
            start = p_size * (p - 1)
            end = start + p_size
            desc = ""

            for iss in issues[start:end]:
                desc += f"{iss.mag} {MONTH_MAP[int(iss.month)]} {iss.year}"
                chapters = sum(ch['name'] == series_obj['series'] for ch in iss.toc())
                if chapters > 1:
                    desc += f"  ({chapters})"
                desc += "\n"

            em = discord.Embed(
                    title=f"__{series_obj['series']} Chapters__",
                    colour=discord.Colour(MTK_COLOUR),
                    description=desc)
            em.set_thumbnail(url=ICONS[issues[start].mag])
            em.set_footer(text=f"Page {p}/{max_page}")
            return em

        await self.paginate(itx, draw_page, page, max_page)

    @get_group.command(
        name="chapter",
        description="Fetch a chapter from the bot. Call with no issue arguments for a picker dialog."
    )
    @app_commands.describe(
        series="The name or alias of the series.",
        issue="Magazine issue number.",
        end_issue="Leave blank if you only want a single issue, otherwise will return the range between the two issues."
    )
    async def get_chapter_command(self, itx: discord.Interaction, series: str, issue: str = None, end_issue: str = None):
        self.debug_log(f"[get_chapter_command] series: {series} | issue: {issue} | end_issue: {end_issue}")
        series_obj = self.db().get_series_by_alias(series.lower())
        if series_obj is None:
            await self.series_not_found(itx, series)
            return
        issues = await self.get_issue_range(itx, issue, end_issue, series_obj['issues'])
        if issues == None:
            return

        if self.db().get_running:
            await self.send_or_followup(itx, "There is already a get command running. Please wait for it to finish before issuing more.", ephemeral=True)
            return
        self.db().get_running = True

        await self.send_or_edit(itx, f"Getting chapters...")

        fetched = 0
        fetch_msg = await itx.channel.send("Collecting files <a:loading:611824314995703829>")
        for iss in issues:
            toc = Issue(blob=iss).toc()
            if toc is None:
                continue
            chapters = []
            for c in toc:
                if c['name'] == series_obj['series']:
                    chapters.append((iss, f"{c['start']}-{c['end']}"))
            fetched += await self.db().upload_chapters(itx.channel, itx.guild.filesize_limit, chapters, series_obj['series'])
        await fetch_msg.delete()
        if len(issues) > 1 or fetched > 1:
            await itx.channel.send(f"Packs fetched: {fetched}")
        self.db().get_running = False

    @get_group.command(
        name="pages",
        description="Fetch a set of pages from the bot. Call with no issue arguments for a picker dialog."
    )
    @app_commands.describe(
        magazine="One of the Kirara magazines.",
        pages="A dash-separated range or comma-separated set of pages, or a combination (e.g. 1-10,15)",
        issue="Magazine issue number.",
        end_issue="Leave blank if you only want a single issue, otherwise will return the range between the two issues."
    )
    @app_commands.choices(magazine=[Choice(name=v, value=v) for v in MAGS])
    async def get_pages_command(self, itx: discord.Interaction, magazine: Choice[str], pages: str, issue: str = None, end_issue: str = None):
        self.debug_log(f"[get_chapter_command] magazine: {magazine.value} | pages: {pages} | issue: {issue} | end_issue: {end_issue}")
        if magazine != None:
            magazine = magazine.value
        mag_issues = sorted(os.listdir(os.path.join(self.db().root, Issue(mag=magazine).magf)), reverse=True)
        issues = await self.get_issue_range(itx, issue, end_issue, mag_issues)
        if issues == None:
            return

        if self.db().get_running:
            await self.send_or_followup(itx, "There is already a get command running. Please wait for it to finish before issuing more.", ephemeral=True)
            return
        self.db().get_running = True

        await self.send_or_edit(itx, f"Getting chapters...")

        fetched = 0
        fetch_msg = await itx.channel.send("Collecting files <a:loading:611824314995703829>")
        for iss in issues:
            fetched += await self.db().upload_chapters(itx.channel, itx.guild.filesize_limit, [(iss, pages)])
        await fetch_msg.delete()
        if len(issues) > 1 or fetched > 1:
            await itx.channel.send(f"Packs fetched: {fetched}")
        self.db().get_running = False

    @app_commands.command(
        name="list-alias",
        description="List the aliases associated with a series."
    )
    @app_commands.describe(series="The name or alias of the series.")
    async def list_alias_command(self, itx: discord.Interaction, series: str):
        a_low = series.lower()
        for s in self.db().series:
            if a_low in s["aliases"]:
                content = ""
                for alias in s["aliases"]:
                    content += f"{alias}\n"
                await itx.response.send_message(f"Aliases for series `{s['series']}`:\n```\n{content}```")
                return
        await itx.response.send_message(f"No series found for alias `{series}`")

    @tech_group.command(
        name="add-alias",
        description="Add an alias to a series."
    )
    @app_commands.describe(
        series="The name or alias of the series.",
        alias="The alias to add."
    )
    async def add_alias_command(self, itx: discord.Interaction, series: str, alias: str):
        a_low = alias.lower()
        series_obj = self.db().get_series_by_alias(series.lower())
        if series_obj is None:
            await self.series_not_found(itx, series)
            return
        series = series_obj['series']
        for s in self.db().series:
            if a_low in s["aliases"]:
                if s["series"] == series:
                    await itx.response.send_message(f"`{series}` already has alias `{alias}`")
                    return
                else:
                    await itx.response.send_message(f"Alias `{alias}` is already in use by series `{s['series']}`")
                    return
            elif s["series"] == series:
                s["aliases"].append(a_low)
                await itx.response.send_message(f"Alias `{alias}` added for series `{series}`")
                self.db().save_series()
                return

    @tech_group.command(
        name="remove-alias",
        description="Remove an alias from a series."
    )
    @app_commands.describe(
        alias="The alias to remove.",
        series="The name or alias of the series."
    )
    async def remove_alias_command(self, itx: discord.Interaction, alias: str, series: str = None):
        a_low = alias.lower()
        series_obj = self.db().get_series_by_alias(series.lower()) if series else None
        if not series_obj == None:
            if a_low in series_obj["aliases"]:
                series_obj["aliases"].remove(a_low)
                await itx.response.send_message(f"Alias `{alias}` removed for series `{series_obj['series']}`")
                self.db().save_series()
            else:
                await itx.response.send_message(f"`{alias}` is not an alias for series `{series_obj['series']}`")
        else:
            for s in self.db().series:
                if a_low in s["aliases"]:
                    s["aliases"].remove(a_low)
                    await itx.response.send_message(f"Alias `{alias}` removed for series `{s['series']}`")
                    self.db().save_series()
                    return
            await itx.response.send_message(f"Alias `{alias}` doesn't exist")


    @chapters_command.autocomplete("series")
    @list_alias_command.autocomplete("series")
    @get_chapter_command.autocomplete("series")
    @add_alias_command.autocomplete("series")
    @remove_alias_command.autocomplete("series")
    async def series_autocomplete(self, itx: discord.Interaction, current: str):
        if current == "":
            return []

        resnum = 10
        results = self.db().search_series(current, resnum)
        choices = []
        for res in results[:resnum]:
            if res[1] == 0:
                continue
            series = self.db().get_series_by_alias(res[0])['series']
            name = self.truncate_and_append(series, "" if series.lower() == res[0] or len(res[0]) > 80 else f" ({res[0]})", 100)
            choices.append(app_commands.Choice(name=name, value=series))
        return choices

    @get_chapter_command.autocomplete("issue")
    @get_chapter_command.autocomplete("end_issue")
    @get_pages_command.autocomplete("issue")
    @get_pages_command.autocomplete("end_issue")
    async def issue_autocomplete(self, itx: discord.Interaction, current: str):
        ns = itx.namespace
        if ns.series == None and ns.magazine == None:
            return []
        issues = []
        if ns.series:
            series = self.db().get_series_by_alias(ns.series)
            if series == None:
                return []
            issues = series['issues']
        elif ns.magazine:
            issues = sorted(os.listdir(os.path.join(self.db().root, Issue(mag=ns.magazine).magf)), reverse=True)

        resnum = 25
        choices = []
        for iss in issues:
            if len(choices) >= resnum:
                break
            issue = Issue(blob=iss)
            issuestr = f"{issue.mag}_{MONTH_MAP[issue.month]}_{issue.year}"
            values = current.split(' ')
            is_in = True
            for v in values:
                if not v.lower() in issuestr.lower():
                    is_in = False
                    break
            if is_in:
                choices.append(app_commands.Choice(name=iss, value=iss))
        return choices
    
    def truncate_and_append(self, original: str, suffix: str, length: int) -> str:
        truncate_dots = "..."
        if len(original) + len(suffix) > length:
            original = original[:length-len(suffix)-len(truncate_dots)]
            original += truncate_dots
        return f"{original}{suffix}"

    async def series_not_found(self, itx: discord.Interaction, alias: str):
        resnum = 5
        results = self.db().search_series(alias, resnum)
        name = "Did you mean:"
        value = ""
        for res in results[:resnum]:
            if results[0][1] > 0 and res[1] == 0:
                continue
            series = self.db().get_series_by_alias(res[0])['series']
            value += f"{series} - {res[1]}%"
            if not series.lower() == res[0]:
                value += f" (with *{res[0]}*)"
            value += "\n"

        embed = discord.Embed(
                    title=f"No series found for alias `{alias}`",
                    colour=discord.Colour(ARCHIVE_COLOUR))
        embed.set_thumbnail(url=self.bot.user.display_avatar.url)
        embed.add_field(name=name, value=value)
        await itx.response.send_message(embed=embed)

    async def get_issue_range(self, itx: discord.Interaction, issue: str, end_issue: str, issues: list[str]) -> list[str]:
        if issue is None:
            issues_obj = [Issue(blob=b) for b in issues]
            await itx.response.send_message("Picking chapters...")
            view = IssueRangePicker(issues_obj)
            view.message = await itx.followup.send("Pick a start and end issue. Leave the end choice blank to only download a single chapter.", ephemeral=True, view=view, wait=True)
            await view.wait()
            if view.result == False:
                await itx.edit_original_response(content="No chapter selected.")
                return None
            else:
                result = [str(i) for i in issues_obj if str(i.month) == view.start_month.values[0] and str(i.year) == view.start_year.values[0]]
                if len(view.end_month.values) and len(view.end_year.values) and not (view.end_month.values[0] == view.start_month.values[0] and view.end_year.values[0] == view.start_year.values[0]):
                    end_issues = [str(i) for i in issues_obj if str(i.month) == view.end_month.values[0] and str(i.year) == view.end_year.values[0]]

                    idx1s = [issues.index(iss) for iss in result]
                    idx2s = [issues.index(iss) for iss in end_issues]
                    diff = 0
                    for i in idx1s:
                        for j in idx2s:
                            new_diff = abs(i - j)
                            if new_diff > diff:
                                diff = new_diff
                                idx1 = i
                                idx2 = j
                    if idx1 > idx2:
                        idx1, idx2 = idx2, idx1
                    result = issues[idx1:idx2+1]
                    result.reverse()
        else:
            if not issue in issues:
                await self.send_or_edit(itx, f"Invalid issue: `{issue}`")
                return None

            result = [issue]
            if not (end_issue == None or issue == end_issue):
                if not end_issue in issues:
                    await self.send_or_edit(itx, f"Invalid end issue: `{end_issue}`")
                    return None

                idx1 = issues.index(issue)
                idx2 = issues.index(end_issue)
                if idx1 > idx2:
                    idx1, idx2 = idx2, idx1

                result = issues[idx1:idx2+1]
                result.reverse()
        return result


async def setup(bot: commands.Bot):
    await bot.add_cog(Kirara_Slash(bot))
