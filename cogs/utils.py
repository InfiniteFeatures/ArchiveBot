import re
from typing import Callable
from discord.ext import commands
from datetime import datetime, timedelta
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from dateutil.relativedelta import relativedelta
from jobstore import LocalJobStore

event_call: Callable[[int, str, str], None]

async def reminder_callback(channel_id: int, mention: str, msg: str):
    await event_call(channel_id, mention, msg)

class Utils(commands.Cog):
    def __init__(self, bot: commands.Bot):
        global event_call
        self.bot = bot

        self.scheduler = AsyncIOScheduler(job_defaults={'misfire_grace_time': None})
        self.jobstore = LocalJobStore()

        event_call = self.reminder

    @commands.Cog.listener()
    async def on_ready(self):
        if not self.scheduler.running:
            self.scheduler.add_jobstore(self.jobstore)
            self.scheduler.start()
            print("[Utils] Starting scheduler")
            print('-----------')

    @commands.command(
        name="reminder"
    )
    async def reminder_command(self, ctx: commands.Context, msg: str, *, targs: str):
        t = targs.split(' ')
        args: list[str] = []
        for tstr in t:
            for arg in re.findall(r'\d+|\D+', tstr):
                args.append(arg)
        pairs = zip(args[::2], args[1::2])

        ttime = datetime.now()

        for val, txt in pairs:
            try:
                val = int(val)
            except ValueError:
                ctx.send(f"Error: {val} is not an integer number.")
                return

            if txt.lower() in ('y', 'year', 'years'):
                ttime += relativedelta(years=val)
            elif txt == 'M' or txt.lower() in ('month', 'months'):
                ttime += relativedelta(months=val)
            elif txt.lower() in ('w', 'weeks', 'week'):
                ttime += timedelta(weeks=val)
            elif txt.lower() in ('d', 'days', 'day'):
                ttime += timedelta(days=val)
            elif txt.lower() in ('h', 'hours', 'hour', 'hr', 'hrs'):
                ttime += timedelta(hours=val)
            elif txt.lower() in ('m', 'min', 'minute', 'mins', 'minutes'):
                ttime += timedelta(minutes=val)
            elif txt.lower() in ('s', 'sec', 'second', 'secs', 'seconds'):
                ttime += timedelta(seconds=val)
            else:
                ctx.send(f"Error: {txt} is not a supported time interval.")
                return

        self.scheduler.add_job(reminder_callback, 'date', run_date=ttime, args=[ctx.channel.id, ctx.author.mention, msg])
        await ctx.message.add_reaction("<:AnnoyedArchive:712872570185318421>")

    async def reminder(self, channel_id: int, mention: str, msg: str):
        await self.bot.get_channel(channel_id).send(f"{mention} {msg} <:AnnoyedArchive:712872570185318421>")


async def setup(bot: commands.Bot):
    await bot.add_cog(Utils(bot))
