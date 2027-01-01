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


def _find_role_mention(guild: Optional[discord.Guild], keyword: str, fallback: str) -> str:
    if not guild:
        return fallback
    kw = keyword.lower()
    for role in guild.roles:
        if role.name.lower() == kw or kw in role.name.lower():
            return role.mention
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
    ch_avail = _find_channel_mention(guild, "weekly-availability", "**#weekly-availability**")
    ch_sched = _find_channel_mention(guild, "match-schedule", "**#match-schedule**")
    ch_ann = _find_channel_mention(guild, "announcement", "**#announcement**")
    ch_lineup = _find_channel_mention(guild, "starting-lineup", "**#starting-lineup**")
    ch_chat = _find_channel_mention(guild, "club-chat", "**#club-chat**")
    r_admin = _find_role_mention(guild, "admin", "**@Admin**")
    r_trial = _find_role_mention(guild, "trial", "**@Trial**")
    m_zerox = _find_member_mention(guild, "zerox", "**@Zerox | DM**")
    icon_url = guild.icon.url if (guild and guild.icon) else None

    lines = [
        "# Nexus Royals FC",
        "Nexus Royals FC is a proud, championship-winning competitive club competing across top leagues — keeping things balanced, competitive, and welcoming for every player.",
        "",
        "### 01 · Competitive Standard & Prizes",
        "• **Earned Spots:** No starting spot is permanent. Playing time is earned through availability, showing up on your committed days, performance, and team chemistry.",
        "• **Knockouts & Finals:** From the knockout stages onward, lineups are selected strictly on current form and chemistry — regular rotations may not apply.",
        f"• **Fairness & Votes:** Standards apply equally with zero favoritism. Promotions, demotions, and replacements are decided by starter votes, with {r_admin} holding final say.",
        "• **Prize Money:** Cash prizes are split fairly based on most verified match appearances in that specific league or tournament.",
        "",
        "### 02 · Matchday Operations",
        "• **Club Hours:** `8:00 PM – 11:00 PM EST` — warm-up starts at **8:00 PM EST sharp**.",
        f"• **RSVP & Lineups:** Log weekly availability in {ch_avail} and monitor {ch_sched} & {ch_ann}. Official lineups post in {ch_lineup} and lock at check-in.",
        f"• **Reserves:** Tap **\"Ready to sub in\"**, post in {ch_chat}, or DM {m_zerox} to step in — perform well when called upon and the starting spot is yours.",
        f"• **Position Channels & Rotations:** Schedules may be split by mutual agreement or {r_admin} rotation. Use your dedicated position channel (`ST`, `CB`, `GK`, etc.) to share builds, cover shifts, and coordinate depth.",
        f"• **Advance Notice & Check-Out:** If missing a scheduled day is unavoidable, notify both {ch_chat} and {r_admin} in advance for coverage, and check out in {ch_chat} before logging off after games.",
        "",
        "### 03 · Accountability & Penalties",
        "• **Losing Your Starting Spot:** Missing RSVP'd days, pulling out in the final hour, or leaving mid-session costs your starting spot.",
        f"• **Losing Full Access:** Going inactive or ghosting without communication reverts your club role back to {r_trial}.",
        "• **Permanent Ban:** Leaking club tactics/internal info or playing for another club during our scheduled hours (`8:00 PM – 11:00 PM EST`) results in an immediate, permanent ban.",
        "",
        "\u200b",
        "-# Select any button below for full details on Competitive, Matchday, Reserves, Trials, and Server Conduct.",
    ]

    embed = discord.Embed(description="\n".join(lines), color=ROYAL_GOLD)
    if icon_url:
        embed.set_author(name="NEXUS ROYALS FC  —  OFFICIAL HANDBOOK", icon_url=icon_url)
    else:
        embed.set_author(name="NEXUS ROYALS FC  —  OFFICIAL HANDBOOK")
    embed.set_footer(text="Nexus Royals FC  •  Advantage Royals", icon_url=icon_url)
    return embed


