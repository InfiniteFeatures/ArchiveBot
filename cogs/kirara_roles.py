from __future__ import annotations
import discord
from discord.ext import commands
from cogs.database import PING_ROLES, ARCHIVE_COLOUR

EMOJI_ID = None
ROLE_EMOTES = {
    "🇰": "Kirara",
    "🇲": "Max",
    "🇨": "Carat",
    "🇫": "Forward"
}

class Kirara_Roles(commands.Cog):
    id_file = "mtk/id.txt"
    react_msg_id: int
    
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.load_msg_id()
            
    def load_msg_id(self):
        try:
            with open(self.id_file, "rt", encoding='utf-8') as id_file:
                self.react_msg_id = int(id_file.readline())
        except FileNotFoundError:
            self.save_msg_id(0)
            
    def save_msg_id(self, id: int):
        self.react_msg_id = id
        with open(self.id_file, "wt", encoding='utf-8') as id_file:
            id_file.write(f"{id}")
    
    @commands.command(
        name="role_picker"
    )
    @commands.is_owner()
    async def role_picker_command(self, ctx: commands.Context, channel: discord.TextChannel):
        embed = discord.Embed(title="__Get pigned for new releases!__",
                              colour=discord.Colour(ARCHIVE_COLOUR),
                              description="🇰 - Kirara\n"
                                          "🇲 - Max\n"
                                          "🇨 - Carat\n"
                                          "🇫 - Forward")
        embed.set_thumbnail(url=self.bot.user.display_avatar.url)
        msg = await channel.send(embed=embed)
        await msg.add_reaction('🇰')
        await msg.add_reaction('🇲')
        await msg.add_reaction('🇨')
        await msg.add_reaction('🇫')
        self.save_msg_id(msg.id)
    
    @commands.Cog.listener("on_raw_reaction_add")
    async def react(self, payload: discord.RawReactionActionEvent):
        await self.modify_role(payload, True)
    
    @commands.Cog.listener("on_raw_reaction_remove")
    async def unreact(self, payload: discord.RawReactionActionEvent):
        await self.modify_role(payload, False)
    
    async def modify_role(self, payload: discord.RawReactionActionEvent, add: bool):
        if payload.message_id == self.react_msg_id:
            if payload.emoji.id == EMOJI_ID and payload.emoji.name in ROLE_EMOTES:
                guild = self.bot.get_guild(payload.guild_id)
                if guild != None:
                    member = guild.get_member(payload.user_id)
                    role = guild.get_role(PING_ROLES[ROLE_EMOTES[payload.emoji.name]])
                    if member != None and role != None:
                        if add:
                            await member.add_roles(role)
                        else:
                            await member.remove_roles(role)
                        

async def setup(bot: commands.Bot):
    await bot.add_cog(Kirara_Roles(bot))
