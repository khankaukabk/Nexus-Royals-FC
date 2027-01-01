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
        "### 01 · Team First",
        f"Leave egos at the door. Share constructive feedback in {ch_chat}, or open a private ticket in {ch_help} for sensitive matters.",
        "",
        "### 02 · Zero Tolerance",
        "No toxicity, personal attacks, racism, or hate speech — in text, voice, or in-game. Violations result in immediate removal.",
        "",
        "### 03 · Server Etiquette",
        "Keep content SFW, use designated channels, no unapproved self-promotion, and respect Management decisions.",
        "",
        "\u200b",
        "-# Select your tier below to view your full role expectations.",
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

    lines = [
        "# Competitive Squad",
        "-# Expectations for active roster starters.",
        "",
        "### 01 · Weekly Availability",
        f"Submit your schedule every week in {ch_avail} before the club deadline. If your plans change after submitting, add a follow-up note immediately.",
        "",
        "### 02 · Matchday Commitment",
        f"Check {ch_sched} and join voice at least **15 minutes before kickoff** for tactical briefing and warmup. Last-minute pullouts hurt the entire XI.",
        "",
        "### 03 · Comms & Discipline",
        "Working microphone required for all competitive fixtures. Keep voice calm, clear, and focused on calls — no blaming or arguing mid-match.",
        "",
        "### 04 · Retaining Your Spot",
        "Starting places are earned on consistency, tactical discipline, and reliability. Repeated absences or poor attitude may result in rotation to Reserves.",
    ]

    embed = discord.Embed(description="\n".join(lines), color=ROYAL_GOLD)
    icon_url = guild.icon.url if (guild and guild.icon) else None
    embed.set_author(name="NEXUS ROYALS FC  —  TIER 01", icon_url=icon_url)
    embed.set_footer(text="Only visible to you  •  Competitive Squad Policy", icon_url=icon_url)
    return embed


def build_reserves_embed(guild: Optional[discord.Guild] = None) -> discord.Embed:
    ch_avail = _find_channel_mention(guild, "weekly-availability", "**#weekly-availability**")
    ch_chat = _find_channel_mention(guild, "club-chat", "**#club-chat**")

    lines = [
        "# Reserves & Call-Ups",
        "-# Expectations for squad depth and rotational players.",
        "",
        "### 01 · Stay Ready",
        f"Log your weekly availability in {ch_avail} just like starters. Management prioritizes reliable Reserves who consistently check in.",
        "",
        "### 02 · Matchday Call-Ups",
        "When a starter is unavailable or late, Reserves are called up based on position need, recent attendance, and readiness in voice.",
        "",
        "### 03 · Path to Starting XI",
        f"Strong performances in sessions, clear comms, and dependability put you first in line for permanent Competitive promotion. Stay active in {ch_chat}.",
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
        "-# How tryouts, evaluation, and full access work.",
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
        "### 04 · Promotion & Feedback",
        "Stay patient while waiting for an opening. Management will review your trial and follow up privately with feedback or a formal squad offer.",
    ]

    embed = discord.Embed(description="\n".join(lines), color=ROYAL_GOLD)
    icon_url = guild.icon.url if (guild and guild.icon) else None
    embed.set_author(name="NEXUS ROYALS FC  —  TIER 03", icon_url=icon_url)
    embed.set_footer(text="Only visible to you  •  Trialist Policy", icon_url=icon_url)
    return embed


def build_strikes_embed(guild: Optional[discord.Guild] = None) -> discord.Embed:
    ch_help = _find_channel_mention(guild, "help-and-support", "**#help-and-support**")

    lines = [
        "# Attendance & Strikes",
        "-# Accountability standards across all squads.",
        "",
        "### 01 · Advance Notice",
        "Real life always comes first — just communicate early. Notify Management or update your availability note as soon as you know you cannot make a session.",
        "",
        "### 02 · No-Shows & Lateness",
        "Unannounced no-shows or repeated lateness without notice are logged by Management and directly impact starting selection.",
        "",
        "### 03 · Strike Escalation",
        "**1st Offense:** Verbal warning & logged note.\n**2nd Offense:** Bench rotation / temporary suspension from competitive fixtures.\n**3rd Offense:** Removal from roster or permanent ban for severe misconduct.",
        "",
        "### 04 · Appeals & Private Issues",
        f"If you have an emergency or need to discuss a situation privately, open a ticket in {ch_help}.",
    ]

    embed = discord.Embed(description="\n".join(lines), color=ROYAL_GOLD)
    icon_url = guild.icon.url if (guild and guild.icon) else None
    embed.set_author(name="NEXUS ROYALS FC  —  CONDUCT & STRIKES", icon_url=icon_url)
    embed.set_footer(text="Only visible to you  •  Accountability Policy", icon_url=icon_url)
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
        row=1,
    )
    async def btn_trials(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(embed=build_trials_embed(interaction.guild), ephemeral=True)

    @discord.ui.button(
        label="Attendance & Strikes",
        style=discord.ButtonStyle.secondary,
        custom_id="nrfc_rules:strikes",
        row=1,
    )
    async def btn_strikes(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(embed=build_strikes_embed(interaction.guild), ephemeral=True)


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