def build_comp_details_embed(guild: Optional[discord.Guild] = None) -> discord.Embed:
    ch_avail = _find_channel_mention(guild, "weekly-availability", "**#weekly-availability**")
    ch_lineup = _find_channel_mention(guild, "starting-lineup", "**#starting-lineup**")
    ch_chat = _find_channel_mention(guild, "club-chat", "**#club-chat**")
    r_admin = _find_role_mention(guild, "admin", "**@Admin**")
    icon_url = guild.icon.url if (guild and guild.icon) else None

    lines = [
        "# Competitive & Prizes",
        "-# Detailed breakdown for active starters and tournament squads.",
        "",
        "### Earned Starting Spots",
        f"• Starting roles are never guaranteed on reputation. Every week, selection in {ch_lineup} reflects consistent check-ins in {ch_avail}, showing up on your committed days, on-pitch execution, tactical discipline, and chemistry with the XI.",
        "",
        "### Knockout & Finals Protocol",
        "• Group/league stages balance competitive consistency with squad depth and agreed rotations.",
        "• Once knockout rounds or finals begin, the strongest in-form lineup with proven chemistry plays to secure the trophy.",
        "",
        "### Starter Votes & Governance",
        f"• No inner circles or favoritism. Roster promotions, demotions, and starter replacements are put to confidential starter votes, with {r_admin} holding final sign-off to protect club balance.",
        "",
        "### Prize Money Distribution",
        "• All cash winnings from leagues or tournaments are awarded based on **most verified match appearances** recorded during that specific competition.",
        "",
        "### Starter Accountability",
        "• Missing an RSVP'd matchday, pulling out within the final hour, or leaving mid-session forfeits your starting spot immediately.",
        f"• **Advance Notice & Check-Out:** If missing a scheduled day is unavoidable, notify both {ch_chat} and {r_admin} in advance for coverage, and check out in {ch_chat} before logging off after games.",
    ]

    embed = discord.Embed(description="\n".join(lines), color=ROYAL_GOLD)
    embed.set_author(name="NEXUS ROYALS FC  —  COMPETITIVE & PRIZES", icon_url=icon_url)
    embed.set_footer(text="Visible only to you  •  Competitive Standard & Prizes", icon_url=icon_url)
    return embed


def build_matchday_embed(guild: Optional[discord.Guild] = None) -> discord.Embed:
    ch_avail = _find_channel_mention(guild, "weekly-availability", "**#weekly-availability**")
    ch_sched = _find_channel_mention(guild, "match-schedule", "**#match-schedule**")
    ch_ann = _find_channel_mention(guild, "announcement", "**#announcement**")
    ch_lineup = _find_channel_mention(guild, "starting-lineup", "**#starting-lineup**")
    ch_chat = _find_channel_mention(guild, "club-chat", "**#club-chat**")
    r_admin = _find_role_mention(guild, "admin", "**@Admin**")
    icon_url = guild.icon.url if (guild and guild.icon) else None

    lines = [
        "# Matchday Operations",
        "-# Daily flow (8:00 PM – 11:00 PM EST), lineups, and position units.",
        "",
        "### Matchday Timeline",
        "• **8:00 PM EST Sharp:** Warm-up and voice briefing begin. Be in voice and ready before fixtures kick off.",
        f"• **RSVP & Lineup Lock:** Log your days in {ch_avail} and monitor {ch_sched} & {ch_ann}. Official lineups post in {ch_lineup} and lock at check-in.",
        "",
        "### Position Channels & Shared Shifts",
        f"• Use your dedicated position channel (`ST`, `CB`, `GK`, etc.) to share builds, coordinate depth, and split `8:00 PM – 11:00 PM EST` shifts by mutual agreement or {r_admin} rotation.",
        "",
        "### Advance Notice & Post-Match Check-Out",
        f"• **Advance Notice:** If missing a scheduled day is unavoidable, notify both {ch_chat} and {r_admin} in advance for coverage.",
        f"• **Check-Out:** Always check out in {ch_chat} before logging off after games — never disappear mid-session.",
    ]

    embed = discord.Embed(description="\n".join(lines), color=ROYAL_GOLD)
    embed.set_author(name="NEXUS ROYALS FC  —  MATCHDAY OPERATIONS", icon_url=icon_url)
    embed.set_footer(text="Visible only to you  •  Matchday Operations", icon_url=icon_url)
    return embed


