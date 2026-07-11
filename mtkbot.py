import os
import traceback
import sys
import time
import discord
from typing import Optional, Literal
from discord.ext import commands
from discord.ext.commands import Context, Greedy
from dotenv import load_dotenv

load_dotenv()

COGS = [
    'cogs.utils',
    'cogs.database',
    'cogs.kirara_text',
    'cogs.kirara_slash',
    'cogs.kirara_roles',
]

if sys.platform.startswith('linux'):
    os.environ['TZ'] = 'America/Montreal'
    time.tzset()

class BotClient(commands.Bot):
    def __init__(self) -> None:
        intents = discord.Intents.default()
        intents.messages = True
        intents.members = True
        intents.message_content = True

        super().__init__(
            command_prefix="!",
            owner_id=207675792434397194,
            case_insensitive=True,
            intents=intents
        )

    async def setup_hook(self) -> None:
        self.remove_command('help')
        print('Loading cogs...')
        for cog in COGS:
            try:
                print('---')
                await self.load_extension(cog)
                print(f"Loaded cog {cog}")
            except commands.ExtensionError as e:
                if isinstance(e, commands.ExtensionNotFound):
                    print(f"Could not find cog `{cog}`")
                elif isinstance(e, commands.ExtensionAlreadyLoaded):
                    print(f"Bot already has cog `{cog}`")
                elif isinstance(e, commands.NoEntryPointError):
                    print(f"Cog `{cog}` does not have an entry point")
                elif isinstance(e, commands.ExtensionFailed):
                    print(f"Error in cog `{cog}`: {type(e)}")
                    traceback.print_exception(type(e), e, e.__traceback__, file=sys.stderr)
        print('-----------')

client = BotClient()

@client.event
async def on_ready():
    print(f'Logged in as {client.user.name} ({client.user.id})')
    print(f"Current time: {time.strftime('%d/%m/%Y %H:%M:%S %Z')}")
    print('-----------')


@client.event
async def on_command_error(ctx: Context, error):
    if hasattr(ctx.command, 'on_error'):
        return
    if isinstance(error, commands.CommandNotFound):
        return
    print('Ignoring exception in command {}:'.format(ctx.command), file=sys.stderr)
    traceback.print_exception(type(error), error, error.__traceback__, file=sys.stderr)


@client.command()
@commands.is_owner()
async def load(ctx: Context, ext: str):
    try:
        await client.load_extension("cogs." + ext)
        await ctx.send(f"Extension `{ext}` loaded")
        print(f"Extension `{ext}` loaded")
    except commands.ExtensionError as e:
        if isinstance(e, commands.ExtensionNotFound):
            await ctx.send(f"Could not find extension `{ext}`")
        elif isinstance(e, commands.ExtensionAlreadyLoaded):
            await ctx.send(f"Bot already has extension `{ext}`")
        elif isinstance(e, commands.NoEntryPointError):
            await ctx.send(f"Extension `{ext}` does not have an entry point")
        elif isinstance(e, commands.ExtensionFailed):
            await ctx.send(f"Error in extension `{ext}`: {type(e)}")
            traceback.print_exception(type(e), e, e.__traceback__, file=sys.stderr)


@client.command()
@commands.is_owner()
async def reload(ctx: Context, ext: str):
    try:
        await client.reload_extension("cogs." + ext)
        await ctx.send(f"Extension `{ext}` reloaded")
        print(f"Extension `{ext}` reloaded")
    except commands.ExtensionError as e:
        if isinstance(e, commands.ExtensionNotFound):
            await ctx.send(f"Could not find extension `{ext}`")
        elif isinstance(e, commands.ExtensionNotLoaded):
            await ctx.send(f"Bot does not have extension `{ext}`")
        elif isinstance(e, commands.NoEntryPointError):
            await ctx.send(f"Extension `{ext}` does not have an entry point")
        elif isinstance(e, commands.ExtensionFailed):
            await ctx.send(f"Error in extension `{ext}`: {type(e)}")
            traceback.print_exception(type(e), e, e.__traceback__, file=sys.stderr)


@client.command()
@commands.is_owner()
async def unload(ctx: Context, ext: str):
    try:
        await client.unload_extension("cogs." + ext)
        await ctx.send(f"Extension `{ext}` unloaded")
        print(f"Extension `{ext}` unloaded")
    except commands.ExtensionNotLoaded:
        await ctx.send(f"Bot does not have extension `{ext}`")


@client.command()
@commands.is_owner()
async def loaded(ctx: Context):
    text = "```Loaded cogs:"
    for cog in [*client.cogs]:
        text += f"\n  {cog}"
    text += "```"
    await ctx.send(text)


@client.command()
@commands.guild_only()
@commands.is_owner()
async def sync(ctx: Context, guilds: Greedy[discord.Object], spec: Optional[Literal["~", "*", "^"]] = None) -> None:
    if not guilds:
        if spec == "~":
            synced = await ctx.bot.tree.sync(guild=ctx.guild)
        elif spec == "*":
            ctx.bot.tree.copy_global_to(guild=ctx.guild)
            synced = await ctx.bot.tree.sync(guild=ctx.guild)
        elif spec == "^":
            ctx.bot.tree.clear_commands(guild=ctx.guild)
            await ctx.bot.tree.sync(guild=ctx.guild)
            synced = []
        else:
            synced = await ctx.bot.tree.sync()

        await ctx.send(
            f"Synced {len(synced)} commands {'globally' if spec is None else 'to the current guild.'}"
        )
        return

    ret = 0
    for guild in guilds:
        try:
            await ctx.bot.tree.sync(guild=guild)
        except discord.HTTPException:
            pass
        else:
            ret += 1

    await ctx.send(f"Synced the tree to {ret}/{len(guilds)}.")

token = os.getenv("MTK_BOT_SECRET")
client.run(token)
