import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import discord
from discord import app_commands
from discord.ext import commands

LEAGUE_RULES_FILE = Path("league_rules.json")
ROYAL_GOLD = 0xC9A227


def _is_admin(user: discord.abc.User) -> bool:
    if not isinstance(user, discord.Member):
        return False
    perms = user.guild_permissions
    return perms.administrator or perms.manage_guild


def _default_pca_league() -> Dict[str, Any]:
    return {
        "code": "PCA",
        "name": "Pro Clubs Association (PCA)",
        "season": "Version 1.0  •  Season 12",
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
                "title": "📏 HEIGHT LIMITS & HALFTIME CHECK (CRITICAL)",
                "body": (
                    "• **CB:** Max `6'2\"` · **All Other Outfield:** Max `6'0\"` · **GK:** No limit.\n"
                    "• **Mandatory Halftime Check:** Streamer/recorder MUST open Team Management at halftime and scroll through every player's height (view only — **no subs**), including the halftime score screen in the same video.\n"
                    "• **Missing Footage = Automatic Forfeit (`1-0`).** Request checks only after all night matches finish."
                ),
            },
            {
                "title": "🚫 NO IN-GAME SUBS & CHIP EXPLOITS",
                "body": (
                    "• **In-Game Substitutions Prohibited:** Confirmed sub = **automatic forfeit** + possible standings-point deduction.\n"
                    "• **Chip Shots / Chipped Crosses:** Exploiting bugged GK animations is banned. Outside-the-box chips are prohibited unless the GK is clearly out of position (e.g., outside the 6-yard box). Exploit goals are removed on video review — finish the match."
                ),
            },
            {
                "title": "👥 ROSTERS & ELIGIBILITY",
                "body": (
                    "• **Registered UCA.GG Accounts Only:** Play only on your exact registered EA account (min 6, max 22 players). No account sharing, unapproved alts, or suspended players (**automatic forfeit**).\n"
                    "• **Matchday Signing Deadline:** Must be registered on UCA.GG by **`8:30 PM ET`** for that night's games."
                ),
            },
            {
                "title": "⚖️ MATCH MINIMUMS & THE 'ANY' RULE (CRITICAL)",
                "body": (
                    "• **6-Player Minimum:** At least 6 human players required to start.\n"
                    "• **The ANY Rule:** Under 11 humans = one outfield player **MUST** play ANY. GK cannot play ANY. Missing ANY = **automatic forfeit**.\n"
                    "• **Goalkeeper (Season 12):** Human GK is optional (AI GK permitted)."
                ),
            },
            {
                "title": "🔌 DISCONNECTS & RESTARTS",
                "body": (
                    "• **10-Minute Window:** Ordinary disconnect before **`10:00`** in-game minutes allows a restart — stop play visibly and exit promptly. After `10:00`, play continues.\n"
                    "• **Limits & Score:** Max **2** ordinary restarts per match. Goals scored before backout begins still count."
                ),
            },
            {
                "title": "🎥 RECORDING, HOSTING & TIMING",
                "body": (
                    "• **Full Recording Required:** Preserve one complete video of every official match (with halftime height check).\n"
                    "• **Host / Senders:** **Central & East Coast senders only** — no West Coast or Florida senders.\n"
                    "• **Kickoff Timing:** `+5m` status update · `+10m` delay report · **`+15m` max start** without PCA approval. Report results within **`60 minutes`**."
                ),
            },
        ],
        "matchday_checklist": {
            "builds": "CB max 6'2\" · All other outfield max 6'0\" · GK unlimited. Mandatory halftime height check (scroll all heights + show halftime score screen; missing footage = forfeit).",
            "kickoff": "Status update at +5m, delay report at +10m, hard max start +15m after scheduled kickoff without PCA approval.",
            "subs_exploits": "NO in-game substitutions (automatic forfeit + possible point deduction). No chip shot / chipped cross GK exploits.",
            "minimums": "6 human minimum · Under 11 humans MUST use an outfield ANY (GK cannot play ANY). AI GK allowed in Season 12.",
            "lobby": "Central & East Coast senders ONLY (no West Coast or Florida). Disconnect restart allowed before 10:00 (max 2/match; goals prior stand).",
            "streaming": "At least one full match recording/stream is mandatory (0:00 to final whistle + halftime height check). Signings lock 8:30 PM ET on UCA.GG.",
        },
        "detail_sections": [
            {
                "key": "sec_1_3",
                "label": "01 · Intro, Admin & Club Eligibility",
                "description": "Sections 1–3 · Scope, authority, Manager duties & club approval",
                "title": "PCA Rulebook — Sections 1 to 3",
                "content": (
                    "### 1. Introduction\n"
                    "• **1.1 Purpose:** Protects fair play, competitive integrity, consistent administration, and organized competitions.\n"
                    "• **1.2 Scope:** Applies to all official PCA league, playoff, cup, preseason, and sanctioned matches unless a competition notice states otherwise.\n"
                    "• **1.3 Acceptance:** Participating clubs, Managers, and players agree to follow this Rulebook and published notices.\n"
                    "• **1.4 Administrative Authority:** PCA Administration interprets and enforces rules based on reliable evidence and proportionate remedies. Decisions are final following any Section 22 appeal.\n"
                    "• **1.5 Unlisted Situations:** Absence of a listed prohibition does not authorize circumventing rules or undermining integrity.\n\n"
                    "### 2. League Administration\n"
                    "• **2.1–2.2:** PCA approves clubs, Managers, and Co-Managers, maintains records, and resolves disputes.\n"
                    "• **2.3 Manager Duties:** Responsible for roster eligibility, Match Day communication, lineups, required match evidence, result/stat reporting, and keeping ineligible players out.\n"
                    "• **2.4 Response Times:** Urgent Match Day messages must be answered promptly; non-urgent PCA requests within **48 hours**.\n"
                    "• **2.5 Player Duties:** Players are responsible for knowing and following eligibility, identity, conduct, and match rules.\n\n"
                    "### 3. Club Eligibility\n"
                    "• **3.1–3.2:** Clubs must be PCA-approved and meet all roster, identity, conduct, and technical standards.\n"
                    "• **3.3 Identity Lock:** Club name, badge, and primary identity lock once the regular season starts unless PCA approves a change.\n"
                    "• **3.4:** Division placement, pro/rel, and qualification standards are published in the season notice."
                ),
            },
            {
                "key": "sec_4_5",
                "label": "02 · Player Eligibility & Rosters",
                "description": "Sections 4–5 · UCA.GG registration, account rules & 6–22 roster limits",
                "title": "PCA Rulebook — Sections 4 & 5",
                "content": (
                    "### 4. Player Eligibility\n"
                    "• **4.1:** Players may participate only when officially registered and eligible at kickoff.\n"
                    "• **4.2–4.3 Identity & Sharing:** Must compete on the exact account registered with PCA. Disguising identity and **account sharing are strictly prohibited**.\n"
                    "• **4.4 Alternate Accounts:** Legitimate alts require **prior PCA approval**.\n"
                    "• **4.5 Suspensions:** Suspended/banned players are ineligible until the sanction is fully served.\n"
                    "• **4.6 Penalty:** Using an unsigned, suspended, banned, or ineligible player results in a **match forfeit** (plus extra Manager/player discipline if knowing or concealed).\n\n"
                    "### 5. Rosters\n"
                    "• **5.1 Roster Size:** Minimum **6** registered players, maximum **22** players.\n"
                    "• **5.2 Official Registration:** Players must be signed and registered through **UCA.GG**. Verbal agreements or Discord announcements do not grant eligibility.\n"
                    "• **5.3 Free Agents:** May be signed while windows are open, subject to roster limits, Match Day deadlines (`8:30 PM ET`), and roster locks.\n"
                    "• **5.4 One Club Only:** Players may only be registered to one PCA club at a time.\n"
                    "• **5.5–5.7:** Transfer windows and locks are announced pre-season. **No Designated Player lock.** **Loans are not permitted** unless explicitly announced by PCA."
                ),
            },
            {
                "key": "sec_6_10",
                "label": "03 · Minimums, ANY & Goalkeeper Rule",
                "description": "Sections 6 & 10 · 6-player minimum, mandatory ANY & Season 12 GK",
                "title": "PCA Rulebook — Sections 6 & 10",
                "content": (
                    "### 6. Match Eligibility\n"
                    "• **6.1 Minimum Players:** Must begin and participate with at least **6 human-controlled players**.\n"
                    "• **6.2 Six-Player Setup:** One of the six must control **ANY** plus 5 additional human players. A human GK is optional and counts toward the six.\n"
                    "• **6.3–6.4 Mandatory ANY:** When playing with fewer than 11 human players, one participating **outfield player must control ANY**. A goalkeeper may **not** simultaneously serve as ANY. Failure to use ANY = **match forfeit**.\n"
                    "• **6.5 Lineup Match:** Every participating player must be registered, eligible, and listed in the published lineup.\n"
                    "• **6.6 Player Height Limits:** Centre-backs (**CB**): max **6 ft 2 in** · All other outfield positions: max **6 ft 0 in** · Goalkeepers (**GK**): **no height limit**.\n\n"
                    "### 10. Goalkeeper Rule\n"
                    "• **10.1 Season 12:** A human-controlled goalkeeper is **optional** — clubs may use the AI goalkeeper during normal match play.\n"
                    "• **10.2:** If using a human GK, that player must be registered, eligible, and in the published lineup.\n"
                    "• **10.3:** Human GK may only become mandatory in future competitions if announced beforehand."
                ),
            },
            {
                "key": "sec_height",
                "label": "04 · Height Limits & Halftime Checks",
                "description": "Sections 6.6 & 12.7–12.11 · Mandatory halftime video check & forfeits",
                "title": "PCA Rulebook — Height Limits & Halftime Checks",
                "content": (
                    "### Height Limits (Section 6.6)\n"
                    "• **Centre-Backs (CB):** Maximum **6'2\"**\n"
                    "• **All Other Outfield Positions:** Maximum **6'0\"**\n"
                    "• **Goalkeepers (GK):** No height limit\n\n"
                    "### Mandatory Halftime Checks (Sections 12.7–12.11)\n"
                    "• **12.7 Halftime Scroll:** Applies to **every official match**. At halftime, each club's streamer or recorder MUST open **Team Management** and scroll through **every player in the lineup**, clearly showing each player's displayed height. **View only — do not make substitutions.**\n"
                    "• **12.8 Score Screen Proof:** Preserve the complete match recording. The same height-check video MUST include the **halftime score screen** between both teams (at the beginning or end of the clip) to verify the exact match and prevent reused footage.\n"
                    "• **12.9 Review Timing:** Wait until **all matches for the night are completed** before requesting height checks or opening tickets. Never delay remaining matches.\n"
                    "• **12.10 Requesting a Check:** Open a ticket in the PCA support-ticket channel (`1552226355373023282`) or DM the PCA Commissioner / designated admin (`173216789138898944`), identifying the specific match.\n"
                    "• **12.11 Failure to Provide Evidence:** Failing to provide the required halftime clip showing all player heights + halftime score screen results in an **automatic match forfeit (`1-0`)**."
                ),
            },
            {
                "key": "sec_7_9",
                "label": "05 · Scheduling, Timing & Hosting",
                "description": "Sections 7 & 9 · +5/+10/+15 min kickoff rules, reschedules & senders",
                "title": "PCA Rulebook — Sections 7 & 9",
                "content": (
                    "### 7. Match Scheduling & Kickoff Deadlines\n"
                    "• **7.1–7.2:** Follow published Match Days and kickoff times; communicate promptly before kickoff.\n"
                    "• **7.3–7.4 Strict Kickoff Timeline** *(Example: 9:00 PM ET kickoff)*:\n"
                    "  ◦ **+5 min (`9:05 PM`):** Unready/unresponsive club must give the opponent a status update.\n"
                    "  ◦ **+10 min (`9:10 PM`):** Ready club may formally report the delay to PCA.\n"
                    "  ◦ **+15 min (`9:15 PM`):** Latest permitted start without PCA approval.\n"
                    "• **7.5–7.7 Reschedules:** Request before kickoff. Requires **both Managers' agreement + PCA approval** (otherwise original time stands). Approved reschedules must be played within the next **2 scheduled PCA Match Days**.\n\n"
                    "### 9. Match & Hosting Rules\n"
                    "• **9.1 Points:** Win = 3 pts · Draw = 1 pt · Loss = 0 pts.\n"
                    "• **9.2 Senders / Hosting:** **Only Central and East Coast senders are permitted** for official PCA matches. **Do NOT use West Coast or Florida senders.**\n"
                    "• **9.3–9.4:** No network/lobby/host manipulation. Knowingly starting below 6 humans or without ANY triggers the forfeit rule."
                ),
            },
            {
                "key": "sec_8",
                "label": "06 · Lineups & Recording Evidence",
                "description": "Section 8 · Website lineups, full match recordings & failures",
                "title": "PCA Rulebook — Section 8 (Lineups & Recording)",
                "content": (
                    "### 8. Lineups & Match Preparation\n"
                    "• **8.1–8.2 Published Lineups:** Every club must publish a lineup for each official match so it appears on the match page (no fixed lock time). Managers may edit lineups before each match as availability changes — keep it accurate for who actually plays.\n"
                    "• **8.3 Separate Matches vs. Subs:** Editing the website lineup or picking different players for a separate game is permitted; **in-game substitutions are strictly prohibited** (Section 12.6).\n"
                    "• **8.4 Full Match Recording:** Each club MUST preserve **one complete recording** of every official match, including the mandatory halftime height check. Live streams may also be required for designated broadcasts.\n"
                    "• **8.5 Technical Failure:** Report recording failures promptly and preserve any local clips or backup evidence.\n"
                    "• **8.6 Verification:** Verify minimum-player and ANY compliance before kickoff. Starting a match does not waive later disputes over hidden eligibility violations."
                ),
            },
            {
                "key": "sec_11",
                "label": "07 · Disconnects & Restarts",
                "description": "Section 11 · 10:00 restart window, 2-restart cap & kept goals",
                "title": "PCA Rulebook — Section 11 (Disconnects & Restarts)",
                "content": (
                    "### 11. Disconnects & Restarts\n"
                    "• **11.1 Ordinary Restart Window:** A disconnect occurring **before `10:00` in-game minutes** permits the affected club to initiate a restart.\n"
                    "• **11.2 Prompt Exit:** The affected team must make a prompt, visible effort to stop normal play and exit the match.\n"
                    "• **11.3 Restart Cap:** Max **2 ordinary disconnect restarts** per club per match (league-wide server outages do not count).\n"
                    "• **11.4–11.5 Score Handling:** **Goals scored before a valid backout is initiated count** toward the final score. Play after user-controlled players visibly stop and leave is disregarded.\n"
                    "• **11.6–11.7 Waivers & After 10:00:** Continuing to play waives the restart. Disconnects **after `10:00`** (`10:01+`) do **not** qualify for a restart — play continues.\n"
                    "• **11.8–11.9 Outages & Rage Quits:** Full EA/server outages or corrupted lobbies may be postponed or replayed by PCA. Intentionally quitting to avoid a goal, red card, or defeat is prohibited and not protected."
                ),
            },
            {
                "key": "sec_12",
                "label": "08 · Gameplay, Subs & Chip Exploits",
                "description": "Sections 12.1–12.6 & 12.12–12.16 · Free kicks, banned subs & chip shots",
                "title": "PCA Rulebook — Section 12 (Gameplay Rules)",
                "content": (
                    "### General Gameplay (Sections 12.1–12.5)\n"
                    "• **12.1 Free Kicks & GK Blocking:** Outfield players may **not stand on the goal line** during free kicks. Do not deliberately block or obstruct the goalkeeper outside normal football play.\n"
                    "• **12.2 Time Wasting:** Extreme, deliberate time wasting is prohibited. Normal late-game possession management is permitted.\n"
                    "• **12.3–12.5 Exploits & Trolling:** Intentionally abusing glitches, exploits, or broken animations is prohibited (including mid-season emergency bans). Match disruption/trolling is punishable regardless of score.\n\n"
                    "### In-Game Substitutions (Section 12.6)\n"
                    "• **Strictly Prohibited:** A confirmed in-game substitution results in an **automatic match forfeit** (forfeit win to opponent) plus possible **standings-point deduction**.\n\n"
                    "### Chip Shots & Chipped Crosses (Sections 12.12–12.16)\n"
                    "• **12.12 Prohibited Exploit:** Cannot intentionally use chip shots or chipped crosses to exploit bugged GK animations or prevent normal catches.\n"
                    "• **12.13 Permitted Use:** Allowed in normal football situations when the GK is charging or clearly out of position (e.g., outside the 6-yard box). Chips from **outside the penalty area** are prohibited unless the GK is clearly out of position.\n"
                    "• **12.14–12.16 Remedy:** Proven exploit goals are **removed from the final score** (not an automatic forfeit). **Finish the match** and file a post-match ticket with a video clip."
                ),
            },
            {
                "key": "sec_13_16",
                "label": "09 · Reporting, Forfeits & Standings",
                "description": "Sections 13–16 · 60-min reporting, 1-0 forfeits & tiebreakers",
                "title": "PCA Rulebook — Sections 13 to 16",
                "content": (
                    "### 13. Results & Match Reporting\n"
                    "• **13.1–13.2:** Manager/Co-Manager must submit the final score and required evidence within **60 minutes** of match completion.\n"
                    "• **13.3–13.5:** Submit stats accurately by deadline with video proof if requested. Falsifying results or stats is a serious integrity offense.\n\n"
                    "### 14. Forfeits\n"
                    "• **14.1 Triggers:** Below 6 humans · Missing ANY under 11 humans · Ineligible/unsigned/suspended player · Past `+15m` max start · Refusing approved replay/reschedule · Missing halftime height-check footage (`14.5`) · Confirmed in-game substitution (`14.6`).\n"
                    "• **14.2 Score:** Recorded as **`1-0`**, unless the actual completed score is already worse for the forfeiting club.\n"
                    "• **14.3–14.4:** Additional discipline applies if conduct warrants it; repeated no-shows trigger club-status review.\n\n"
                    "### 15–16. Standings, Tiebreakers & Playoffs\n"
                    "• **15.1–15.3 Tiebreaker Order:** 1) Points · 2) Goal Difference · 3) Goals Scored · 4) Head-to-Head · 5) Total Wins · 6) PCA playoff/draw. Disciplinary history is never a tiebreaker.\n"
                    "• **16.1–16.2:** Playoff formats, aggregate/ET/penalties, and pro/rel are published in competition notices."
                ),
            },
            {
                "key": "sec_17_19",
                "label": "10 · Transfers, Integrity & Conduct",
                "description": "Sections 17–19 · 8:30 PM ET signing cutoff, anti-cheating & conduct",
                "title": "PCA Rulebook — Sections 17 to 19",
                "content": (
                    "### 17. Transfers & Roster Movement\n"
                    "• **17.1–17.3:** One PCA club at a time. Transfers/releases must go through PCA's official process. Released players with 0 appearances remain free agents.\n"
                    "• **17.5 Matchday Cutoff:** Signings and registrations on **UCA.GG** must be completed by **`8:30 PM ET`** on Match Days to play that night (later signings take effect next Match Day).\n"
                    "• **17.6 Anti-Circumvention:** No release/re-sign loops, alts, or coordinated moves to bypass bans or locks.\n\n"
                    "### 18. Competitive Integrity\n"
                    "• **18.1–18.4:** Match fixing, intentional losing, collusion, and stat boosting are strictly prohibited.\n"
                    "• **18.5–18.7:** Cheating software, game-file/network manipulation, and deceptive account sharing can result in full PCA bans and cross-league reporting. Concealing violations is also punishable.\n\n"
                    "### 19. Player & Manager Conduct\n"
                    "• **19.1:** Competitive banter is allowed. Threats, targeted harassment, discrimination, doxxing, and sustained personal abuse are prohibited.\n"
                    "• **19.2–19.4:** Off-platform conduct linked to PCA can be disciplined; misleading investigators increases penalties."
                ),
            },
            {
                "key": "sec_20_22",
                "label": "11 · Disputes, Discipline & Appeals",
                "description": "Sections 20–22 · 24-hour filing window, penalties & appeal grounds",
                "title": "PCA Rulebook — Sections 20 to 22",
                "content": (
                    "### 20. Disputes\n"
                    "• **20.1–20.3:** Formal disputes must be filed by a Manager/Co-Manager within **24 hours** of match completion, naming the match, rule, time, remedy, and evidence. Raising club holds the initial burden of proof.\n"
                    "• **20.4–20.7:** PCA reviews video, streams, clips, screenshots, and logs. Unsupported accusations cannot overturn results. Height-check tickets must wait until all night matches finish.\n\n"
                    "### 21. Discipline & Penalties\n"
                    "• **21.2 Range:** Warning · Player/Manager suspension · Match forfeit · Stat removal · Point deduction · Management removal · Temporary or Permanent PCA ban.\n"
                    "• **21.3–21.7:** Penalties need not follow a fixed ladder; serious offenses can draw immediate bans. Confirmed in-game subs = automatic forfeit + possible point deduction.\n\n"
                    "### 22. Appeals\n"
                    "• **22.1–22.2:** Must be filed within **24 hours** of the ruling.\n"
                    "• **22.3 Valid Grounds:** (a) Rule-interpretation error · (b) Mistaken identity · (c) Material new evidence · (d) Procedural failure. Disagreeing with severity alone is not valid.\n"
                    "• **22.5–22.6:** Reviewed by a different admin when possible; decisions are final."
                ),
            },
            {
                "key": "sec_23_26",
                "label": "12 · Withdrawal, Amendments & Glossary",
                "description": "Sections 23–26 · No-shows, EA outages, rule updates & definitions",
                "title": "PCA Rulebook — Sections 23 to 26",
                "content": (
                    "### 23. Club Withdrawal / Folding\n"
                    "• **23.1–23.2:** Notify PCA immediately if withdrawing. **Two Match Day no-shows** in one season trigger an automatic club-status review.\n"
                    "• **23.3–23.6:** PCA determines fold/replacement/continuation. Abandoning Managers may be suspended; players from folded clubs are normally released.\n\n"
                    "### 24–25. Exceptional Circumstances & Amendments\n"
                    "• **24.1–24.3:** PCA may issue temporary rulings for EA outages, platform failures, or corrupted lobbies, preserving verified score/time when possible.\n"
                    "• **25.1–25.4:** Permanent changes are non-retroactive with an effective date; emergency exploit/update bans take immediate effect.\n\n"
                    "### 26. Key Glossary\n"
                    "• **Registered Player:** Active, complete PCA/UCA.GG registration for the club.\n"
                    "• **ANY:** Human outfield player controlling AI outfield teammates.\n"
                    "• **Restart:** New lobby/match start after a qualifying disconnect before `10:00`.\n"
                    "• **Forfeit:** Administrative loss (`1-0` or worse actual score) when a match cannot lawfully be played/completed.\n"
                    "• **Evidence:** Reliable video, stream, clip, screenshot, platform record, or corroborated logs."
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
    if "PCA" not in leagues:
        leagues["PCA"] = _default_pca_league()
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
        f"-# {season}  ·  Quick Matchday Guide",
        "",
    ]
    for sec in league.get("quick_sections", []):
        lines.append(f"### {sec['title']}")
        lines.append(sec["body"])
        lines.append("")

    lines.append("-# Use the dropdown menu below to read any detailed section of the full rulebook privately.")

    desc = "\n".join(lines).strip()
    if len(desc) > 4000:
        desc = desc[:3980].rstrip() + "\n…*(truncated)*"

    embed = discord.Embed(description=desc, color=ROYAL_GOLD)
    icon_url = guild.icon.url if (guild and guild.icon) else None
    embed.set_author(name=f"NEXUS ROYALS FC  —  {header_tag}", icon_url=icon_url)
    if icon_url:
        embed.set_thumbnail(url=icon_url)
    embed.set_footer(text=f"{code} Quick Matchday Guide  •  Select a section below for full rules", icon_url=icon_url)
    return embed


def build_detail_section_embed(
    league: Dict[str, Any],
    sec: Dict[str, Any],
    guild: Optional[discord.Guild] = None,
) -> discord.Embed:
    code = league.get("code", "LEAGUE")
    season = league.get("season", "")
    desc = f"# {sec['title']}\n-# {season}\n\n{sec['content']}"
    if len(desc) > 4000:
        desc = desc[:3980].rstrip() + "\n…*(truncated)*"

    embed = discord.Embed(description=desc, color=ROYAL_GOLD)
    icon_url = guild.icon.url if (guild and guild.icon) else None
    embed.set_author(name=f"NEXUS ROYALS FC  —  {code} FULL RULEBOOK", icon_url=icon_url)
    embed.set_footer(text="Visible only to you  •  Use the main card dropdown to view other sections", icon_url=icon_url)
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
        ("builds", "📏 Builds & Height Check"),
        ("subs_exploits", "🚫 Subs & Exploits"),
        ("minimums", "⚖️ Minimums & ANY"),
        ("kickoff", "⏳ Kickoff & Grace Period"),
        ("lobby", "🔌 Hosting & Restarts"),
        ("streaming", "📹 Recording & Deadlines"),
    ]
    for k, title in labels:
        if chk.get(k):
            lines.append(f"**{title}:** {chk[k]}")
            lines.append("")

    embed = discord.Embed(description="\n".join(lines).strip()[:4000], color=ROYAL_GOLD)
    icon_url = guild.icon.url if (guild and guild.icon) else None
    embed.set_author(name=f"NEXUS ROYALS FC  —  {code} MATCHDAY CHECKLIST", icon_url=icon_url)
    embed.set_footer(text="Visible only to you  •  Synced automatically to Matchday Announcements", icon_url=icon_url)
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
                placeholder=f"Read detailed {self.league_code} rulebook sections…",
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

    @lrules_group.command(name="view", description="Open a league's Quick Matchday Guide & full rulebook privately")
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
