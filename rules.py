from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

ROYAL_GOLD = 0xC9A227


def _is_admin(user: discord.abc.User) -> bool:
    if not isinstance(user, discord.Member):
        return False
    perms = user.guild_permissions
    return perms.administrator or perms.manage_guild


def _find_channel_mention(guild: Optional[discord.Guild], keyword: str, fallback: str) -> str:
    if not guild:
        return fallback
    kw = keyword.lower()
    for ch in guild.text_channels:
        if kw in ch.name.lower():
            return ch.mention
    return fallback


def _find_member_mention(guild: Optional[discord.Guild], keyword: str, fallback: str) -> str:
    if not guild:
        return fallback
    kw = keyword.lower()
    for m in guild.members:
        if kw in m.display_name.lower() or kw in m.name.lower():
            return m.mention
    return fallback


def build_handbook_embed(guild: Optional[discord.Guild] = None) -> discord.Embed:
    ch_help = _find_channel_mention(guild, "help-and-support", "**#help-and-support**")
    ch_chat = _find_channel_mention(guild, "club-chat", "**#club-chat**")

    lines = [
        "# Club Handbook & Standards",
        "-# Official regulations for all Nexus Royals FC members.",
        "",
        "### 01 · Conduct & Respect",
        f"Leave egos at the door. Zero tolerance for toxicity, personal attacks, racism, or hate speech in text, voice, or in-game. Keep content SFW, use designated channels, and respect Management decisions. Use {ch_chat} for general discussion or {ch_help} for private matters.",
        "",
        "### 02 · Attendance & Strikes",
        "Real life always comes first — just communicate early. Unannounced no-shows and repeated lateness are logged by Management and follow a **3-strike escalation** (Warning → Rotation / Suspension → Removal).",
        "",
        "### 03 · Squad Tiers",
        "**Competitive Squad** — Active starters & matchday XI.\n**Reserves** — Rotational depth & priority call-ups.\n**Trialists** — New prospects under evaluation.",
        "",
        "\u200b",
        "-# Select your tier below for full role expectations, attendance rules, and strike policies.",
    ]

    embed = discord.Embed(
        description="\n".join(lines),
        color=ROYAL_GOLD,
    )
    icon_url = guild.icon.url if (guild and guild.icon) else None
    if icon_url:
        embed.set_author(name="NEXUS ROYALS FC  —  OFFICIAL HANDBOOK", icon_url=icon_url)
        embed.set_thumbnail(url=icon_url)
    else:
        embed.set_author(name="NEXUS ROYALS FC  —  OFFICIAL HANDBOOK")

    embed.set_footer(text="Nexus Royals FC  •  Advantage Royals", icon_url=icon_url)
    return embed


def build_comp_embed(guild: Optional[discord.Guild] = None) -> discord.Embed:
    ch_avail = _find_channel_mention(guild, "weekly-availability", "**#weekly-availability**")
    ch_sched = _find_channel_mention(guild, "match-schedule", "**#match-schedule**")
    ch_help = _find_channel_mention(guild, "help-and-support", "**#help-and-support**")

    lines = [
        "# Competitive Squad",
        "-# Full expectations & accountability for active roster starters.",
        "",
        "### 01 · Weekly Availability",
        f"Submit your schedule every week in {ch_avail} before the club deadline. If your plans change after submitting, add a follow-up note immediately.",
        "",
        "### 02 · Matchday Commitment",
        f"Check {ch_sched} and join voice at least **15 minutes before kickoff** for tactical briefing and warmup. Last-minute pullouts impact the entire XI.",
        "",
        "### 03 · Comms & Discipline",
        "Working microphone required for all competitive fixtures. Keep voice calm, clear, and focused on calls — no blaming or arguing mid-match.",
        "",
        "### 04 · Attendance & Strikes",
        "Unannounced no-shows or repeated lateness without notice are logged by Management:\n**1st Strike:** Verbal warning & logged note.\n**2nd Strike:** Bench rotation / temporary suspension from competitive fixtures.\n**3rd Strike:** Removal from roster or permanent ban for severe misconduct.\n"
        f"-# Have an emergency? Notify Management privately via {ch_help}.",
    ]

    embed = discord.Embed(description="\n".join(lines), color=ROYAL_GOLD)
    icon_url = guild.icon.url if (guild and guild.icon) else None
    embed.set_author(name="NEXUS ROYALS FC  —  TIER 01", icon_url=icon_url)
    embed.set_footer(text="Only visible to you  •  Competitive Squad Policy", icon_url=icon_url)
    return embed


