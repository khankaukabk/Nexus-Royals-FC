from typing import List, Optional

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


def build_handbook_embeds(guild: Optional[discord.Guild] = None) -> List[discord.Embed]:
    ch_help = _find_channel_mention(guild, "help-and-support", "**#help-and-support**")
    ch_chat = _find_channel_mention(guild, "club-chat", "**#club-chat**")
    ch_ann = _find_channel_mention(guild, "announcement", "**#announcement**")
    ch_avail = _find_channel_mention(guild, "availability", "**#availability**")
    m_zerox = _find_member_mention(guild, "zerox", "**@Zerox | DM**")
    m_psephyr = _find_member_mention(guild, "psephyr", "**@Psephyr**")
    icon_url = guild.icon.url if (guild and guild.icon) else None

    conduct_lines = [
        "# Club Charter",
        "-# Mandatory standards for every Nexus Royals FC member.",
        "",
        "`01`  **CONDUCT & RESPECT**",
        "• **Zero Tolerance:** No toxicity, racism, hate speech, or personal attacks — immediate removal.",
        f"• **Team First:** Leave egos at the door. Use {ch_chat} for discussion and {ch_help} for private matters.",
        "• **Server Etiquette:** Keep channels SFW and on-topic, no unapproved promo, and respect Management calls.",
        "",
        "`02`  **SCHEDULING & MATCHDAYS**",
        f"• **Weekly Check-In:** Log availability on time in {ch_avail}. Notes lock after **24h** (updates append).",
        "• **Match Readiness:** Join voice **15 mins before kickoff** with clear, calm tactical comms.",
        "",
        "`03`  **ATTENDANCE & 3-STRIKE POLICY**",
        "• **Advance Notice:** Real life comes first — notify Management early if plans change.",
        "• **Escalation:** `STRIKE 1` Warning  ·  `STRIKE 2` Rotation / Suspension  ·  `STRIKE 3` Removal",
    ]

    embed_conduct = discord.Embed(
        description="\n".join(conduct_lines),
        color=ROYAL_GOLD,
    )
    if icon_url:
        embed_conduct.set_author(name="NEXUS ROYALS FC  —  CODE OF CONDUCT", icon_url=icon_url)
    else:
        embed_conduct.set_author(name="NEXUS ROYALS FC  —  CODE OF CONDUCT")

    tier_lines = [
        "# Squad Standards",
        "-# Core expectations by roster tier — scan below or open your full tier guide.",
        "",
        "`TIER 01`  **COMPETITIVE SQUAD**",
        "• Mandatory weekly availability, working mic, and 15-minute pre-match briefing.",
        "• Starting spots are kept through consistency, tactical discipline, and reliability.",
        "",
        "`TIER 02`  **RESERVES & CALL-UPS**",
        "• Submit weekly availability to stay first in line for matchday call-ups.",
        "• Dependable attendance and strong session form earn Starting XI promotion.",
        "",
        "`TIER 03`  **TRIALIST PATHWAY**",
        f"• Open a **Tryout** ticket in {ch_help} — channels remain role-restricted during trials.",
        f"• Watch {ch_ann} & {ch_chat} and contact {m_zerox} or {m_psephyr} to get on the pitch.",
        "",
        "\u200b",
        "-# Open the directory menu below for full role regulations and strike policies.",
    ]

    embed_tiers = discord.Embed(
        description="\n".join(tier_lines),
        color=ROYAL_GOLD,
    )
    embed_tiers.set_footer(text="Nexus Royals FC  •  Official Club Handbook", icon_url=icon_url)

    return [embed_conduct, embed_tiers]


def build_comp_embed(guild: Optional[discord.Guild] = None) -> discord.Embed:
    ch_avail = _find_channel_mention(guild, "availability", "**#availability**")
    ch_sched = _find_channel_mention(guild, "schedule", "**#schedule**")
    ch_help = _find_channel_mention(guild, "help-and-support", "**#help-and-support**")
    icon_url = guild.icon.url if (guild and guild.icon) else None

    lines = [
        "# Competitive Squad",
        "-# Full regulations for active Starting XI & competitive roster members.",
        "",
        "`01`  **WEEKLY AVAILABILITY**",
        f"• Submit your days in {ch_avail} before the weekly deadline.",
        "• Notes lock after **24 hours** for transparency — use **Add Follow-Up** if plans change.",
        "",
        "`02`  **MATCHDAY COMMITMENT**",
        f"• Confirm fixtures in {ch_sched} and be in voice **15 minutes prior to kickoff**.",
        "• Last-minute pullouts disrupt the entire XI and must be reported as early as possible.",
        "",
        "`03`  **COMMS & TACTICAL DISCIPLINE**",
        "• Working microphone required in all competitive matches.",
        "• Keep comms calm, concise, and tactical — zero mid-match arguing or blaming.",
        "",
        "`04`  **ATTENDANCE & STRIKES**",
        "• `STRIKE 1` — Formal warning & logged attendance note.",
        "• `STRIKE 2` — Rotation to Reserves / temporary fixture suspension.",
        "• `STRIKE 3` — Removal from competitive roster (immediate ban for severe misconduct).",
        f"-# Emergency? Open a private ticket in {ch_help}.",
    ]

    embed = discord.Embed(description="\n".join(lines), color=ROYAL_GOLD)
    embed.set_author(name="NEXUS ROYALS FC  —  TIER 01 REGULATIONS", icon_url=icon_url)
    embed.set_footer(text="Visible only to you  •  Competitive Squad", icon_url=icon_url)
    return embed


