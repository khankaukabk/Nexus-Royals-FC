from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo

import discord
from discord.ext import commands

GUILD_ID = 1392881628648308857
WELCOME_CHANNEL_ID = 1393382660046454825      # #👋│welcome
MANAGEMENT_CHANNEL_ID = 1393216043551297566   # #🔒│management-team
RULES_CHANNEL_ID = 1393200807536627803
ANNOUNCEMENT_CHANNEL_ID = 1393391820045553666
HELP_SUPPORT_CHANNEL_ID = 1541649271852630128
CLUB_CHAT_CHANNEL_ID = 1392881629277716531

CLUB_TZ = ZoneInfo("America/New_York")
GOLD_COLOR = 0xD4AF37


def get_play_window_timestamps() -> tuple[int, int]:
    now = datetime.now(CLUB_TZ)
    start = now.replace(hour=20, minute=0, second=0, microsecond=0)
    end = now.replace(hour=23, minute=0, second=0, microsecond=0)
    return int(start.timestamp()), int(end.timestamp())


def build_welcome_view(guild_id: int) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    view.add_item(
        discord.ui.Button(
            label="Open Ticket",
            style=discord.ButtonStyle.link,
            url=f"https://discord.com/channels/{guild_id}/{HELP_SUPPORT_CHANNEL_ID}",
        )
    )
    view.add_item(
        discord.ui.Button(
            label="Club Rules",
            style=discord.ButtonStyle.link,
            url=f"https://discord.com/channels/{guild_id}/{RULES_CHANNEL_ID}",
        )
    )
    view.add_item(
        discord.ui.Button(
            label="Announcements",
            style=discord.ButtonStyle.link,
            url=f"https://discord.com/channels/{guild_id}/{ANNOUNCEMENT_CHANNEL_ID}",
        )
    )
    return view


def build_welcome_embed(member: discord.Member) -> discord.Embed:
    start_ts, end_ts = get_play_window_timestamps()

    description = (
        "We're glad to have you here. Nexus Royals FC is a proud, **championship-winning competitive club** "
        "competing across top leagues — and we do our best to keep things fair and welcoming for every player.\n\n"
        "**1. Getting Access**\n"
        f"Check out <#{RULES_CHANNEL_ID}> first, then head to <#{HELP_SUPPORT_CHANNEL_ID}> and open a **Tryout** ticket to get set up. "
        "Channels stay role-restricted until full access is earned.\n\n"
        "**2. How Trials Work**\n"
        "• **Unlimited Chances** — Trials aren't a one-off. Take your time and keep trialing until you feel ready.\n\n"
        "• **Patience & Fairness** — Because we're a competitive club, we appreciate your patience while waiting for an open spot to trial.\n\n"
        f"• **Stay Proactive** — Don't wait for a DM invite. Keep an eye on <#{ANNOUNCEMENT_CHANNEL_ID}> and <#{CLUB_CHAT_CHANNEL_ID}> for trial days, "
        "and keep reaching out to **Zerox** or **Psephyr** to get on the pitch.\n\n"
        "**3. Club Hours**\n"
        f"We usually play **8:00 PM – 11:00 PM EST** (<t:{start_ts}:t> – <t:{end_ts}:t> your local time)."
    )

    embed = discord.Embed(
        title="Welcome to Nexus Royals FC",
        description=description,
        color=GOLD_COLOR,
    )
    if member.guild.icon:
        embed.set_author(name="NEXUS ROYALS FC", icon_url=member.guild.icon.url)
    else:
        embed.set_author(name="NEXUS ROYALS FC")

    embed.set_footer(text="Nexus Royals FC  •  See you on the pitch")
    return embed


def format_leave_message(member: discord.Member, simulated_delta: int = 0) -> str:
    base_count = member.guild.member_count or len(member.guild.members)
    count = max(0, base_count + simulated_delta)
    word = "member" if count == 1 else "members"
    return f"👋 {member.mention} ({member.display_name}) left the server. We're now at {count} {word}."


def check_auto_channels_status(guild: discord.Guild) -> str:
    me = guild.me
    lines = []
    for label, cid in (("Welcome", WELCOME_CHANNEL_ID), ("Leave Alert", MANAGEMENT_CHANNEL_ID)):
        ch = guild.get_channel(cid)
        if ch is None:
            lines.append(f"• **{label}:** Channel `{cid}` not found in this server")
            continue
        if me:
            perms = ch.permissions_for(me)
            if perms.view_channel and perms.send_messages:
                lines.append(f"• **{label}:** Active in {ch.mention} (`Ready`)")
            else:
                lines.append(
                    f"• **{label}:** {ch.mention} — **Missing Permission** (grant the bot **View Channel** & **Send Messages**)"
                )
        else:
            lines.append(f"• **{label}:** Configured for {ch.mention}")
    return "\n".join(lines)


class WelcomeCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def _resolve_channel(
        self,
        guild: discord.Guild,
        target_id: int,
        fallback_keyword: str,
    ) -> Optional[discord.abc.Messageable]:
        if guild.id == GUILD_ID:
            ch = guild.get_channel(target_id)
            if ch is None:
                try:
                    ch = await self.bot.fetch_channel(target_id)
                except Exception:
                    ch = None
            if ch is not None:
                return ch

        for ch in guild.text_channels:
            if fallback_keyword in ch.name.lower():
                return ch
        return None

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        if member.bot:
            return
        channel = await self._resolve_channel(member.guild, WELCOME_CHANNEL_ID, "welcome")
        if channel is None:
            return
        try:
            await channel.send(
                content=f"Welcome to **Nexus Royals FC**, {member.mention}!",
                embed=build_welcome_embed(member),
                view=build_welcome_view(member.guild.id),
            )
        except Exception as e:
            print(f"[Welcome] Failed to send welcome message: {e}", flush=True)

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        if member.bot:
            return
        channel = await self._resolve_channel(member.guild, MANAGEMENT_CHANNEL_ID, "management")
        if channel is None:
            return
        try:
            await channel.send(
                content=format_leave_message(member),
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except Exception as e:
            print(f"[Welcome] Failed to send leave alert: {e}", flush=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(WelcomeCog(bot))