def build_reserves_embed(guild: Optional[discord.Guild] = None) -> discord.Embed:
    ch_avail = _find_channel_mention(guild, "weekly-availability", "**#weekly-availability**")
    ch_chat = _find_channel_mention(guild, "club-chat", "**#club-chat**")
    m_zerox = _find_member_mention(guild, "zerox", "**@Zerox | DM**")
    icon_url = guild.icon.url if (guild and guild.icon) else None

    lines = [
        "# Reserves & Starting XI Path",
        "-# You passed your trial — you are comp-ready and part of the squad.",
        "",
        "### Comp-Ready Squad Members",
        "• Being a Reserve means you have already proven your quality, passed your trial, and are ready for competitive play. Every Reserve receives full support, encouragement, and real opportunities to play.",
        "",
        "### Grabbing an Open Spot",
        "• Starting spots are never locked forever — an opening can come up at any time. Stay sharp, stay active, and be ready to seize that spot the moment it opens.",
        "• Because Nexus Royals FC is a competitive club, consistent **availability and strong performance** can directly replace a current starter.",
        "",
        "### How to Step In on Matchnights",
        f"• Log your weekly schedule in {ch_avail} so Management knows when you are available.",
        f"• On matchdays, click **\"Ready to sub in\"**, post in {ch_chat}, or DM {m_zerox} to step onto the pitch — deliver when called upon and the starting spot is yours.",
    ]

    embed = discord.Embed(description="\n".join(lines), color=ROYAL_GOLD)
    embed.set_author(name="NEXUS ROYALS FC  —  RESERVES", icon_url=icon_url)
    embed.set_footer(text="Visible only to you  •  Reserves Policy", icon_url=icon_url)
    return embed


def build_trials_embed(guild: Optional[discord.Guild] = None) -> discord.Embed:
    ch_help = _find_channel_mention(guild, "help-and-support", "**#help-and-support**")
    ch_ann = _find_channel_mention(guild, "announcement", "**#announcement**")
    ch_chat = _find_channel_mention(guild, "club-chat", "**#club-chat**")
    r_trial = _find_role_mention(guild, "trial", "**@Trial**")
    m_zerox = _find_member_mention(guild, "zerox", "**@Zerox | DM**")
    m_psephyr = _find_member_mention(guild, "psephyr", "**@Psephyr**")
    icon_url = guild.icon.url if (guild and guild.icon) else None

    lines = [
        "# Trial Players",
        "-# Section 04 — How tryouts, training days, and full squad promotion work.",
        "",
        "### 01 · Getting Access",
        f"• Open a **Tryout** ticket in {ch_help} with your primary/secondary positions and availability to get set up.",
        f"• Internal club channels remain role-restricted under {r_trial} until full membership is earned.",
        "",
        "### 02 · Join Training Days to Earn Your Spot",
        "• Trialists **must actively join training days** to showcase their game and earn a spot in the squad.",
        "• Trials are never a single-match judgment — take your time until you feel settled, stay patient while waiting for an opening, and let Management evaluate your composure, comms, chemistry, and consistency across sessions.",
        "",
        "### 03 · Stay Proactive",
        f"• Do not wait passively for a personal DM invite. Watch {ch_ann} and {ch_chat} around `8:00 PM – 11:00 PM EST` for training and trial sessions.",
        f"• Reach out directly to {m_zerox} or {m_psephyr} when squads are forming to get on the pitch.",
        "",
        "### 04 · Trial Standing & Accountability",
        "• Communicate early if you commit to a session and cannot make it. Extended inactivity keeps your account restricted, and playing for rival clubs during club hours carries a permanent ban.",
    ]

    embed = discord.Embed(description="\n".join(lines), color=ROYAL_GOLD)
    embed.set_author(name="NEXUS ROYALS FC  —  SECTION 04 · TRIAL PLAYERS", icon_url=icon_url)
    embed.set_footer(text="Visible only to you  •  Trialist Pathway", icon_url=icon_url)
    return embed


