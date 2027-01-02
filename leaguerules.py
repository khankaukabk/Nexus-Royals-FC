import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import discord
from discord import app_commands
from discord.ext import commands

LEAGUE_RULES_FILE = Path("league_rules.json")
ROYAL_GOLD = 0xC9A227
PCA_CONTENT_VERSION = "s12_v2_mobile"


def _is_admin(user: discord.abc.User) -> bool:
    if not isinstance(user, discord.Member):
        return False
    perms = user.guild_permissions
    return perms.administrator or perms.manage_guild


def _default_pca_league() -> Dict[str, Any]:
    return {
        "code": "PCA",
        "name": "Pro Clubs Association (PCA)",
        "season": "Season 12  •  Quick Player Guide",
        "content_version": PCA_CONTENT_VERSION,
        "channels": {
            "rules_channel_id": None,
            "scoreboard_channel_id": None,
            "fixture_channel_id": None,
        },
        "posted_message": {
            "channel_id": None,
            "message_id": None,
        },
        "quick_sections": [
            {
                "title": "📏 HEIGHT LIMITS & HALFTIME CHECK",
                "body": (
                    "• **CB:** Max `6'2\"`\n"
                    "• **All Other Outfield:** Max `6'0\"`\n"
                    "• **GK:** Any height\n"
                    "• **Halftime Video:** Streamer must open Team Management at halftime, scroll every player's height (**no subs**), and show the halftime score screen.\n"
                    "• **No video = automatic `1-0` loss.**"
                ),
            },
            {
                "title": "🚫 NO IN-GAME SUBS & CHIP GLITCH",
                "body": (
                    "• **No Subs During a Match:** Making a sub = **automatic forfeit** + possible points lost.\n"
                    "• **Chip Shots:** Don't abuse chip shots or chipped crosses to glitch the GK. Normal chips when the GK rushes out are fine. If an opponent does it, **finish the game** and clip it."
                ),
            },
            {
                "title": "👥 ROSTERS & ACCOUNTS",
                "body": (
                    "• **Registered Account Only:** Play only on your exact **UCA.GG** registered EA account. No sharing accounts or borrowing players.\n"
                    "• **Signing Cutoff:** Must be signed on UCA.GG by **`8:30 PM ET`** to play that night."
                ),
            },
            {
                "title": "⚖️ 6-PLAYER MIN & THE 'ANY' RULE",
                "body": (
                    "• **6-Player Min:** Need at least **6 human players** to start.\n"
                    "• **ANY Rule:** Under 11 humans = one outfield player **MUST** play ANY. A GK **cannot** play ANY. No ANY = **automatic forfeit**.\n"
                    "• **GK (Season 12):** Human GK is optional (AI GK allowed)."
                ),
            },
            {
                "title": "🔌 LAG-OUTS & RESTARTS",
                "body": (
                    "• **10-Minute Rule:** Lag-out **before `10:00`** = stop playing right away and back out to restart. After `10:00`, keep playing.\n"
                    "• **Limit:** Max **2 restarts** per match. Goals scored before backing out still count."
                ),
            },
            {
                "title": "🎥 RECORDING, HOSTING & TIMING",
                "body": (
                    "• **Record Every Game:** Save at least 1 full match video (with halftime height check).\n"
                    "• **Host / Senders:** **Central & East Coast only** (no West Coast or Florida).\n"
                    "• **Kickoff Cutoff:** `+5m` update · `+10m` delay report · **`+15m` max start**. Submit scores within **60 mins**."
                ),
            },
        ],
        "matchday_checklist": {
            "builds": "CB max 6'2\" · Other outfield max 6'0\" · GK any height. Streamer MUST scroll all heights + show halftime score at HT (missing clip = forfeit).",
            "subs_exploits": "NO in-game subs (auto forfeit). No glitch chip shots/crosses (finish game & clip it if opponent does it).",
            "minimums": "6 human minimum · Under 11 humans MUST have an outfield ANY (GK can't play ANY). AI GK is allowed.",
            "kickoff": "+5m give update · +10m delay report · +15m latest start without PCA approval.",
            "lobby": "Central & East Coast senders ONLY (no West Coast/Florida). Lag-out restart before 10:00 only (max 2/game; earlier goals count).",
            "streaming": "1 full match recording/stream required (0:00 to full time + HT height check). New signings lock at 8:30 PM ET on UCA.GG.",
        },
        "detail_sections": [
            {
                "key": "height_ht",
                "label": "01 · Height Limits & Halftime Video",
                "description": "Max heights, how to record halftime & forfeit risk",
                "title": "Height Limits & Halftime Check",
                "content": (
                    "### Max Player Heights\n"
                    "• **CB:** `6'2\"` max\n"
                    "• **Every Other Outfield Position:** `6'0\"` max\n"
                    "• **GK:** No height limit\n\n"
                    "### Mandatory Halftime Video (Every Match)\n"
                    "• At halftime, our streamer/recorder opens **Team Management** and scrolls through **every player** so their height is clearly visible.\n"
                    "• **Look only — do NOT make any subs.**\n"
                    "• The same video must also show the **halftime score screen** (at the start or end) so admins know which game it's from.\n"
                    "• Save the full recording in case the other team asks for a check.\n\n"
                    "### Requesting a Check & Penalty\n"
                    "• **No video = automatic `1-0` forfeit** if an opponent requests a check.\n"
                    "• **Wait until all games for the night finish** before requesting a height check — never hold up the next match.\n"
                    "• Managers request checks in the PCA ticket channel (`1552226355373023282`) or by DMing the PCA Commissioner / admin (`173216789138898944`)."
                ),
            },
            {
                "key": "subs_chips",
                "label": "02 · Banned Subs & Chip Shot Rule",
                "description": "In-game sub forfeits & when chip shots are allowed",
                "title": "In-Game Subs & Chip Shots",
                "content": (
                    "### No In-Game Substitutions\n"
                    "• You **cannot** make substitutions during a match.\n"
                    "• Making a sub = **automatic forfeit** + PCA can take away standings points.\n"
                    "• Swapping players **between games** (or editing the lineup on the site before kickoff) is totally fine.\n\n"
                    "### Chip Shots & Chipped Crosses\n"
                    "• **Banned:** Spamming chip shots or chipped crosses to glitch the GK animation.\n"
                    "• **Allowed:** Normal football chips when the GK rushes out or is clearly out of position (e.g., outside the 6-yard box).\n"
                    "• **Outside the Box:** Chips from outside the penalty box are **banned** unless the GK is clearly out of position.\n"
                    "• **If It Happens Against Us:** Do **not** quit. Finish the match, clip the goal, and Managers will open a ticket. Proven glitch goals get removed from the final score."
                ),
            },
            {
                "key": "rosters_accounts",
                "label": "03 · Rosters, Accounts & 8:30 PM Cutoff",
                "description": "UCA.GG sign-ups, roster limits & account rules",
                "title": "Rosters, Accounts & Transfers",
                "content": (
                    "### Account Rules\n"
                    "• Play **only** on the exact EA account registered to our PCA roster.\n"
                    "• **No account sharing**, no hiding your identity, and no alt accounts without PCA approval beforehand.\n"
                    "• Suspended/banned players cannot play until their ban is over.\n"
                    "• Playing an unregistered or banned player = **automatic forfeit**.\n\n"
                    "### Roster Size & Signings\n"
                    "• Clubs need **6 to 22** registered players on **UCA.GG**.\n"
                    "• **Matchday Cutoff:** New players must be signed on UCA.GG by **`8:30 PM ET`** to play that night (later signings count for the next matchday).\n"
                    "• You can only be registered to **one PCA club** at a time.\n"
                    "• **No loans** and no release/re-sign tricks to dodge bans or roster locks."
                ),
            },
            {
                "key": "mins_any_gk",
                "label": "04 · 6-Player Min, ANY & GK Rules",
                "description": "Minimum players, mandatory ANY & Season 12 GK",
                "title": "Match Minimums, ANY & Goalkeeper",
                "content": (
                    "### Minimum Players\n"
                    "• We need at least **6 human players** to start an official match.\n"
                    "• Starting with fewer than 6 humans = **automatic forfeit**.\n\n"
                    "### The ANY Rule (Critical)\n"
                    "• Whenever we have **fewer than 11 human players**, one **outfield player MUST play ANY**.\n"
                    "• A **goalkeeper cannot play ANY**.\n"
                    "• Playing without an ANY when under 11 humans = **automatic forfeit**.\n\n"
                    "### Goalkeeper (Season 12)\n"
                    "• A human GK is **optional** — AI GK is allowed.\n"
                    "• If we use a human GK, they count toward the 6-player minimum and must be in the published lineup."
                ),
            },
            {
                "key": "timing_hosting",
                "label": "05 · Kickoff Times, Hosting & Reschedules",
                "description": "+5/+10/+15 min rules, allowed senders & reschedules",
                "title": "Kickoff Timing, Hosting & Reschedules",
                "content": (
                    "### Kickoff Deadlines *(Example: 9:00 PM ET)*\n"
                    "• **+5 mins (`9:05 PM`):** Unready team must message the opponent with an update.\n"
                    "• **+10 mins (`9:10 PM`):** Ready team can report the delay to PCA.\n"
                    "• **+15 mins (`9:15 PM`):** Hard cutoff — no game can start later without PCA approval (forfeit risk).\n\n"
                    "### Allowed Hosts / Senders\n"
                    "• **Central and East Coast senders ONLY.**\n"
                    "• **Do NOT use West Coast or Florida senders.**\n"
                    "• No lobby or connection tampering.\n\n"
                    "### Rescheduling\n"
                    "• Must ask **before** kickoff.\n"
                    "• Needs **both Managers + PCA approval** (if not agreed, original time stands).\n"
                    "• Approved reschedules must be played within the next **2 PCA matchdays**."
                ),
            },
            {
                "key": "restarts_dc",
                "label": "06 · Lag-Outs & Restarts (10-Min Rule)",
                "description": "When you can back out, 2-restart cap & kept goals",
                "title": "Disconnects & Restarts",
                "content": (
                    "### Before 10:00 In-Game Minutes\n"
                    "• If a player lags out **before `10:00`**, we can restart.\n"
                    "• Everyone must **stop playing right away** and exit cleanly.\n"
                    "• If we keep playing, we **lose** the right to restart for that DC.\n\n"
                    "### After 10:00 (`10:01+`)\n"
                    "• **No restarts** — play on (unless EA servers crash for both teams).\n\n"
                    "### Limits & Score\n"
                    "• Max **2 restarts** per team per match (EA server crashes don't count).\n"
                    "• **Goals scored before the backout still count** toward the final score.\n"
                    "• Play after players visibly stop and leave does not count.\n"
                    "• **No rage-quitting** to avoid a goal, red card, or loss."
                ),
            },
            {
                "key": "gameplay_recording",
                "label": "07 · Gameplay, Recording & Score Reporting",
                "description": "Free kicks, time wasting, video proof & 60-min reporting",
                "title": "Gameplay, Lineups & Recording",
                "content": (
                    "### Gameplay Rules\n"
                    "• **Free Kicks:** Outfield players **cannot stand on the goal line**.\n"
                    "• **GK Blocking:** Don't purposely body or block the keeper from moving or throwing.\n"
                    "• **Time Wasting:** Normal late-game ball control is fine; extreme, obvious time wasting is banned.\n"
                    "• **Glitches & Trolling:** Abusing bugs/exploits or trolling the match is banned (including mid-season emergency bans).\n\n"
                    "### Lineups, Video & Scores\n"
                    "• **Lineups:** Managers publish the lineup on the match page (can edit before each game to match who actually plays).\n"
                    "• **Full Recording:** Keep at least **1 full video** of every match (including halftime height check). Report recording issues fast and save clips.\n"
                    "• **Score Reporting:** Managers must submit the final score within **60 minutes** of full time. Faking stats or scores is a major offense."
                ),
            },
            {
                "key": "forfeits_disputes",
                "label": "08 · Forfeits, Tiebreakers, Disputes & Conduct",
                "description": "1-0 forfeits, standings order, 24h disputes & behavior",
                "title": "Forfeits, Standings, Disputes & Conduct",
                "content": (
                    "### Automatic Forfeits (`1-0` Loss)\n"
                    "• Under 6 humans · No ANY (under 11) · Ineligible player · Past `+15m` start · Refusing a replay · Missing halftime height video · Confirmed in-game sub.\n"
                    "• Recorded as **`1-0`** (or the real score if it was already worse). **2 no-shows** in a season puts a club under review.\n\n"
                    "### Points & Tiebreakers\n"
                    "• **Win:** 3 pts · **Draw:** 1 pt · **Loss:** 0 pts.\n"
                    "• **Tiebreaker Order:** 1) Points → 2) Goal Diff → 3) Goals Scored → 4) Head-to-Head → 5) Total Wins → 6) PCA playoff/draw.\n\n"
                    "### Disputes, Appeals & Conduct\n"
                    "• **24-Hour Window:** Managers must file disputes or appeals within **24 hours** with proof (clips/screenshots). No proof = no overturned result.\n"
                    "• **Valid Appeals:** Rule error, wrong player blamed, new evidence, or process mistake (not just disagreeing with the penalty).\n"
                    "• **Conduct:** Competitive banter is fine. Threats, slurs, harassment, doxxing, cheating, match fixing, and stat boosting can lead to a **permanent PCA ban**."
                ),
            },
        ],
    }


