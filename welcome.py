from datetime import datetime
from zoneinfo import ZoneInfo

import discord
from discord import app_commands
from discord.ext import commands

# ==============================================================================
# NEXUS ROYALS FC — CHANNEL IDS & CONFIG
# ==============================================================================

GUILD_ID = 1392881628648308857
WELCOME_CHANNEL_ID = 1393382660046454825
RULES_CHANNEL_ID = 1393200807536627803
ANNOUNCEMENT_CHANNEL_ID = 1393391820045553666
HELP_SUPPORT_CHANNEL_ID = 1541649271852630128
CLUB_CHAT_CHANNEL_ID = 1392881629277716531

CLUB_TZ = ZoneInfo("America/New_York")
GOLD_COLOR = 0xD4AF37


def get_play_window_timestamps() -> tuple[int, int]:
    """Return today's 8:00 PM and 11:00 PM America/New_York Unix timestamps."""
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

    embed = discord.Embed(
        title="Welcome to Nexus Royals FC",
        description=(
            "Welcome to an **award-winning competitive Pro Clubs** organization. "
            "We hold a high standard on and off the pitch—here is how to get started and earn your spot."
        ),
        color=GOLD_COLOR,
    )

    if member.guild.icon:
        embed.set_author(name="NEXUS ROYALS FC", icon_url=member.guild.icon.url)
    else:
        embed.set_author(name="NEXUS ROYALS FC")

    embed.set_thumbnail(url=member.display_avatar.with_size(256).url)

    embed.add_field(
        name="1. Get Access",
        value=(
            f"• Read <#{RULES_CHANNEL_ID}> first.\n"
            f"• Head to <#{HELP_SUPPORT_CHANNEL_ID}> and open a **Tryout** ticket to get set up.\n"
            "• Channels remain role-restricted until full club access is earned."
        ),
        inline=False,
    )

    embed.add_field(
        name="2. How Trials Work",
        value=(
            "• **Unlimited Chances:** Trials are not a one-off—keep trialing until you are ready and earn your spot.\n"
            "• **Competitive Standard:** This is a serious, highly competitive club. Please be patient and wait for an open spot to trial.\n"
            f"• **Be Proactive:** Do not wait for a DM invite. Watch <#{ANNOUNCEMENT_CHANNEL_ID}> and <#{CLUB_CHAT_CHANNEL_ID}> for trial days, "
            "and keep reaching out to **Zerox** and **Psephyr** to get on the pitch."
        ),
        inline=False,
    )

    embed.add_field(
        name="3. Club Schedule",
        value=(
            f"We run **8:00 PM – 11:00 PM EST** "
            f"(<t:{start_ts}:t> – <t:{end_ts}:t> your local time)."
        ),
        inline=False,
    )

    embed.set_footer(text=f"Nexus Royals FC  •  Member #{member.guild.member_count}")
    return embed


class WelcomeCog(commands.Cog):
    welcome_group = app_commands.Group(
        name="welcome",
        description="Manage Nexus Royals FC welcome messages",
        default_permissions=discord.Permissions(manage_messages=True),
    )

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        if member.bot:
            return
        channel = member.guild.get_channel(WELCOME_CHANNEL_ID)
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(WELCOME_CHANNEL_ID)
            except Exception:
                return
        try:
            await channel.send(
                content=f"Welcome to **Nexus Royals FC**, {member.mention}!",
                embed=build_welcome_embed(member),
                view=build_welcome_view(member.guild.id),
            )
        except Exception as e:
            print(f"[Welcome] Failed to send welcome message: {e}", flush=True)

    @welcome_group.command(name="test", description="Preview the welcome message in this channel (staff only)")
    async def welcome_test(self, interaction: discord.Interaction):
        member = interaction.user
        if not isinstance(member, discord.Member):
            await interaction.response.send_message("Run this inside the server.", ephemeral=True)
            return
        await interaction.response.send_message(
            content=f"Welcome to **Nexus Royals FC**, {member.mention}!",
            embed=build_welcome_embed(member),
            view=build_welcome_view(member.guild.id),
            ephemeral=True,
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(WelcomeCog(bot))
    for guild in bot.guilds:
        try:
            bot.tree.copy_global_to(guild=guild)
            synced = await bot.tree.sync(guild=guild)
            names = [c.name for c in synced]
            print(f"[Welcome] Synced {len(synced)} commands to {guild.name}: {names}", flush=True)
        except Exception as e:
            print(f"[Welcome] Guild sync failed for {guild.name}: {e}", flush=True)