def build_reserves_embed(guild: Optional[discord.Guild] = None) -> discord.Embed:
    ch_avail = _find_channel_mention(guild, "availability", "**#availability**")
    ch_chat = _find_channel_mention(guild, "club-chat", "**#club-chat**")
    ch_help = _find_channel_mention(guild, "help-and-support", "**#help-and-support**")
    icon_url = guild.icon.url if (guild and guild.icon) else None

    lines = [
        "# Reserves & Call-Ups",
        "-# Full regulations for rotational squad depth.",
        "",
        "`01`  **AVAILABILITY & READINESS**",
        f"• Log your weekly schedule in {ch_avail} just like active starters.",
        "• Call-up priority goes to Reserves who check in consistently and stay ready around match hours.",
        "",
        "`02`  **MATCHDAY CALL-UPS**",
        "• When a starter is absent or late, Reserves step in based on position fit and recent attendance.",
        "• Once you confirm a call-up, standard matchday punctuality (15m pre-kickoff) applies.",
        "",
        "`03`  **PATH TO STARTING XI**",
        f"• Strong session performances, composure on the ball, and active presence in {ch_chat} put you first in line for permanent Competitive promotion.",
        "",
        "`04`  **ATTENDANCE & STRIKES**",
        "• `STRIKE 1` — Formal warning & logged note (for missed confirmed call-ups or silence).",
        "• `STRIKE 2` — Lowered call-up priority / temporary suspension.",
        "• `STRIKE 3` — Removal from squad roster.",
        f"-# Need extended time away? Notify Management in {ch_help}.",
    ]

    embed = discord.Embed(description="\n".join(lines), color=ROYAL_GOLD)
    embed.set_author(name="NEXUS ROYALS FC  —  TIER 02 REGULATIONS", icon_url=icon_url)
    embed.set_footer(text="Visible only to you  •  Reserves & Call-Ups", icon_url=icon_url)
    return embed


def build_trials_embed(guild: Optional[discord.Guild] = None) -> discord.Embed:
    ch_help = _find_channel_mention(guild, "help-and-support", "**#help-and-support**")
    ch_ann = _find_channel_mention(guild, "announcement", "**#announcement**")
    ch_chat = _find_channel_mention(guild, "club-chat", "**#club-chat**")
    m_zerox = _find_member_mention(guild, "zerox", "**@Zerox | DM**")
    m_psephyr = _find_member_mention(guild, "psephyr", "**@Psephyr**")
    icon_url = guild.icon.url if (guild and guild.icon) else None

    lines = [
        "# Trialist Pathway",
        "-# Full guide to tryouts, evaluation criteria, and earning a roster spot.",
        "",
        "`01`  **GETTING ACCESS**",
        f"• Open a **Tryout** ticket in {ch_help} with your primary/secondary positions and timezone.",
        "• Server channels remain role-restricted until your trial is completed.",
        "",
        "`02`  **GETTING ON THE PITCH**",
        f"• Do not wait for a personal DM invite — watch {ch_ann} and {ch_chat} for trial sessions.",
        f"• Reach out proactively to {m_zerox} or {m_psephyr} when lineups are forming.",
        "",
        "`03`  **EVALUATION CRITERIA**",
        "• Trials span multiple sessions — take your time and play your natural game.",
        "• Management assesses **positional discipline, composure, comms, attitude, and reliability**.",
        "",
        "`04`  **TRIAL ATTENDANCE & STANDING**",
        "• `STRIKE 1` — Verbal warning for missing a confirmed trial session without notice.",
        "• `STRIKE 2` — Trial paused or extended review period.",
        "• `STRIKE 3` — Trial terminated & removal from server.",
        f"-# Questions about your trial status? Ask inside your {ch_help} ticket.",
    ]

    embed = discord.Embed(description="\n".join(lines), color=ROYAL_GOLD)
    embed.set_author(name="NEXUS ROYALS FC  —  TIER 03 REGULATIONS", icon_url=icon_url)
    embed.set_footer(text="Visible only to you  •  Trialist Pathway", icon_url=icon_url)
    return embed


class TierDirectorySelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(
                label="01 · Competitive Squad",
                value="comp",
                description="Starter expectations, comms, matchday check-in & strikes",
            ),
            discord.SelectOption(
                label="02 · Reserves & Call-Ups",
                value="reserves",
                description="Call-up priority, readiness & path to the Starting XI",
            ),
            discord.SelectOption(
                label="03 · Trialist Pathway",
                value="trials",
                description="Tryout setup, evaluation criteria & trial standing",
            ),
        ]
        super().__init__(
            placeholder="Inspect full tier regulations…",
            min_values=1,
            max_values=1,
            options=options,
            custom_id="nrfc_rules:directory",
            row=0,
        )

    async def callback(self, interaction: discord.Interaction):
        choice = self.values[0]
        if choice == "comp":
            embed = build_comp_embed(interaction.guild)
        elif choice == "reserves":
            embed = build_reserves_embed(interaction.guild)
        else:
            embed = build_trials_embed(interaction.guild)
        await interaction.response.send_message(embed=embed, ephemeral=True)


class ClubHandbookView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(TierDirectorySelect())


class RulesCog(commands.Cog):
    rules_group = app_commands.Group(
        name="rules",
        description="Preview and publish the interactive Nexus Royals FC Club Handbook",
    )

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self) -> None:
        self.bot.add_view(ClubHandbookView())

    @rules_group.command(name="preview", description="Preview the 2-card Club Handbook privately")
    async def rules_preview(self, interaction: discord.Interaction):
        await interaction.response.send_message(
            embeds=build_handbook_embeds(interaction.guild),
            view=ClubHandbookView(),
            ephemeral=True,
        )

    @rules_group.command(name="post", description="Publish the Club Handbook to a channel")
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

        await target.send(embeds=build_handbook_embeds(interaction.guild), view=ClubHandbookView())
        await interaction.response.send_message(f"Published the Club Handbook in {target.mention}.", ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(RulesCog(bot))