def build_conduct_embed(guild: Optional[discord.Guild] = None) -> discord.Embed:
    ch_chat = _find_channel_mention(guild, "club-chat", "**#club-chat**")
    ch_help = _find_channel_mention(guild, "help-and-support", "**#help-and-support**")
    r_admin = _find_role_mention(guild, "admin", "**@Admin**")
    icon_url = guild.icon.url if (guild and guild.icon) else None

    lines = [
        "# Server Conduct",
        "-# Section 05 — Mandatory behavioral standards for every member.",
        "",
        "### 01 · Team First",
        "• Leave egos at the door — whether starting, rotating, or trialing, every decision is made to help the club win.",
        f"• Drop questions, tactical ideas, or constructive feedback in {ch_chat}, or open a private ticket in {ch_help} for personal or sensitive issues.",
        "",
        "### 02 · Zero Tolerance & Respectful Language",
        "• **No foul language**, toxicity, personal attacks, mid-game blaming, racism, or hate speech in text channels, voice comms, or in-game chat. Severe violations result in immediate removal.",
        "",
        "### 03 · Club Standards & Integrity",
        f"• Keep all content SFW, post in the appropriate channels, no unapproved self-promotion, and respect {r_admin} decisions.",
        "• Protect club privacy: leaking tactics, lineups, or internal discussions — or playing for another club during Nexus Royals FC hours (`8:00 PM – 11:00 PM EST`) — results in an immediate, permanent ban.",
    ]

    embed = discord.Embed(description="\n".join(lines), color=ROYAL_GOLD)
    embed.set_author(name="NEXUS ROYALS FC  —  SECTION 05 · SERVER CONDUCT", icon_url=icon_url)
    embed.set_footer(text="Visible only to you  •  Server Conduct", icon_url=icon_url)
    return embed


class ClubHandbookView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Competitive & Prizes",
        style=discord.ButtonStyle.secondary,
        custom_id="nrfc_rules:comp",
        row=0,
    )
    async def btn_comp(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(embed=build_comp_details_embed(interaction.guild), ephemeral=True)

    @discord.ui.button(
        label="Matchday",
        style=discord.ButtonStyle.secondary,
        custom_id="nrfc_rules:matchday",
        row=0,
    )
    async def btn_matchday(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(embed=build_matchday_embed(interaction.guild), ephemeral=True)

    @discord.ui.button(
        label="Reserves",
        style=discord.ButtonStyle.secondary,
        custom_id="nrfc_rules:reserves",
        row=1,
    )
    async def btn_reserves(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(embed=build_reserves_embed(interaction.guild), ephemeral=True)

    @discord.ui.button(
        label="Trial Players",
        style=discord.ButtonStyle.secondary,
        custom_id="nrfc_rules:trials",
        row=1,
    )
    async def btn_trials(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(embed=build_trials_embed(interaction.guild), ephemeral=True)

    @discord.ui.button(
        label="Server Conduct",
        style=discord.ButtonStyle.secondary,
        custom_id="nrfc_rules:conduct",
        row=2,
    )
    async def btn_conduct(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(embed=build_conduct_embed(interaction.guild), ephemeral=True)


class RulesCog(commands.Cog):
    rules_group = app_commands.Group(
        name="rules",
        description="Preview and publish the official Nexus Royals FC Club Handbook",
    )

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self) -> None:
        self.bot.add_view(ClubHandbookView())

    @rules_group.command(name="preview", description="Preview the Club Handbook privately")
    async def rules_preview(self, interaction: discord.Interaction):
        await interaction.response.send_message(
            embed=build_handbook_embed(interaction.guild),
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

        await target.send(embed=build_handbook_embed(interaction.guild), view=ClubHandbookView())
        await interaction.response.send_message(f"Published the Club Handbook in {target.mention}.", ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(RulesCog(bot))