def load_league_rules_store() -> Dict[str, Any]:
    data: Dict[str, Any] = {"leagues": {}}
    if LEAGUE_RULES_FILE.exists():
        try:
            loaded = json.loads(LEAGUE_RULES_FILE.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except Exception:
            pass

    leagues = data.setdefault("leagues", {})
    existing_pca = leagues.get("PCA")
    if not existing_pca or existing_pca.get("content_version") != PCA_CONTENT_VERSION:
        fresh_pca = _default_pca_league()
        if isinstance(existing_pca, dict):
            if existing_pca.get("channels"):
                fresh_pca["channels"] = existing_pca["channels"]
            if existing_pca.get("posted_message"):
                fresh_pca["posted_message"] = existing_pca["posted_message"]
        leagues["PCA"] = fresh_pca
        LEAGUE_RULES_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


def save_league_rules_store(data: Dict[str, Any]) -> None:
    LEAGUE_RULES_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def get_league_profile(league_name: str) -> Optional[Dict[str, Any]]:
    """Helper for announcements.py to look up a league by code or name."""
    store = load_league_rules_store()
    target = (league_name or "").strip().lower()
    if not target:
        return None
    for code, lg in store.get("leagues", {}).items():
        if code.lower() == target or lg.get("name", "").lower() == target:
            return lg
    for code, lg in store.get("leagues", {}).items():
        if target in code.lower() or target in lg.get("name", "").lower():
            return lg
    return None


def build_quick_guide_embed(
    league: Dict[str, Any],
    guild: Optional[discord.Guild] = None,
    is_preview: bool = False,
) -> discord.Embed:
    code = league.get("code", "LEAGUE")
    name = league.get("name", code)
    season = league.get("season", "")
    header_tag = f"{code} RULEBOOK — PREVIEW" if is_preview else f"{code} OFFICIAL RULEBOOK"

    lines: List[str] = [
        f"# {name}",
        f"-# {season}",
        "",
    ]
    for sec in league.get("quick_sections", []):
        lines.append(f"### {sec['title']}")
        lines.append(sec["body"])
        lines.append("")

    lines.append("-# Tap the menu below to read any topic in full (private to you).")

    desc = "\n".join(lines).strip()
    if len(desc) > 4000:
        desc = desc[:3980].rstrip() + "\n…*(truncated)*"

    embed = discord.Embed(description=desc, color=ROYAL_GOLD)
    icon_url = guild.icon.url if (guild and guild.icon) else None
    embed.set_author(name=f"NEXUS ROYALS FC  —  {header_tag}", icon_url=icon_url)
    embed.set_footer(text=f"{code} Quick Guide  •  Use the dropdown below for more details", icon_url=icon_url)
    return embed


def build_detail_section_embed(
    league: Dict[str, Any],
    sec: Dict[str, Any],
    guild: Optional[discord.Guild] = None,
) -> discord.Embed:
    code = league.get("code", "LEAGUE")
    season = league.get("season", "")
    desc = f"# {sec['title']}\n-# {code} · {season}\n\n{sec['content']}"
    if len(desc) > 4000:
        desc = desc[:3980].rstrip() + "\n…*(truncated)*"

    embed = discord.Embed(description=desc, color=ROYAL_GOLD)
    icon_url = guild.icon.url if (guild and guild.icon) else None
    embed.set_author(name=f"NEXUS ROYALS FC  —  {code} RULEBOOK", icon_url=icon_url)
    embed.set_footer(text="Only visible to you  •  Pick another topic from the dropdown anytime", icon_url=icon_url)
    return embed


def build_checklist_embed(
    league: Dict[str, Any],
    guild: Optional[discord.Guild] = None,
) -> discord.Embed:
    code = league.get("code", "LEAGUE")
    chk = league.get("matchday_checklist", {})
    lines = [
        f"# {code} Pre-Kickoff Checklist",
        f"-# {league.get('season', '')}",
        "",
    ]
    labels = [
        ("builds", "📏 Heights & HT Video"),
        ("subs_exploits", "🚫 Subs & Chip Shots"),
        ("minimums", "⚖️ 6-Player Min & ANY"),
        ("kickoff", "⏳ Kickoff Times"),
        ("lobby", "🔌 Host & Lag-Outs"),
        ("streaming", "📹 Video & Cutoff"),
    ]
    for k, title in labels:
        if chk.get(k):
            lines.append(f"**{title}**\n{chk[k]}")
            lines.append("")

    embed = discord.Embed(description="\n".join(lines).strip()[:4000], color=ROYAL_GOLD)
    icon_url = guild.icon.url if (guild and guild.icon) else None
    embed.set_author(name=f"NEXUS ROYALS FC  —  {code} CHECKLIST", icon_url=icon_url)
    embed.set_footer(text="Only visible to you  •  Auto-synced to Matchday Announcements", icon_url=icon_url)
    return embed


class LeagueRulesView(discord.ui.View):
    def __init__(self, cog: "LeagueRulesCog", league_code: str):
        super().__init__(timeout=None)
        self.cog = cog
        self.league_code = league_code.upper()
        self._build_items()

    def _build_items(self) -> None:
        self.clear_items()
        league = self.cog.store.get("leagues", {}).get(self.league_code)
        if not league:
            return

        sections = league.get("detail_sections", [])
        if sections:
            options = [
                discord.SelectOption(
                    label=s["label"][:100],
                    value=s["key"],
                    description=(s.get("description") or "")[:100],
                )
                for s in sections[:25]
            ]
            sel = discord.ui.Select(
                placeholder=f"More details — pick a {self.league_code} topic…",
                min_values=1,
                max_values=1,
                options=options,
                custom_id=f"nrfc_lrules:{self.league_code}:select",
                row=0,
            )
            sel.callback = self._on_select_section
            self.add_item(sel)

        btn_chk = discord.ui.Button(
            label="Quick Matchday Checklist",
            style=discord.ButtonStyle.secondary,
            custom_id=f"nrfc_lrules:{self.league_code}:checklist",
            row=1,
        )
        btn_chk.callback = self._on_checklist
        self.add_item(btn_chk)

    async def _on_select_section(self, interaction: discord.Interaction):
        league = self.cog.store.get("leagues", {}).get(self.league_code)
        if not league:
            await interaction.response.send_message("Rulebook data not found.", ephemeral=True)
            return
        chosen_key = interaction.data["values"][0]
        sec = next((s for s in league.get("detail_sections", []) if s["key"] == chosen_key), None)
        if not sec:
            await interaction.response.send_message("Section not found.", ephemeral=True)
            return
        embed = build_detail_section_embed(league, sec, interaction.guild)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    async def _on_checklist(self, interaction: discord.Interaction):
        league = self.cog.store.get("leagues", {}).get(self.league_code)
        if not league:
            await interaction.response.send_message("Rulebook data not found.", ephemeral=True)
            return
        embed = build_checklist_embed(league, interaction.guild)
        await interaction.response.send_message(embed=embed, ephemeral=True)


class LeagueRulesCog(commands.Cog):
    lrules_group = app_commands.Group(
        name="leaguerules",
        description="View and manage official league rulebooks (PCA, etc.)",
    )

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.store: Dict[str, Any] = load_league_rules_store()

    async def cog_load(self) -> None:
        for code in list(self.store.get("leagues", {}).keys()):
            self.bot.add_view(LeagueRulesView(self, code))

    async def _league_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> List[app_commands.Choice[str]]:
        q = current.lower().strip()
        choices: List[app_commands.Choice[str]] = []
        for code, lg in sorted(self.store.get("leagues", {}).items()):
            label = f"{code} — {lg.get('name', code)}"
            if not q or q in label.lower():
                choices.append(app_commands.Choice(name=label[:100], value=code))
        return choices[:25]

    @lrules_group.command(name="view", description="Open a league's Quick Guide & full rulebook privately")
    @app_commands.describe(league="League code (e.g., PCA)")
    @app_commands.autocomplete(league=_league_autocomplete)
    async def lrules_view(self, interaction: discord.Interaction, league: str = "PCA"):
        code = league.strip().upper()
        lg = self.store.get("leagues", {}).get(code)
        if not lg:
            await interaction.response.send_message(f"No rulebook found for **{league}**.", ephemeral=True)
            return
        embed = build_quick_guide_embed(lg, interaction.guild, is_preview=False)
        view = LeagueRulesView(self, code)
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    @lrules_group.command(name="preview", description="Management preview of a league rulebook card before posting")
    @app_commands.describe(league="League code (e.g., PCA)")
    @app_commands.autocomplete(league=_league_autocomplete)
    async def lrules_preview(self, interaction: discord.Interaction, league: str = "PCA"):
        if not _is_admin(interaction.user):
            await interaction.response.send_message("Club Management only.", ephemeral=True)
            return
        code = league.strip().upper()
        lg = self.store.get("leagues", {}).get(code)
        if not lg:
            await interaction.response.send_message(f"No rulebook found for **{league}**.", ephemeral=True)
            return
        embed = build_quick_guide_embed(lg, interaction.guild, is_preview=True)
        view = LeagueRulesView(self, code)
        await interaction.response.send_message(
            content=f"**Private Preview** — Test the dropdown below, then run `/leaguerules post league:{code}` when ready:",
            embed=embed,
            view=view,
            ephemeral=True,
        )

    @lrules_group.command(name="post", description="Post the official league rulebook card + dropdown to a channel (no ping)")
    @app_commands.describe(
        league="League code (e.g., PCA)",
        channel="Target rules channel (defaults to current channel or saved league rules channel)",
    )
    @app_commands.autocomplete(league=_league_autocomplete)
    async def lrules_post(
        self,
        interaction: discord.Interaction,
        league: str = "PCA",
        channel: Optional[discord.TextChannel] = None,
    ):
        if not _is_admin(interaction.user):
            await interaction.response.send_message("Club Management only.", ephemeral=True)
            return
        code = league.strip().upper()
        lg = self.store.get("leagues", {}).get(code)
        if not lg:
            await interaction.response.send_message(f"No rulebook found for **{league}**.", ephemeral=True)
            return

        target = channel
        if target is None:
            saved_cid = (lg.get("channels") or {}).get("rules_channel_id")
            if saved_cid and interaction.guild:
                ch = interaction.guild.get_channel(int(saved_cid))
                if isinstance(ch, discord.TextChannel):
                    target = ch
        if target is None and isinstance(interaction.channel, discord.TextChannel):
            target = interaction.channel
        if not isinstance(target, discord.TextChannel):
            await interaction.response.send_message("Please pick a valid text channel.", ephemeral=True)
            return

        embed = build_quick_guide_embed(lg, interaction.guild, is_preview=False)
        view = LeagueRulesView(self, code)
        sent = await target.send(embed=embed, view=view, allowed_mentions=discord.AllowedMentions.none())
        self.bot.add_view(view)

        lg.setdefault("channels", {})["rules_channel_id"] = str(target.id)
        lg["posted_message"] = {"channel_id": str(target.id), "message_id": str(sent.id)}
        save_league_rules_store(self.store)

        await interaction.response.send_message(
            f"Posted **{code}** rulebook in {target.mention} (no ping, Message ID `{sent.id}`).\n"
            f"Use `/leaguerules update league:{code}` anytime to refresh it in-place.",
            ephemeral=True,
        )

    @lrules_group.command(name="update", description="Update the live posted league rulebook message in-place")
    @app_commands.describe(league="League code (e.g., PCA)")
    @app_commands.autocomplete(league=_league_autocomplete)
    async def lrules_update(self, interaction: discord.Interaction, league: str = "PCA"):
        if not _is_admin(interaction.user):
            await interaction.response.send_message("Club Management only.", ephemeral=True)
            return
        code = league.strip().upper()
        lg = self.store.get("leagues", {}).get(code)
        if not lg:
            await interaction.response.send_message(f"No rulebook found for **{league}**.", ephemeral=True)
            return

        pm = lg.get("posted_message") or {}
        cid, mid = pm.get("channel_id"), pm.get("message_id")
        if not cid or not mid or not interaction.guild:
            await interaction.response.send_message(
                f"No posted message saved for **{code}** yet. Run `/leaguerules post league:{code}` first.",
                ephemeral=True,
            )
            return

        ch = interaction.guild.get_channel(int(cid))
        if not isinstance(ch, discord.TextChannel):
            await interaction.response.send_message("Saved rules channel no longer exists.", ephemeral=True)
            return

        try:
            msg = await ch.fetch_message(int(mid))
            embed = build_quick_guide_embed(lg, interaction.guild, is_preview=False)
            view = LeagueRulesView(self, code)
            await msg.edit(embed=embed, view=view)
            self.bot.add_view(view)
            await interaction.response.send_message(f"Updated **{code}** rulebook in-place in {ch.mention}.", ephemeral=True)
        except Exception as exc:
            await interaction.response.send_message(f"Could not update message: `{exc}`", ephemeral=True)

    @lrules_group.command(name="channels", description="Link a league's Rules, Scoreboard, and Fixture channels for auto-announcements")
    @app_commands.describe(
        league="League code (e.g., PCA)",
        rules_channel="Channel where this league's rules live",
        scoreboard_channel="Channel for this league's lineup / scoreboard",
        fixture_channel="Channel for this league's fixtures",
    )
    @app_commands.autocomplete(league=_league_autocomplete)
    async def lrules_channels(
        self,
        interaction: discord.Interaction,
        league: str = "PCA",
        rules_channel: Optional[discord.TextChannel] = None,
        scoreboard_channel: Optional[discord.TextChannel] = None,
        fixture_channel: Optional[discord.TextChannel] = None,
    ):
        if not _is_admin(interaction.user):
            await interaction.response.send_message("Club Management only.", ephemeral=True)
            return
        code = league.strip().upper()
        lg = self.store.get("leagues", {}).get(code)
        if not lg:
            await interaction.response.send_message(f"No rulebook found for **{league}**.", ephemeral=True)
            return

        chs = lg.setdefault("channels", {})
        if rules_channel:
            chs["rules_channel_id"] = str(rules_channel.id)
        if scoreboard_channel:
            chs["scoreboard_channel_id"] = str(scoreboard_channel.id)
        if fixture_channel:
            chs["fixture_channel_id"] = str(fixture_channel.id)
        save_league_rules_store(self.store)

        r_txt = f"<#{chs['rules_channel_id']}>" if chs.get("rules_channel_id") else "*Not set*"
        s_txt = f"<#{chs['scoreboard_channel_id']}>" if chs.get("scoreboard_channel_id") else "*Not set*"
        f_txt = f"<#{chs['fixture_channel_id']}>" if chs.get("fixture_channel_id") else "*Not set*"
        await interaction.response.send_message(
            f"Saved **{code}** channels for Matchday Announcements:\n"
            f"• **Rules:** {r_txt}\n"
            f"• **Scoreboard / Lineup:** {s_txt}\n"
            f"• **Fixtures:** {f_txt}",
            ephemeral=True,
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(LeagueRulesCog(bot))