def build_reserves_embed(guild: Optional[discord.Guild] = None) -> discord.Embed:
    ch_avail = _find_channel_mention(guild, "weekly-availability", "**#weekly-availability**")
    ch_chat = _find_channel_mention(guild, "club-chat", "**#club-chat**")
    ch_help = _find_channel_mention(guild, "help-and-support", "**#help-and-support**")

    lines = [
        "# Reserves & Call-Ups",
        "-# Full expectations & accountability for squad depth and rotational players.",
        "",
        "### 01 · Stay Ready",
        f"Log your weekly availability in {ch_avail} just like starters. Management prioritizes reliable Reserves who consistently check in.",
        "",
        "### 02 · Matchday Call-Ups",
        "When a starter is unavailable or late, Reserves are called up based on position need, recent attendance, and readiness in voice.",
        "",
        "### 03 · Path to Starting XI",
        f"Strong performances in sessions, clear comms, and dependability put you first in line for permanent Competitive promotion. Stay active in {ch_chat}.",
        "",
        "### 04 · Attendance & Strikes",
        "Accepting a call-up and no-showing, or failing to communicate availability, is logged by Management:\n**1st Strike:** Verbal warning & logged note.\n**2nd Strike:** Lowered call-up priority / temporary suspension.\n**3rd Strike:** Removal from squad or permanent ban for severe misconduct.\n"
        f"-# Need time away or have an emergency? Open a ticket in {ch_help}.",
    ]

    embed = discord.Embed(description="\n".join(lines), color=ROYAL_GOLD)
    icon_url = guild.icon.url if (guild and guild.icon) else None
    embed.set_author(name="NEXUS ROYALS FC  —  TIER 02", icon_url=icon_url)
    embed.set_footer(text="Only visible to you  •  Reserves Policy", icon_url=icon_url)
    return embed


def build_trials_embed(guild: Optional[discord.Guild] = None) -> discord.Embed:
    ch_help = _find_channel_mention(guild, "help-and-support", "**#help-and-support**")
    ch_ann = _find_channel_mention(guild, "announcement", "**#announcement**")
    ch_chat = _find_channel_mention(guild, "club-chat", "**#club-chat**")
    m_zerox = _find_member_mention(guild, "zerox", "**@Zerox | DM**")
    m_psephyr = _find_member_mention(guild, "psephyr", "**@Psephyr**")

    lines = [
        "# Trialist Pathway",
        "-# How tryouts, evaluation, and attendance standards work.",
        "",
        "### 01 · Getting Set Up",
        f"Open a **Tryout** ticket in {ch_help} to register your preferred positions and availability. Channels remain role-restricted until full membership is earned.",
        "",
        "### 02 · Stay Proactive",
        f"Don't wait for a DM invite. Watch {ch_ann} and {ch_chat} for open sessions, and reach out to {m_zerox} or {m_psephyr} to get on the pitch.",
        "",
        "### 03 · What We Evaluate",
        "Trials are not a single-game test. Management evaluates **composure, tactical discipline, comms, attitude, and reliability** across multiple sessions.",
        "",
        "### 04 · Attendance & Trial Standing",
        "Reliability is a major part of your evaluation. Always give advance notice if you cannot make a scheduled trial:\n**1st Strike:** Verbal warning & logged note.\n**2nd Strike:** Trial paused or extended review.\n**3rd Strike:** Trial ended & removal from server (immediate removal for misconduct).\n"
        f"-# Questions or scheduling issues? Reach out in {ch_help}.",
    ]

    embed = discord.Embed(description="\n".join(lines), color=ROYAL_GOLD)
    icon_url = guild.icon.url if (guild and guild.icon) else None
    embed.set_author(name="NEXUS ROYALS FC  —  TIER 03", icon_url=icon_url)
    embed.set_footer(text="Only visible to you  •  Trialist Policy", icon_url=icon_url)
    return embed


class ClubHandbookView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Competitive Squad",
        style=discord.ButtonStyle.secondary,
        custom_id="nrfc_rules:comp",
        row=0,
    )
    async def btn_comp(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(embed=build_comp_embed(interaction.guild), ephemeral=True)

    @discord.ui.button(
        label="Reserves",
        style=discord.ButtonStyle.secondary,
        custom_id="nrfc_rules:reserves",
        row=0,
    )
    async def btn_reserves(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(embed=build_reserves_embed(interaction.guild), ephemeral=True)

    @discord.ui.button(
        label="Trialists",
        style=discord.ButtonStyle.secondary,
        custom_id="nrfc_rules:trials",
        row=0,
    )
    async def btn_trials(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(embed=build_trials_embed(interaction.guild), ephemeral=True)


class RulesCog(commands.Cog):
    rules_group = app_commands.Group(
        name="rules",
        description="Preview and publish the interactive Nexus Royals FC Club Handbook",
    )

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self) -> None:
        self.bot.add_view(ClubHandbookView())

    @rules_group.command(name="preview", description="Preview the interactive Club Handbook privately")
    async def rules_preview(self, interaction: discord.Interaction):
        embed = build_handbook_embed(interaction.guild)
        await interaction.response.send_message(
            embed=embed,
            view=ClubHandbookView(),
            ephemeral=True,
        )

    @rules_group.command(name="post", description="Publish the interactive Club Handbook to a channel")
    @app_commands.describe(channel="Optional channel to post in (defaults to current channel)")
    async def rules_post(
        self,
        interaction: discord.Interaction,
        channel: Optional[discord.TextChannel] = None,
    ):
        if not _is_admin(interaction.user):
            await interaction.response.send_message("Only Club Management can publish the handbook.", ephemeral=True)
            return

        target = channel or interaction.channel
        if not isinstance(target, (discord.TextChannel, discord.Thread)):
            await interaction.response.send_message("Please select a valid text channel.", ephemeral=True)
            return

        embed = build_handbook_embed(interaction.guild)
        await target.send(embed=embed, view=ClubHandbookView())
        await interaction.response.send_message(f"Published the Club Handbook in {target.mention}.", ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(RulesCog(bot))
