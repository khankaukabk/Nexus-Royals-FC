import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import discord
from discord import app_commands
from discord.ext import commands

LEAGUE_RULES_FILE = Path("league_rules.json")
ROYAL_GOLD = 0xC9A227

PCA_CONTENT_VERSION = "s12_v5_clear"
NACL_CONTENT_VERSION = "pro_v3_clear"
NACL_CAS_CONTENT_VERSION = "cas_v2_clear"
NAPC_CONTENT_VERSION = "sun_v1_clear"
DPL_CONTENT_VERSION = "dpl_v1_clear"


def _is_admin(user: discord.abc.User) -> bool:
    if not isinstance(user, discord.Member):
        return False
    perms = user.guild_permissions
    return perms.administrator or perms.manage_guild


def _default_pca_league() -> Dict[str, Any]:
    return {
        "code": "PCA",
        "name": "Pro Clubs Association (PCA)",
        "aliases": ["pca", "pro clubs association"],
        "season": "Season 12  •  Official Matchday Guide",
        "official_url": "https://docs.google.com/document/d/1UpyxcWjGCfy2_qosv0UmP1VrB-VxYQDH_OivzTzGi94/view?pli=1&tab=t.0",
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
                "title": "⏳ KICKOFF, GRACE PERIOD & HOSTING",
                "body": (
                    "• **+5 Mins Late:** The unready team must message the opponent with a status update.\n"
                    "• **+10 Mins Late:** The ready team may formally report the delay to PCA Admins.\n"
                    "• **+15 Mins Hard Cutoff:** No match may start more than 15 minutes past kickoff without PCA approval (forfeit risk).\n"
                    "• **Allowed Hosts / Senders:** Only **Central and East Coast** senders may host — **no West Coast or Florida senders**."
                ),
            },
            {
                "title": "📏 HEIGHT LIMITS & HALFTIME VIDEO (CRITICAL)",
                "body": (
                    "• **Height Caps:** Centre-Backs (`CB`) max **`6'2\"`** · All other outfield positions max **`6'0\"`** · Goalkeepers (`GK`) have no height limit.\n"
                    "• **Mandatory Halftime Check:** Every match, our streamer/recorder must open **Team Management** at halftime and scroll through every player's height (**view only — do not make subs**), showing the **halftime score screen** in the same video.\n"
                    "• **Penalty:** Failing to provide this clip if an opponent requests a check = **automatic `1-0` forfeit**."
                ),
            },
            {
                "title": "⚖️ MINIMUM PLAYERS, 'ANY' & GOALKEEPER",
                "body": (
                    "• **6-Player Minimum:** We must start every official match with at least **6 human players** (fewer = automatic forfeit).\n"
                    "• **Mandatory ANY Rule:** Whenever we have fewer than 11 human players, one **outfield player MUST play ANY**. A goalkeeper cannot play ANY. Playing without an ANY = **automatic forfeit**.\n"
                    "• **Goalkeeper (Season 12):** A human GK is optional — using the AI goalkeeper is allowed."
                ),
            },
            {
                "title": "🚫 NO IN-GAME SUBS & CHIP SHOT EXPLOITS",
                "body": (
                    "• **In-Game Substitutions Banned:** Making a sub during a match = **automatic forfeit** + possible standings-point deduction. *(Changing players between separate matches is allowed.)*\n"
                    "• **Chip Shots & Crosses:** Do not abuse chip shots or chipped crosses to glitch the GK. Chips from outside the box are banned unless the GK is clearly out of position. If an opponent does it, **finish the match and clip it** so the goal can be removed."
                ),
            },
            {
                "title": "🔌 LAG-OUTS & RESTARTS (10-MINUTE RULE)",
                "body": (
                    "• **Before `10:00` In-Game:** If a player disconnects before 10:00, stop playing immediately and back out to restart (max **2 ordinary restarts** per match). Continuing to play waives the restart.\n"
                    "• **After `10:00` (`10:01+`):** No restarts — play on. Any goals scored before a valid backout begins still count."
                ),
            },
            {
                "title": "👥 ROSTERS, RECORDING & SCORE REPORTING",
                "body": (
                    "• **UCA.GG Registered Accounts Only:** Play only on your exact registered EA account (6–22 roster cap; no account sharing, loans, or unapproved alts = automatic forfeit). Matchday signing cutoff is **`8:30 PM ET`**.\n"
                    "• **Video & Reporting:** Keep at least **1 complete match recording** (including the halftime height check). Managers must report final scores within **60 minutes** of full time."
                ),
            },
        ],
        "matchday_checklist": {
            "kickoff": "Grace Period: +5m status update · +10m delay report · +15m hard max start without PCA approval.",
            "builds": "CB max 6'2\" · Other outfield max 6'0\" · GK unlimited. Streamer MUST scroll all heights + show HT score at halftime (missing video = 1-0 forfeit).",
            "minimums": "6 human minimum · Under 11 humans MUST have an outfield ANY (GK can't play ANY). AI GK allowed in Season 12.",
            "subs_exploits": "NO in-game subs (auto forfeit + possible point deduction). No chip-shot/cross GK glitches (finish game & clip it).",
            "lobby": "Central & East Coast senders ONLY (no West Coast/Florida). Lag-out restart before 10:00 only (max 2/game; prior goals count).",
            "streaming": "1 full match recording/stream required (0:00 to FT + HT height check). New signings lock 8:30 PM ET on UCA.GG.",
        },
        "detail_sections": [
            {
                "key": "timing_hosting",
                "label": "01 · Grace Period, Kickoff & Hosting",
                "description": "+5/+10/+15 min grace rules, allowed senders & reschedules",
                "title": "Grace Period, Kickoff & Hosting",
                "content": (
                    "### Grace Period & Kickoff Timeline *(Example: 9:00 PM ET)*\n"
                    "• **`+5 mins` (`9:05 PM`):** Unready team must message the opponent with a status update.\n"
                    "• **`+10 mins` (`9:10 PM`):** Ready team can formally report the delay to PCA.\n"
                    "• **`+15 mins` (`9:15 PM`):** Hard cutoff — no game may start later without PCA approval (**forfeit risk**).\n\n"
                    "### Allowed Hosts / Senders\n"
                    "• **Central and East Coast senders ONLY.**\n"
                    "• **Do NOT use West Coast or Florida senders.**\n"
                    "• No lobby or connection tampering.\n\n"
                    "### Rescheduling\n"
                    "• Must ask **before** kickoff.\n"
                    "• Requires **both Managers + PCA approval** (if not agreed, original time stands).\n"
                    "• Approved reschedules must be played within the next **2 PCA matchdays**."
                ),
            },
            {
                "key": "height_ht",
                "label": "02 · Height Limits & Halftime Video",
                "description": "Max heights, how to film halftime & forfeit rule",
                "title": "Height Limits & Halftime Check",
                "content": (
                    "### Max Player Heights\n"
                    "• **CB:** `6'2\"` max\n"
                    "• **Every Other Outfield Position:** `6'0\"` max\n"
                    "• **GK:** No height limit\n\n"
                    "### Mandatory Halftime Video (Every Match)\n"
                    "• At halftime, our streamer/recorder opens **Team Management** and scrolls through **every player** so their height is clearly visible.\n"
                    "• **Look only — do NOT make any subs.**\n"
                    "• The same video must show the **halftime score screen** (at the start or end) to prove which game it's from.\n\n"
                    "### Requesting a Check & Penalty\n"
                    "• **Missing video = automatic `1-0` forfeit** if an opponent requests a check.\n"
                    "• **Wait until all night games finish** before requesting a height check — never delay the next match.\n"
                    "• Managers request checks in PCA's ticket channel (`1552226355373023282`) or by DMing the PCA Commissioner / admin (`173216789138898944`)."
                ),
            },
            {
                "key": "mins_any_gk",
                "label": "03 · 6-Player Min, ANY & GK Rules",
                "description": "Minimum players, mandatory ANY & Season 12 GK",
                "title": "Match Minimums, ANY & Goalkeeper",
                "content": (
                    "### Minimum Players\n"
                    "• Need at least **6 human players** to start an official match.\n"
                    "• Starting below 6 humans = **automatic forfeit**.\n\n"
                    "### The ANY Rule (Critical)\n"
                    "• Under **11 human players** = one **outfield player MUST play ANY**.\n"
                    "• A **goalkeeper cannot play ANY**.\n"
                    "• Missing ANY under 11 humans = **automatic forfeit**.\n\n"
                    "### Goalkeeper (Season 12)\n"
                    "• Human GK is **optional** — AI GK is allowed.\n"
                    "• If we use a human GK, they count toward the 6-player minimum and must be in the published lineup."
                ),
            },
            {
                "key": "subs_chips",
                "label": "04 · Banned Subs & Chip Shot Rule",
                "description": "In-game sub forfeits & when chip shots are allowed",
                "title": "In-Game Subs & Chip Shots",
                "content": (
                    "### No In-Game Substitutions\n"
                    "• You **cannot** make subs during a match.\n"
                    "• Confirmed sub = **automatic forfeit** + PCA can deduct standings points.\n"
                    "• Changing players **between matches** (or editing the website lineup before kickoff) is fine.\n\n"
                    "### Chip Shots & Chipped Crosses\n"
                    "• **Banned:** Spamming chip shots or chipped crosses to glitch the GK animation.\n"
                    "• **Allowed:** Normal chips when the GK rushes out or is clearly out of position (outside the 6-yard box).\n"
                    "• **Outside the Box:** Chips from outside the penalty box are **banned** unless the GK is clearly out of position.\n"
                    "• **If It Happens Against Us:** **Finish the match**, clip the goal, and Managers will open a ticket. Proven glitch goals are removed from the final score."
                ),
            },
            {
                "key": "restarts_dc",
                "label": "05 · Lag-Outs & Restarts (10-Min Rule)",
                "description": "When to back out, 2-restart cap & kept goals",
                "title": "Disconnects & Restarts",
                "content": (
                    "### Before 10:00 In-Game Minutes\n"
                    "• If someone lags out **before `10:00`**, we can restart.\n"
                    "• Everyone must **stop playing right away** and exit cleanly.\n"
                    "• Continuing to play **waives** the restart for that disconnect.\n\n"
                    "### After 10:00 (`10:01+`)\n"
                    "• **No restarts** — keep playing (unless EA servers crash for both teams).\n\n"
                    "### Limits & Kept Goals\n"
                    "• Max **2 ordinary restarts** per team per match (EA outages don't count).\n"
                    "• **Goals scored before backing out still count.** Play after players visibly stop and leave is ignored.\n"
                    "• **No rage-quitting** to avoid a goal, red card, or loss."
                ),
            },
            {
                "key": "rosters_accounts",
                "label": "06 · Rosters, Accounts & 8:30 PM Cutoff",
                "description": "UCA.GG sign-ups, roster limits & account rules",
                "title": "Rosters, Accounts & Transfers",
                "content": (
                    "### Account Rules\n"
                    "• Play **only** on your exact **UCA.GG** registered EA account.\n"
                    "• **No account sharing**, no hiding identity, and no alt accounts without prior PCA approval.\n"
                    "• Playing an unregistered or banned player = **automatic forfeit**.\n\n"
                    "### Roster Size & Signings\n"
                    "• Clubs must have **6 to 22** registered players on **UCA.GG**.\n"
                    "• **Matchday Cutoff:** New signings must finish on UCA.GG by **`8:30 PM ET`** to play that night.\n"
                    "• One PCA club at a time · **No loans** · No release/re-sign tricks to dodge bans or locks."
                ),
            },
            {
                "key": "gameplay_recording",
                "label": "07 · Gameplay, Video & Score Reporting",
                "description": "Free kicks, time wasting, video proof & 60-min reporting",
                "title": "Gameplay, Lineups & Recording",
                "content": (
                    "### Gameplay Rules\n"
                    "• **Free Kicks:** Outfield players **cannot stand on the goal line**.\n"
                    "• **GK Blocking:** Don't purposely block or obstruct the keeper.\n"
                    "• **Time Wasting:** Normal late-game possession is fine; extreme, obvious time wasting is banned.\n"
                    "• **Glitches & Trolling:** Abusing exploits or trolling is banned (including mid-season emergency bans).\n\n"
                    "### Lineups, Video & Scores\n"
                    "• **Lineups:** Managers publish and update the lineup on the match page before each game.\n"
                    "• **Full Recording:** Preserve **1 full video** of every match (including halftime height check).\n"
                    "• **Score Reporting:** Managers submit final scores within **60 minutes** of full time."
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
                    "• Recorded as **`1-0`** (or worse actual score). **2 no-shows** in one season triggers a club review.\n\n"
                    "### Points & Tiebreakers\n"
                    "• **Win:** 3 pts · **Draw:** 1 pt · **Loss:** 0 pts.\n"
                    "• **Order:** 1) Points → 2) Goal Diff → 3) Goals Scored → 4) Head-to-Head → 5) Total Wins → 6) PCA playoff/draw.\n\n"
                    "### Disputes, Appeals & Conduct\n"
                    "• **24-Hour Window:** Managers file disputes or appeals within **24 hours** with video/screenshot proof.\n"
                    "• **Conduct:** Competitive banter is fine. Threats, slurs, harassment, doxxing, cheating, match fixing, or stat boosting = up to a **permanent PCA ban**."
                ),
            },
        ],
    }


def _default_nacl_league() -> Dict[str, Any]:
    return {
        "code": "NACL",
        "name": "NACL Pro League System",
        "aliases": ["nacl", "nacl pro", "nacl-pro", "pro league", "pro west", "pro open"],
        "season": "Pro League • Pro West • Pro Open  —  Official Matchday Guide",
        "official_url": "https://naclubsleagues.com/pages/1#rule-1-authority-scope-definitions",
        "content_version": NACL_CONTENT_VERSION,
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
                "title": "⏳ KICKOFF, GRACE PERIOD & PRE-MATCH CUTOFF",
                "body": (
                    "• **Matchdays:** Tue & Thu at **`8:30 PM` & `9:00 PM`** (`ET` Pro League · `PT` Pro West). Pro Open uses a flexible Mon–Fri window.\n"
                    "• **Grace Period:** **`5 minutes`** for Non-Premium teams · **`10 minutes`** for Team Premium. Missing grace = **`2-0` forfeit + 2-point deduction**. Game 2 must start within **`10 minutes`** of Game 1 ending.\n"
                    "• **Kickoff Cutoff:** You must call out missing ANY/GK, short players, or late grace **BEFORE kickoff** — once the game kicks off, those visible claims are permanently waived."
                ),
            },
            {
                "title": "📏 HEIGHTS, AERIAL+ & HALFTIME BUILD CHECK",
                "body": (
                    "• **Height Caps:** Up to 3 eligible defenders max **`6'2\"` (`188cm`)** · All other outfield players max **`6'0\"` (`182cm`)** · Pro League GK max **`6'4\"` (`193cm`)** *(unlimited in West/Open)*.\n"
                    "• **Aerial+ Positions:** Back 3 = all 3 CBs · Back 4 = 2 CBs + 1 FB · Back 5 = 3 CBs only (no wing-backs).\n"
                    "• **Halftime Check:** Stream or record every player's height & restricted PlayStyle+ at halftime. Illegal build or failing to provide footage = **`2-0` forfeit**."
                ),
            },
            {
                "title": "⚖️ MINIMUM PLAYERS, 'ANY', GK & SUBS",
                "body": (
                    "• **Full Team:** `11` eligible players (no ANY needed).\n"
                    "• **Short Team (ANY Mandatory):** Pro League **`8–10`** · Pro West **`7–10`** · Pro Open **`6–10`**.\n"
                    "• **Goalkeeper:** A human GK is **REQUIRED** in every Pro League game.\n"
                    "• **Substitutes:** Subs must be listed on the NACL lineup before kickoff and must enter **BEFORE halftime**. Entering after halftime = **automatic `2-0` forfeit**."
                ),
            },
            {
                "title": "🔌 BACKOUTS, 3-MIN RESTARTS & MASS DC",
                "body": (
                    "• **1 Ordinary Backout Per Game:** Allowed at or before **`10:00`** in-game (score kept when the 3rd teammate leaves). A 2nd backout or Quit = **`2-0` forfeit**.\n"
                    "• **3-Minute Restart Limit:** After any valid backout, the restart MUST begin within **`3 minutes`** of leaving (stalling past 3 mins = forfeit).\n"
                    "• **Disconnects:** 1–2 DCs = play on. **Mass DC (`3+` players in 5 in-game mins)** = exit fast, keep the score, and original players only replay the remaining time **+ 3 minutes**."
                ),
            },
            {
                "title": "🎥 MANDATORY STREAM & HOSTING",
                "body": (
                    "• **Full-Match Stream (`0:00` to FT):** At least 1 playing member MUST stream every game and keep the VOD up for **`14 days`**. **No stream from `0:00` = ZERO Ticket rights** (you cannot dispute anything from that game).\n"
                    "• **Host Location:** The host must be physically located in **USA, Canada, Mexico, or the Caribbean** (no VPN or spoofing)."
                ),
            },
            {
                "title": "🚫 GAMEPLAY, CLUB LINKING & DEADLINES",
                "body": (
                    "• **Gameplay (Play On & Ticket):** Chip glitches or blocking the GK on corners = **goal removed** · Free-kick wall encroachment = **`+1 goal`** · Deliberate time-wasting = **`2-0` forfeit**.\n"
                    "• **Rosters & Deadlines:** Exact registered EA ID only (**no loans**). Link your EA Club, submit scores, and fix any lineup errors by **`11:59 PM`** Matchday (`6:00 AM` if `11 PM+` start). Tickets due within **`24h`** (`48h` Team Premium)."
                ),
            },
        ],
        "matchday_checklist": {
            "kickoff": "Grace Period: 5 mins (Non-Premium) / 10 mins (Team Premium). Game 2 starts within 10 mins of Game 1. Call visible pre-match issues BEFORE kickoff (waived once match starts).",
            "builds": "Up to 3 Aerial+ defenders max 6'2\" (Back 3: 3 CBs · Back 4: 2 CBs+1 FB · Back 5: 3 CBs only) · Other outfield max 6'0\" · Pro League GK max 6'4\". Mandatory HT build check (missing/illegal = 2-0 forfeit).",
            "minimums": "11 humans (no ANY) OR Short with ANY: Pro League 8–10 (Human GK REQUIRED) · Pro West 7–10 · Pro Open 6–10. Subs must be on lineup & enter BEFORE halftime.",
            "subs_exploits": "Sub after halftime = auto forfeit. No chip-shot/cross glitches or corner GK blocking (goal removed). No FK wall encroachment (+1 goal). No time-wasting (forfeit).",
            "lobby": "Host must be in USA/Canada/Mexico/Caribbean (no VPN). 1 Ordinary Backout before 10:00 · 3-minute restart limit · Mass DC (3+ in 5m) replays remaining time + 3 mins.",
            "streaming": "Mandatory Full-Match Stream from 0:00 to FT (keep 14 days; no stream = zero Ticket rights). Submit scores, fix lineups & link EA Club by 11:59 PM Matchday.",
        },
        "detail_sections": [
            {
                "key": "nacl_kickoff_grace",
                "label": "01 · Grace Period, Kickoffs & Cutoff",
                "description": "5m/10m grace, Tue/Thu slots & why pre-match checks matter",
                "title": "Kickoff, Grace Period & Pre-Match Cutoff",
                "content": (
                    "### Official Matchdays (Rule 2)\n"
                    "• **Pro League (ET) & Pro West (PT):** Tuesday & Thursday at **`8:30 PM` & `9:00 PM`**.\n"
                    "• **Pro Open (ET):** Flexible Mon–Fri window (see Topic 07).\n"
                    "• You cannot move a kickoff on your own (even if both teams agree) without an official Rule 15 Reschedule.\n\n"
                    "### Grace Period (Rules 5B–5C)\n"
                    "• **Non-Premium Team:** **`5 minutes`** after scheduled kickoff.\n"
                    "• **Team Premium:** **`10 minutes`** after scheduled kickoff *(no Server Booster grace)*.\n"
                    "• Saying \"running late\" does **not** extend grace. Missing grace = **Non-Turnup (`2-0` Forfeit + 2-pt deduction)**.\n"
                    "• **Multi-Game / Playoffs:** Grace applies to Game 1 only. Game 2 (and same-night Game 3) must start within **`10 mins`** of the prior game ending.\n\n"
                    "### The Kickoff Cutoff (Rule 5F — Read Carefully)\n"
                    "• Check opponent's player count, ANY, GK, and host **BEFORE kickoff**.\n"
                    "• **Once the ball kicks off**, any unclaimed Grace Period, missing ANY, missing GK, or short-roster claim is **permanently waived** (even if there is a backout later).\n"
                    "• *Hidden issues* (unregistered players, alts, club linking, cheating) are **never** waived."
                ),
            },
            {
                "key": "nacl_heights_builds",
                "label": "02 · Heights, Aerial+ & Build Checks",
                "description": "Height caps, back-line Aerial+ & halftime build check rules",
                "title": "Player Heights, Aerial+ & Halftime Checks",
                "content": (
                    "### Height Limits (Rule 10B)\n"
                    "• **Up to 3 Outfield Players** *(in allowed Aerial+ positions)*: Max **`6'2\"` (`188 cm`)**.\n"
                    "• **All Other Outfield Players:** Max **`6'0\"` (`182 cm`)**.\n"
                    "• **Goalkeepers:** Pro League max **`6'4\"` (`193 cm`)** · Pro West & Pro Open: **No limit**.\n\n"
                    "### Aerial+ Limits (Rule 10C)\n"
                    "• **Back 3:** All 3 CBs.\n"
                    "• **Back 4:** 2 CBs + 1 Full-Back.\n"
                    "• **Back 5:** 3 CBs ONLY (no full-backs or wing-backs).\n"
                    "• Allowed Aerial+ players can move anywhere in open play.\n\n"
                    "### Halftime Build Checks (Rule 10D)\n"
                    "• Stream or record a **halftime build check every game** showing heights and restricted PlayStyle+.\n"
                    "• **Request Deadlines:** Non-Premium = `11:59 PM` Matchday (`6:00 AM` next day if game ended after `11 PM`) · Premium = `11:59 PM` next day.\n"
                    "• **Wrong Request Caps:** Standard = `4` Non-Premium / `10` Premium *(Season 3 temporary cap: `3` Non-Premium / `6` Premium)*.\n"
                    "• **Penalty:** Illegal build or failing to provide a requested build check = **`2-0` Forfeit**."
                ),
            },
            {
                "key": "nacl_mins_subs",
                "label": "03 · Minimum Players, ANY, GK & Subs",
                "description": "Player counts per league, NACL lineups & halftime sub cutoff",
                "title": "Minimum Players, Lineups & Substitutes",
                "content": (
                    "### Minimum Players & ANY (Rule 5A)\n"
                    "• **Full Team:** `11` Eligible Players — **no ANY required**.\n"
                    "• **Short Team (MUST include an ANY):**\n"
                    "  ◦ **Pro League:** `8–10` players + **Human GK REQUIRED every game**.\n"
                    "  ◦ **Pro West:** `7–10` players.\n"
                    "  ◦ **Pro Open:** `6–10` players.\n"
                    "• ANY is checked at kickoff. If you start with 11 and someone DCs later, you do not need an ANY.\n\n"
                    "### Lineups & Lineup Errors (Rules 5D & 5G)\n"
                    "• Submit starters AND any possible subs on the NACL lineup system before kickoff.\n"
                    "• **Lineup Error:** If the lineup doesn't match who played, fix it by **`11:59 PM` Matchday** with no penalty. Unfixed = **2-point Standings Deduction** (game score stands).\n\n"
                    "### Substitutes (Rule 5E)\n"
                    "• A sub must be on the lineup, eligible, on their registered EA ID, and **in the game BEFORE the halftime whistle**.\n"
                    "• Entering **after halftime** = **Illegal Substitution = `2-0` Forfeit** (no exceptions)."
                ),
            },
            {
                "key": "nacl_backouts_dc",
                "label": "04 · Backouts, 3-Min Restarts & Mass DC",
                "description": "10:00 backout rule, 3-min restart timer & Mass DC replay math",
                "title": "Backouts, Restarts, Disconnects & Quits",
                "content": (
                    "### Ordinary Backout (Rule 8B)\n"
                    "• **1 per team per game**, at or before **`10:00`** in-game.\n"
                    "• Score when the **3rd teammate leaves** (within 5 in-game mins) is kept; goals after that don't count. Restart from `0:00` with kept score.\n"
                    "• **2nd backout, unauthorized backout, or Quit = `2-0` Forfeit.**\n\n"
                    "### 3-Minute Restart Limit (Rule 8C)\n"
                    "• After any valid backout, the restart MUST begin within **`3 minutes`** of leaving.\n"
                    "• Host must open lobby & send invites; opponent must join ready. Whoever stalls past 3 mins **forfeits**.\n\n"
                    "### Disconnects & Mass DC (Rules 8E–8G)\n"
                    "• **1–2 Players DC:** Play on (can use your 1 Ordinary Backout if still before `10:00`).\n"
                    "• **Mass DC (`3+` players from 1 team within 5 in-game mins):** Exit fast — does NOT use your backout. Keep the score at the 3rd DC.\n"
                    "• **Mass DC Replay:** Restart from `0:00` within 3 mins. **Only original players may rejoin** (adding someone new = forfeit; minimum players doesn't apply). Both teams exit at **remaining time + 3 minutes**.\n"
                    "• **2nd Mass DC in same restart:** Keep score/time and contact Staff — don't restart on your own."
                ),
            },
            {
                "key": "nacl_streaming",
                "label": "05 · Mandatory Stream & Ticket Rights",
                "description": "Why 0:00 streaming is mandatory & 14-day retention",
                "title": "Streaming & Evidence (Rule 11)",
                "content": (
                    "### Mandatory Full-Match Stream (Rules 11A–11B)\n"
                    "• At least **1 playing member** from our team MUST stream every official game (including restarts) from **`0:00` to full time**.\n"
                    "• Must clearly show teams, score, clock, and gameplay. Opponent's stream does **not** count for us.\n"
                    "• Keep the VOD public or unlisted for **14 days** (or until any Ticket/Appeal closes).\n\n"
                    "### Losing Ticket Rights (Rule 11D)\n"
                    "• **No stream from `0:00` = ZERO Ticket rights** for anything in that game. You can't file a dispute or use opponent/spectator clips.\n"
                    "• If a live stream crashes by genuine tech error, restart it ASAP and save all footage — Staff decide if rights survive.\n"
                    "• **2 Exceptions (Always Reportable):** Identity/eligibility fraud (alts, unregistered players, ban evasion) and cheating/macros."
                ),
            },
            {
                "key": "nacl_gameplay",
                "label": "06 · Gameplay: Chips, Corners, FKs & Time-Wasting",
                "description": "In-game penalties without needing to back out",
                "title": "In-Game Gameplay Rules (Rule 10)",
                "content": (
                    "### Don't Back Out — Finish & Ticket (Rule 10A)\n"
                    "• Never back out for gameplay violations. **Keep playing**, clip it on your Full-Match Stream, and file a Ticket after.\n\n"
                    "### Specific Violations & Penalties\n"
                    "• **Chip Shots & Chip Crosses (10I):** Don't spam chips in the box or abuse GK chip glitches. Chips outside the box are banned unless GK is out of position. **Penalty:** Glitch goal removed (not a forfeit).\n"
                    "• **Blocking GK on Corners (10F):** Attackers cannot block, pin, or push a GK on/near the goal line *before* the corner is kicked. **Penalty:** Resulting goal removed.\n"
                    "• **Free-Kick Wall Encroachment (10E):** In the 10 secs before a FK: if the wall is closer than the pen spot, no defender behind the wall; if further, no defender closer than the pen spot. **Penalty:** **`+1 goal`** to kicking team.\n"
                    "• **Time-Wasting (10G):** Normal possession/protecting a lead is fine; blatantly running the clock in harmless areas with zero attempt to attack = **`2-0` Forfeit**."
                ),
            },
            {
                "key": "nacl_hosting_open",
                "label": "07 · Hosting, Lag Challenges & Pro Open",
                "description": "NA hosting zone, 10:00 lag backouts & Pro Open Mon–Fri rules",
                "title": "Hosting & Pro Open Scheduling (Rules 6–7)",
                "content": (
                    "### Who Hosts & Allowed Zone (Rules 7A–7D)\n"
                    "• **Host Location:** Must be physically in **USA, Canada, Mexico, or Caribbean** (no VPN/spoofing).\n"
                    "• **PL / PW:** Left team hosts · **Pro Open:** Left hosts G1, Right hosts G2 · **Play-Ins:** Higher seed · **Playoffs:** Lower seed hosts G1, Higher seed hosts G2 & G3.\n"
                    "• **Lag Challenge:** If severe lag appears during play, take an **Authorized Backout at/before `10:00`** (doesn't use your Ordinary Backout), state the issue, and show it on stream. After `10:00`, play on.\n"
                    "• **Out-of-Zone Teammates (7C):** Allowed, unless proven lag triggers a host swap (+2 mins to recreate lobby).\n\n"
                    "### Pro Open Scheduling (Rule 6 — ET)\n"
                    "• **Window:** Monday–Friday (`11:59 PM ET` Friday cutoff).\n"
                    "• **Tuesday `11:59 PM ET`:** Contact opponent in official channel & post **3 weekdays** of Availability (at least **60 consecutive mins** each with exact ET start/end times).\n"
                    "• **Wednesday `11:59 PM ET`:** Target to lock a kickoff. Weekend or next-week play requires Staff Extension approval."
                ),
            },
            {
                "key": "nacl_rosters_stats",
                "label": "08 · Rosters, Club Linking, Stats & Forfeits",
                "description": "No loans, roster windows, 11:59 PM deadlines & 2-0 forfeits",
                "title": "Rosters, Club Linking, Stats & Forfeits",
                "content": (
                    "### Accounts, Competitions & No Loans (Rules 3–4)\n"
                    "• **Allowed Combos:** Pro League + Pro West, OR Pro Open + Pro West. *(Cannot play Pro League + Pro Open.)*\n"
                    "• **No Loans:** Unregistered/ineligible player = **Forfeit of every game they played** + stats cleared.\n"
                    "• **Roster Caps:** Non-Premium `20` · Team Premium `30`.\n"
                    "• **Windows:** Week 1 (open to all) · Regular Season (Team Premium + Gold self-release only) · Mid-Season Window (open to all) · Final Week & Playoffs (**full Roster Lock**).\n\n"
                    "### Club Linking & Result Deadlines (Rules 3E & 12)\n"
                    "• **Club Linking:** Link your EA Club on NACL by **`11:59 PM` Matchday** (missing = **forfeit whole Matchup**; Week 1 grace applies).\n"
                    "• **Score Submission:** Due **`11:59 PM`** Matchday (`6:00 AM` next day if `11 PM+` kickoff). Missed = **1-pt deduction** each. Faking a score = **Forfeit + 2-pt deduction**.\n"
                    "• **Stats:** Auto-pulled via EA API; lock after **36 hours**. Mismatched EA gamertag = **1-pt deduction/game** (3 checks = barred for season).\n\n"
                    "### Forfeit Score (Rule 13)\n"
                    "• Recorded as **`2-0`** (or the real score if losing by 2+)."
                ),
            },
            {
                "key": "nacl_playoffs_tickets",
                "label": "09 · Playoffs, Reschedules, Tickets & Awards",
                "description": "Aggregate/G3 rules, Premium reschedules, Backup Games & POTS",
                "title": "Playoffs, Reschedules, Tickets & Awards",
                "content": (
                    "### Playoffs & Standings (Rule 9)\n"
                    "• **Qualification:** Top **60%** (rounded up; 1st–3rd skip Play-Ins). Tiebreakers: Pts → GD → GF → H2H → Admin draw.\n"
                    "• **2-Game Aggregate (No Away Goals):** If G1 is drawn & agg tied after G2 → **ET + Pens in G2** (no G3). If G1 had a winner & agg tied after G2 → **mandatory Game 3** (next Matchday unless agreed same-night *before* tie started).\n"
                    "• **Playoff Forfeits:** G1 forfeit = `2-0` agg (G2 still plays). **G2, G3, or Play-In forfeit = eliminated.**\n\n"
                    "### Reschedules & EA Postponements (Rule 15)\n"
                    "• **Premium Reschedules:** Team Premium gets **2/season** (+1 purchasable for `$5`). Must request in writing **before `12:00 PM` Matchday** + opponent must agree in writing.\n"
                    "• **EA Outage:** If EA blocks kickoff past **`+15 mins`**, game is postponed (notify Staff + save proof; doesn't use a Reschedule).\n\n"
                    "### Tickets, Backup Games & Awards (Rules 14, 16–17)\n"
                    "• **Tickets & Appeals:** **`24h`** (Non-Premium) / **`48h`** (Team Premium) from game end/ruling.\n"
                    "• **Backup Game (14J):** If Staff aren't live for a Forfeit dispute, open a Ticket and **play a Backup Game** (doesn't waive your claim).\n"
                    "• **Player of the Season:** Combined PL + PW award (`$50 USD` prize), voted by Playoff Managers (can't vote for own team)."
                ),
            },
        ],
    }


def _default_nacl_cas_league() -> Dict[str, Any]:
    return {
        "code": "NACL-CAS",
        "name": "NACL Casual League",
        "aliases": [
            "nacl-cas",
            "nacl cas",
            "nacl casual",
            "casual league",
            "league 1",
            "league 2",
            "entry league",
            "champions cup",
            "ggg cup",
            "super cup",
        ],
        "season": "L1 • L2 • Entry • Champions / GGG / Super Cup",
        "official_url": "https://naclubsleagues.com/competitions/1/seasons/141/rules",
        "content_version": NACL_CAS_CONTENT_VERSION,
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
                "title": "⏳ GRACE PERIOD & WEEKLY SCHEDULING (ET)",
                "body": (
                    "• **Game 1 Grace Period:** **`5 minutes`** for Non-Premium teams · **`10 minutes`** for Team Premium. Missing grace = **`2-0` forfeit**.\n"
                    "• **Between Games:** Game 2 & Game 3 must start within **`10 minutes`** of the previous game ending *(or **`5 mins`** after G1 grace if G1 was forfeited)*.\n"
                    "• **Weekly Deadlines:** Make contact by **Tue `11:59 PM ET`** and lock kickoff by **Wed `11:59 PM ET`**. Offer **3 of 4 days (Mon–Thu)** + **1 of Fri/Sat** (`60+ straight mins` between `6 PM–12:30 AM ET`).\n"
                    "• **No Skipping for Other Leagues:** Skipping a locked game for another league = **Forfeit + 2-point League deduction**."
                ),
            },
            {
                "title": "⚖️ MINIMUM PLAYERS, LINEUPS & SUBS",
                "body": (
                    "• **Minimum Players to Start:** **`6`** eligible players for League 1 & League 2 · **`5`** eligible players for Entry League, Champions Cup, GGG Cup & Super Cup.\n"
                    "• **Starting Lineups:** Submit every starter before kickoff (locks at kickoff). 1st mistake = warning; after that = **1-point deduction** per missed starter + lost stats.\n"
                    "• **Substitutes:** Subs must be eligible and join **BEFORE halftime**. Joining after halftime = **automatic `2-0` forfeit**."
                ),
            },
            {
                "title": "🎥 MANDATORY STREAM (7-DAY VOD)",
                "body": (
                    "• **Full-Match Stream (`0:00` to FT):** At least 1 playing member MUST stream every official game and keep the VOD up for **`7 days`**.\n"
                    "• **No Stream = No Ticket Rights:** Starting without a live stream forfeits all Ticket rights for that game (starting late does not fix it)."
                ),
            },
            {
                "title": "🔌 BACKOUTS, RESTARTS & MASS DC",
                "body": (
                    "• **1 Ordinary Backout Per Game:** Allowed at or before **`10:00`** in-game (full restart from `0:00`, valid prior goals count; begin restarting within **`90 seconds`**).\n"
                    "• **Restart Rules:** Must be ready within **`10 minutes`** with **original players only** (no new subs allowed).\n"
                    "• **Disconnects:** 1–2 DCs = play on. **Mass DC (`3+` players in 5 in-game mins)** = exit fast, keep score, replay remaining time **+ 3 minutes**."
                ),
            },
            {
                "title": "🚫 GAMEPLAY, AMPs & HOSTING",
                "body": (
                    "• **Builds:** **No height restrictions** in Casual · **AMPs are ALLOWED**.\n"
                    "• **Gameplay (Play On & Ticket):** Chip glitches or blocking the GK on corners for **`3+ seconds`** = **goal removed** · Free-kick wall encroachment = **`+1 goal`** · Deliberate time-wasting = **forfeit**.\n"
                    "• **Hosting:** Home hosts G1, Away hosts G2, Higher seed hosts G3. Host must be physically in **USA, Canada, Mexico, or the Caribbean** (no VPN)."
                ),
            },
            {
                "title": "📋 CLUB LINKING, SCORES & TICKETS",
                "body": (
                    "• **Same-Day Deadlines:** Link your EA Club and submit scores by **`11:59 PM ET`** the same day (`6:00 AM ET` if `11 PM+` start).\n"
                    "• **Pre-Match Issues & Tickets:** Raise pre-match issues before kickoff (wait up to **`10 mins`** for an Admin) or stop by **`10:00`**. Tickets & appeals due within **`24h`** (`48h` Team Premium)."
                ),
            },
        ],
        "matchday_checklist": {
            "kickoff": "Grace Period: 5 mins (Non-Premium) / 10 mins (Team Premium) for G1; 10 mins between games (5m after G1 forfeit). Skipping for another league = Forfeit + 2-pt League deduction.",
            "builds": "No height restrictions in NACL Casual. AMPs are ALLOWED.",
            "minimums": "League 1 & 2: 6 eligible players · Entry League & Cups (Champions/GGG/Super): 5 eligible players. Submit starting lineup before kickoff; subs MUST join BEFORE halftime (after HT = 2-0 forfeit).",
            "subs_exploits": "Play on & Ticket gameplay issues: Chip glitches or 3+ sec corner GK blocking (goal removed) · FK wall encroachment (+1 goal) · Time-wasting (forfeit).",
            "lobby": "Home hosts G1, Away hosts G2 (NA Hosting Zone: USA/CAN/MEX/Caribbean, no VPN). 1 Ordinary Backout before 10:00 (90s restart start / 10m ready cap; original players only). Mass DC (3+ in 5m) replays remaining time + 3 mins.",
            "streaming": "Mandatory Full-Match Stream from 0:00 to FT — keep VOD 7 days (no stream = zero Ticket rights). Link EA Club & submit scores by 11:59 PM ET (6 AM ET if 11 PM+ start).",
        },
        "detail_sections": [
            {
                "key": "cas_scheduling",
                "label": "01 · Scheduling, Availability & Extensions",
                "description": "Tue/Wed deadlines, 3+1 day rules & shortened round windows",
                "title": "Scheduling, Availability & Extensions (Rule 1)",
                "content": (
                    "### Standard Match Week (Sun 12 AM – Sat 11:59 PM ET)\n"
                    "• **Tuesday `11:59 PM ET`:** Make contact in the official NACL scheduling channel.\n"
                    "• **Wednesday `11:59 PM ET`:** Record an agreed Scheduled Kickoff.\n"
                    "• **Weekly Availability:** Must offer **3 of 4 days (Mon–Thu)** AND **1 of Fri/Sat** (Sunday is bonus). Each day needs **60+ straight mins** between `6:00 PM` and `12:30 AM ET` with exact start/end times.\n"
                    "• **12-Hour Pick Rule:** If the opponent picks a time inside your posted Availability with `12+ hours` notice, you must take it (unless another NACL Matchup is booked).\n\n"
                    "### Shortened Postseason Windows (3–4 Days)\n"
                    "• **Day 1 (`11:59 PM ET`):** Contact · **Day 2:** Lock kickoff · **Final Day:** Finish Matchup (give all genuine Availability).\n\n"
                    "### Changes & Extensions\n"
                    "• Moving a kickoff requires **both teams to agree** in the scheduling channel (never extends the window).\n"
                    "• **Extensions** require Staff approval before the window closes (never back-to-back windows except for EA outages)."
                ),
            },
            {
                "key": "cas_grace_mins",
                "label": "02 · Grace Period, Minimums & No-Shows",
                "description": "5m/10m grace, 6/5 player minimums & skipping for other leagues",
                "title": "Grace Period, Minimums & Non-Turnups (Rule 2)",
                "content": (
                    "### Minimum Players (To Start Only)\n"
                    "• **League 1 & League 2:** **`6`** eligible players.\n"
                    "• **Entry League, Champions Cup, GGG Cup & Super Cup:** **`5`** eligible players.\n"
                    "• Don't borrow bodies just to kick off and quit — that counts as a forfeit.\n\n"
                    "### Grace Period & Turnaround\n"
                    "• **Game 1 Grace:** **`5 mins`** (Non-Premium) · **`10 mins`** (Team Premium = 3+ rostered players with active Premium).\n"
                    "• **Claim It or Play It:** Once you kick off, any Non-Turnup claim is **gone forever**.\n"
                    "• **After G1 Forfeit:** Late team gets **`5 extra mins`** from when G1 grace expired to make Game 2.\n"
                    "• **Normal G2 / G3 Turnaround:** Must start within **`10 mins`** of the previous game ending.\n\n"
                    "### Skipping for Another League (Rule 2J)\n"
                    "• Skipping a locked NACL kickoff to play another league/tourney = **Forfeit + 2-point League deduction** (other leagues are never an excuse for scheduling/extensions)."
                ),
            },
            {
                "key": "cas_lineups_subs",
                "label": "03 · Lineups, Subs, Gamertags & Eligibility",
                "description": "Starting lineups, halftime sub cutoff & ineligible player bans",
                "title": "Eligibility, Lineups & Substitutions (Rule 3)",
                "content": (
                    "### Eligibility & Gamertags\n"
                    "• One Casual League team at a time across L1/L2/Entry; **cannot play for 2 teams in the same Match Week**.\n"
                    "• Gamertag must match your NACL Account (minor caps/spacing/up to 2 chars okay). Confirmed mismatch = **1-pt deduction** (League), **rest-of-season ban** (Cup/Playoff), or **rest of season + next season** (Super Cup/Final).\n\n"
                    "### Starting Lineups & Penalties\n"
                    "• Submit all starters before kickoff (locks at kickoff).\n"
                    "• **1st Error:** Official warning (only 1 per season) + missed starters lose stats.\n"
                    "• **2nd+ Error:** **1-pt deduction** per missed starter (League only) + lost stats. 3rd error = Manager review; 4th = Founder.\n\n"
                    "### Subs & Ineligible Players\n"
                    "• **Subs (3G):** Don't need to be on starting lineup, must be eligible, and **MUST join BEFORE halftime**. Joining after HT = **`2-0` Forfeit**.\n"
                    "• **Ineligible Player (3H):** Forfeit every game played. In Cups: forfeits **all Group Stage games** (if before knockouts) or **eliminates your team** (if in knockouts/Playoffs)."
                ),
            },
            {
                "key": "cas_streaming",
                "label": "04 · Mandatory Stream & 7-Day VOD Rule",
                "description": "Why 0:00 streaming is required & losing Ticket rights",
                "title": "Streaming & Evidence (Rule 4)",
                "content": (
                    "### Mandatory Full-Match Stream\n"
                    "• At least **1 playing member** from your team MUST stream every official game (and restarts) from **`0:00` to full time**.\n"
                    "• Must clearly show gameplay, teams, score, and clock. Opponent's stream never counts for you.\n"
                    "• **Keep VOD for `7 days`** (public or unlisted, or longer if a Ticket/Appeal is still open — download/highlight if your platform auto-deletes).\n\n"
                    "### Losing Ticket Rights\n"
                    "• **No stream from `0:00` = ZERO Ticket rights** for that game (starting late doesn't fix it).\n"
                    "• Genuine mid-game stream crash: restart ASAP and save before/after clips — Staff decide if rights survive.\n"
                    "• Losing Ticket rights still lets you defend against an opponent's Ticket, appeal, or submit a misconduct Report."
                ),
            },
            {
                "key": "cas_hosting_linking",
                "label": "05 · Hosting, Lag & Club Linking",
                "description": "G1/G2/G3 hosts, NA zone, 2-min swap & club link deadlines",
                "title": "Setup, Hosting & Club Linking (Rule 5)",
                "content": (
                    "### Who Hosts & Allowed Zone\n"
                    "• **Game 1:** Home Team · **Game 2:** Away Team · **Game 3:** Higher-ranked team from prior stage (Position → Pts → GD → GF → random Admin draw).\n"
                    "• **NA Hosting Zone:** Host must be physically in **USA, Canada, Mexico, or Caribbean** (no VPN).\n"
                    "• **Secondary Restriction (5E–5F):** If severe lag happens while hosting with an out-of-zone teammate, opponent can force a host swap (adds **`+2 mins`** once to rebuild lobby).\n\n"
                    "### EA FC Club Linking (Rule 5B)\n"
                    "• Link the EA Club you play with on NACL (brand-new teams get a Week 1 warning).\n"
                    "• From Week 2+, fix a wrong/missing link by **`11:59 PM ET`** same day (`6:00 AM ET` next day if `11 PM+` kickoff) or **forfeit each affected game + 1-pt League deduction**."
                ),
            },
            {
                "key": "cas_gameplay",
                "label": "06 · Gameplay: AMPs, FKs, Corners, Chips & Time-Wasting",
                "description": "No height caps, 3-sec corner GK rule & play-on penalties",
                "title": "Gameplay Rules (Rule 7)",
                "content": (
                    "### Allowed & Play-On Rule\n"
                    "• **AMPs are ALLOWED** · **No player height limits** in NACL Casual.\n"
                    "• **Never back out for gameplay violations** — keep playing and submit a Ticket with your Full-Match Stream + timestamps.\n\n"
                    "### Violations & Penalties\n"
                    "• **Free-Kick Wall Encroachment (7B):** In the 10 secs before a FK, no defender (except GK) between the goal and the closer of the wall or penalty spot = **`+1 goal`** to kicking team.\n"
                    "• **Corner GK Blocking (7C):** Attackers cannot deliberately block/pin the GK on or near the goal line for **more than `3 real-life seconds`** (shared across whole team) = **goal removed**.\n"
                    "• **Chip Shots & Crosses (7E):** No spamming chips in the box or exploiting GK chip glitches (outside-box chips banned unless GK is out of position) = **goal removed**.\n"
                    "• **Time-Wasting (7D):** Blatantly killing the clock with no attempt to attack (proven by Full-Match Stream) = **Forfeit** (whole tie in knockout G2/G3).\n"
                    "• **Cheating / Macros / Mods (7H):** Forfeit every game (whole tie in knockouts even in G1) + ban review."
                ),
            },
            {
                "key": "cas_backouts_dc",
                "label": "07 · Backouts, Restarts, Mass DC & Quits",
                "description": "10:00 backout, 90s/10m restart rules & Mass DC replay math",
                "title": "Backouts, Disconnects & Restarts (Rule 8)",
                "content": (
                    "### Ordinary Backout\n"
                    "• **1 per team per game**, at or before **`10:00`** in-game (tell the opponent clearly).\n"
                    "• Full restart from `0:00` — valid goals before backout still count. Start restarting within **`90 seconds`**.\n"
                    "• 2nd backout, unauthorized backout, or Quit = **Forfeit**.\n\n"
                    "### Restart Rules (All Restarts)\n"
                    "• Must be ready within **`10 minutes`** of leaving the original game (or it's a Quit).\n"
                    "• **Original players ONLY** — no new subs allowed (adding someone new = Illegal Sub forfeit; red-carded players stay out).\n\n"
                    "### Disconnects & Mass DC\n"
                    "• **1–2 Players DC:** Play on (can use your 1 Ordinary Backout if still `<= 10:00`).\n"
                    "• **Mass DC (`3+` players in 5 in-game mins):** Exit fast, prove on stream, keep score at 3rd DC, and replay **remaining regulation time + 3 mins** *(no +3 mins in Extra Time)*.\n"
                    "• **2nd Mass DC in restart:** Stop and contact Staff."
                ),
            },
            {
                "key": "cas_knockouts_tickets",
                "label": "08 · Knockouts, Scores, Objections & Tickets",
                "description": "Aggregate/G3 rules, 10-min Admin wait & 24h/48h deadlines",
                "title": "Formats, Scores & Tickets (Rules 6, 9–10)",
                "content": (
                    "### League vs. Knockout Formats (Rule 6)\n"
                    "• **League & Cup Groups:** 2 separate games (draws stay draws; no ET/Pens; forfeiting 1 doesn't forfeit the other).\n"
                    "• **Knockout Aggregate (No Away Goals):** If G1 is a draw & agg tied after G2 → **ET + Pens in G2** (no G3). If G1 had a winner & agg tied after G2 → **mandatory Game 3** (ET + Pens if still tied).\n"
                    "• **Knockout Forfeits:** G1 forfeit/Quit counts in aggregate (G2 still plays). **G2 or G3 Non-Turnup/Quit = eliminated.**\n\n"
                    "### Scores, Objections & Tickets (Rules 9–10)\n"
                    "• **Results Due:** **`11:59 PM ET`** same day (`6:00 AM ET` if `11 PM+` kickoff or past midnight). Missed in League = **1-pt deduction**.\n"
                    "• **Forfeit Score:** **`2-0`** (or real score if losing by 3+).\n"
                    "• **Pre-Match Objection (10A):** Tell opponent, file Ticket, ping Admin → wait up to **`10 mins`** (clocks pause once) → play under objection. Otherwise stop by **`10:00`** (Rule 10B).\n"
                    "• **Tickets & Appeals:** **`24h`** Non-Premium / **`48h`** Team Premium *(disciplinary appeals = `48h` for everyone)*."
                ),
            },
            {
                "key": "cas_rosters_pyramid",
                "label": "09 · Rosters, Club Hopping, Pro/Rel & Ballon d'Or",
                "description": "20/30 caps, Week 3/5 locks, promotion pyramid & awards",
                "title": "Rosters, Promotion Pyramid & Awards (Rules 11–18)",
                "content": (
                    "### Rosters & Club Hopping (Rule 11)\n"
                    "• **Caps:** `20` Non-Premium · `30` Team Premium. **Team Releases:** `5`/season Non-Premium · Unlimited Premium.\n"
                    "• **Self-Releases:** Anyone in Week 1; after that **Server Booster** (1 per 14 days) or **Gold Premium** (unlimited) while window is open.\n"
                    "• **Roster Locks (`11:59 PM ET`):** L1/L2 close end of **Week 3** (Non-Premium) / **Week 5** (Premium). Entry closes 2nd-last week before playoffs (Non-Premium) / last week (Premium).\n"
                    "• **No Club Hopping:** Leave Team A and join Team B = **cannot return to Team A that season**.\n\n"
                    "### Folding, Pyramid & Ballon d'Or (Rules 12–16)\n"
                    "• **Mid-Season Folding:** Indefinite **Manager Ban** (only NACL Founder can lift). Folding before **70%** of Regular Season without replacement can void all results.\n"
                    "• **Pyramid:** L1 bottom 2 per Conf relegate · L2 1st promotes, 2nd–3rd Promotion Playoffs, 6th Relegation Playoff, 7th–8th relegate · Entry 4 Semi-Finalists + QF Losers Playoff winner promote (merit promotion is mandatory).\n"
                    "• **Ballon d'Or:** 80% Board / 20% Community (L1, L2, Champions Cup & GGG Cup only; **no campaigning** or disqualified)."
                ),
            },
        ],
    }


def _default_napc_league() -> Dict[str, Any]:
    return {
        "code": "NAPC",
        "name": "NAPC Sunday Circuit",
        "aliases": ["napc", "napc sunday", "sunday circuit"],
        "season": "Sunday Circuit  •  Official Matchday Guide",
        "official_url": "",
        "content_version": NAPC_CONTENT_VERSION,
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
                "title": "⏳ MATCH TIMING & GRACE PERIOD (EST)",
                "body": (
                    "• **Game 1 Grace Period:** **`5 minutes`** (`8:00 – 8:05 PM EST`).\n"
                    "• **Games 2 & 3 Hard Start Times:** **`8:30 PM EST`** and **`9:00 PM EST`** — no grace period, be ready on time.\n"
                    "• **Home / Invites:** The **left-side team** is Home and sends the lobby invites. Intentional delays can bring admin action."
                ),
            },
            {
                "title": "⚖️ PLAYER MINIMUMS & 'ANY' RULE",
                "body": (
                    "• **6-Player Minimum:** You need at least **6 players** to start. Having fewer than 6 by kickoff may result in a **`3-0` forfeit**.\n"
                    "• **ANY Position:** **Optional** — ANY is not required or enforced in NAPC."
                ),
            },
            {
                "title": "🟥 RED CARDS & SUSPENSIONS",
                "body": (
                    "• **1-Game Suspension:** Any red card automatically suspends that player for their **next scheduled Circuit match**.\n"
                    "• **Zero Participation:** A suspended player cannot start, sub in, or play on loan. Fielding a suspended player = **`3-0` forfeit + point deduction**."
                ),
            },
            {
                "title": "🚫 GAMEPLAY CONDUCT & FREE KICKS",
                "body": (
                    "• **Free Kick Goal-Line Rule:** **No attacking players** may stand on the goalkeeper line during free kicks, and a **maximum of 1 defender** may stand on the goalkeeper line.\n"
                    "• **Time Wasting:** Intentional time-wasting or deliberate stalling is strictly prohibited."
                ),
            },
            {
                "title": "👥 ELIGIBILITY, FORFEITS & INTEGRITY",
                "body": (
                    "• **Server & Registration:** Every player must be properly registered, identifiable, and **in the NAPC Discord server**. Clear any questionable player through a ticket *before* kickoff.\n"
                    "• **Forfeits (`3-0`):** Forfeiting one match does NOT excuse skipping later games that night — you are still expected to play the rest of the schedule.\n"
                    "• **No Loopholes or Throwing:** No throwing, fake forfeits, or using loans, alt accounts, or release/re-sign loops to dodge bans or playoff locks."
                ),
            },
            {
                "title": "📋 DISPUTES & PENALTIES",
                "body": (
                    "• **Official Tickets Only:** All protests must go through the **NAPC ticket system** with screenshots, clips, bot records, or timestamps (public arguments never replace a ticket).\n"
                    "• **Penalties:** Warning · Player ineligibility · `3-0` forfeit · Suspension · Point deduction · Team removal."
                ),
            },
        ],
        "matchday_checklist": {
            "kickoff": "Game 1: 5-min grace (8:00–8:05 PM EST) · Games 2 & 3: HARD start times (8:30 PM & 9:00 PM EST). Left-side team = Home = sends.",
            "builds": "No height limits listed. Play only registered, identifiable players who are inside the NAPC Discord server.",
            "minimums": "Minimum 6 players to start (under 6 = 3-0 FF). ANY is optional and not enforced. Red card = 1-game suspension next Circuit match (fielding suspended player = 3-0 FF + point deduction).",
            "subs_exploits": "No intentional time-wasting/stalling. Free kicks: 0 attackers on GK line, max 1 defender on GK line.",
            "lobby": "Left-side team sends invites. Forfeiting one match does NOT excuse missing later games that night (standard FF = 3-0).",
            "streaming": "Save clips/screenshots for proof — all protests must go through the NAPC ticket system (public arguments do not count).",
        },
        "detail_sections": [
            {
                "key": "napc_matchday_red",
                "label": "01 · Timing, Minimums, Gameplay & Red Cards",
                "description": "8:00/8:30/9:00 EST starts, 6-player min, FK line & suspensions",
                "title": "Matchday Conduct & Red Cards (Section 1)",
                "content": (
                    "### Match Timing (EST)\n"
                    "• **Game 1:** **`5-minute grace period`** (`8:00 – 8:05 PM EST`).\n"
                    "• **Games 2 & 3:** **Hard start times** at **`8:30 PM EST`** and **`9:00 PM EST`**.\n"
                    "• **Left-side team = Home team = Sends invites.** Intentional delays may result in admin action.\n\n"
                    "### Player Requirements & Gameplay\n"
                    "• **Minimum 6 players** to start (fewer than 6 by kickoff = **`3-0` forfeit**).\n"
                    "• **ANY is optional** and not enforced.\n"
                    "• **Time Wasting:** Intentional time-wasting or deliberate stalling is prohibited.\n"
                    "• **Free Kicks:** **No attacking players** on the GK line · **Maximum 1 defender** on the GK line.\n\n"
                    "### Red Cards\n"
                    "• Every red card = **1-game suspension** on the player's next scheduled Circuit match.\n"
                    "• A suspended player **cannot start, substitute, or appear on loan**.\n"
                    "• Fielding a suspended player = **`3-0` forfeit + point deduction**."
                ),
            },
            {
                "key": "napc_eligibility_playoffs",
                "label": "02 · Eligibility, Playoffs & Circumvention",
                "description": "Server membership, playoff roster locks & no loopholes",
                "title": "Eligibility, Circumvention & Playoffs (Sections 2, 5–6)",
                "content": (
                    "### Player Eligibility\n"
                    "• All players must be **properly registered, identifiable, and in the NAPC Discord server**.\n"
                    "• Managers are responsible for every player they field. Clear any questionable player via the **ticket system before use**.\n"
                    "• Ineligible players can bring forfeits, point deductions, or suspensions.\n\n"
                    "### Rule Circumvention\n"
                    "• No using **loans, releases, re-signings, alt accounts, or loopholes** to bypass roster limits, probation, suspensions, or eligibility rules.\n"
                    "• Admins can punish conduct that clearly violates the spirit of the rules even if the exact method isn't listed.\n\n"
                    "### Playoffs\n"
                    "• Playoff roster locks and loan restrictions apply as posted in the NAPC roster/loan channels.\n"
                    "• Late roster stacking or unauthorized manipulation can result in player ineligibility or forfeiture."
                ),
            },
            {
                "key": "napc_forfeits_integrity",
                "label": "03 · Forfeits, No-Shows & Competitive Integrity",
                "description": "3-0 forfeits, staying for later games & anti-throwing",
                "title": "Forfeits & Competitive Integrity (Sections 3–4)",
                "content": (
                    "### Forfeits & No-Shows\n"
                    "• **Standard Forfeit Score:** **`3-0`**.\n"
                    "• Repeated forfeits or no-shows can result in **point deductions**.\n"
                    "• **Finish the Night:** Forfeiting one match does **not** excuse skipping later games — you are still expected to appear for your remaining matches.\n"
                    "• Full-night no-shows can result in additional discipline.\n\n"
                    "### Competitive Integrity\n"
                    "• No intentional throwing, standings manipulation, fake forfeits, or deliberate attempts to affect playoff qualification or seeding.\n"
                    "• Proven violations can result in forfeits, point deductions, suspensions, or team removal."
                ),
            },
            {
                "key": "napc_disputes_penalties",
                "label": "04 · Disputes, Evidence & Admin Penalties",
                "description": "How to protest via tickets & full penalty ladder",
                "title": "Disputes & Admin Authority (Sections 7–8)",
                "content": (
                    "### Disputes & Evidence\n"
                    "• All official disputes must be submitted through the **NAPC ticket system**.\n"
                    "• Admins review screenshots, clips, bot records, timestamps, and manager confirmations.\n"
                    "• **Public arguments never replace an official protest.**\n\n"
                    "### Admin Penalties\n"
                    "Depending on severity, NAPC Admins may issue:\n"
                    "• Warning\n"
                    "• Player ineligibility\n"
                    "• **`3-0` Forfeit**\n"
                    "• Suspension\n"
                    "• Point deduction\n"
                    "• Team removal\n\n"
                    "Managers are responsible for knowing the rules and managing their roster."
                ),
            },
        ],
    }


def _default_dpl_league() -> Dict[str, Any]:
    return {
        "code": "DPL",
        "name": "DPL League (Elite & Challenger)",
        "aliases": ["dpl", "dpl league", "dpl elite", "dpl challenger"],
        "season": "Elite & Challenger  •  Official Matchday Guide",
        "official_url": "https://discord.com/channels/1490551407516975126/1490551409676914809",
        "content_version": DPL_CONTENT_VERSION,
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
                "title": "⏳ LATENESS & GRACE PERIOD",
                "body": (
                    "• **Grace Period:** Up to **`10 minutes`** late is allowed.\n"
                    "• **15+ Minutes Late:** **`-1 Goal`** penalty against the late team."
                ),
            },
            {
                "title": "⚖️ MINIMUM PLAYERS, NO ANY & NO SUBS (CRITICAL)",
                "body": (
                    "• **Minimum Players:** **DPL Elite** = minimum **`7` players** · **DPL Challenger** = minimum **`6` players** (fewer = **Match Forfeit**).\n"
                    "• **No ANY Position:** Using ANY is strictly prohibited = **Match Forfeit**.\n"
                    "• **No Substitutions:** Making any substitution during a match = **Match Forfeit**."
                ),
            },
            {
                "title": "📋 TEAM SHEETS, SIGNINGS & POST-MATCH STATS",
                "body": (
                    "• **Team Sheet Required:** Must submit your team sheet before kickoff (missing = **`-1 Goal`**).\n"
                    "• **Signed Players Only:** Fielding an unsigned player = **`-1 Goal` per unsigned player**.\n"
                    "• **Stats & Extra Time:** Submit post-match stats & result after the game (missed = **Warning → `-1 Goal`**). **Extra time does NOT count** toward the final DPL score."
                ),
            },
            {
                "title": "🚫 GAMEPLAY, FREE KICKS & HARAMBALL",
                "body": (
                    "• **Free Kicks & Time Wasting:** Standing on the goal line during free kicks = **`-1 Goal`** · Intentional time-wasting = **`-1 Goal`**.\n"
                    "• **Haramball:** Staying on the goal line during active play or intentionally abusing this tactic = **Rematch**.\n"
                    "• **Instant Forfeits:** Using **glitches/exploits**, **rage quitting** before full time, or **score manipulation** = **Match Forfeit**."
                ),
            },
            {
                "title": "🤝 RESPECT, EVIDENCE & MANAGER DUTY",
                "body": (
                    "• **Respect Opponents:** Arguing, insulting, or disrespecting opponents = **1 Hour Timeout**.\n"
                    "• **False Evidence:** Submitting fake, edited, or misleading evidence = **1 Hour Timeout → Match Penalty**.\n"
                    "• **Manager Responsibility:** Managers are responsible for their club's behavior in matches and in the server (**Manager Warning → Manager Suspension**)."
                ),
            },
        ],
        "matchday_checklist": {
            "kickoff": "Up to 10 mins late allowed · 15+ mins late = -1 Goal penalty.",
            "builds": "All players MUST be signed (-1 Goal per unsigned player). Submit Team Sheet before kickoff (-1 Goal if missing).",
            "minimums": "DPL Elite: 7-player minimum · DPL Challenger: 6-player minimum. NO ANY allowed (Match Forfeit). NO substitutions allowed (Match Forfeit).",
            "subs_exploits": "No players on goal line on free kicks (-1 Goal) · No time-wasting (-1 Goal) · Haramball (staying on goal line in active play) = Rematch · Glitches, rage quit, or score manipulation = Match Forfeit.",
            "lobby": "Extra time does NOT count toward the final DPL result. Respect opponents (1 Hour Timeout for arguing/insults).",
            "streaming": "Submit post-match stats & results after every game (Warning -> -1 Goal). Never submit fake/edited evidence (1 Hour Timeout -> Match Penalty).",
        },
        "detail_sections": [
            {
                "key": "dpl_mins_any_subs",
                "label": "01 · Minimum Players, No ANY & No Subs",
                "description": "Elite 7-min, Challenger 6-min & automatic forfeit rules",
                "title": "Minimum Players, ANY & Substitutions",
                "content": (
                    "### Automatic Forfeit Rules\n"
                    "• **DPL Elite Minimum:** Less than **`7` players** = **Match Forfeit**.\n"
                    "• **DPL Challenger Minimum:** Less than **`6` players** = **Match Forfeit**.\n"
                    "• **No ANY Position:** Playing with an ANY is not allowed = **Match Forfeit**.\n"
                    "• **No Substitutions:** Making a substitution is not allowed = **Match Forfeit**."
                ),
            },
            {
                "key": "dpl_timing_admin",
                "label": "02 · Lateness, Team Sheets, Signings & Stats",
                "description": "10m/15m lateness, -1 Goal penalties & Extra Time rule",
                "title": "Lateness, Team Sheets, Signings & Stats",
                "content": (
                    "### Timing & Pre-Match\n"
                    "• **Lateness:** Up to **`10 minutes`** late is allowed · **`15+ minutes`** late = **`-1 Goal`**.\n"
                    "• **Team Sheet:** Must be submitted before kickoff — missing team sheet = **`-1 Goal`**.\n"
                    "• **Signed Players:** Every player must be signed — using an unsigned player = **`-1 Goal` per player**.\n\n"
                    "### Post-Match & Extra Time\n"
                    "• **Post-Match Stats & Result:** Must be submitted after the game — missed = **Warning → `-1 Goal`**.\n"
                    "• **Extra Time:** Extra time does **NOT** count toward the final DPL result."
                ),
            },
            {
                "key": "dpl_gameplay",
                "label": "03 · Gameplay, Free Kicks, Haramball & Exploits",
                "description": "Goal-line rules, time-wasting, rematches & forfeits",
                "title": "In-Game Conduct, Haramball & Exploits",
                "content": (
                    "### `-1 Goal` & Rematch Offenses\n"
                    "• **Free Kicks:** No players standing on the goal line during free kicks = **`-1 Goal`**.\n"
                    "• **Time Wasting:** Intentionally wasting time = **`-1 Goal`**.\n"
                    "• **Haramball:** Staying on the goal line during active play or intentionally abusing this tactic = **Rematch**.\n\n"
                    "### Match Forfeit Offenses\n"
                    "• **Glitches / Exploits:** Using glitches or exploits = **Match Forfeit**.\n"
                    "• **Rage Quitting:** Intentionally leaving before the match finishes = **Match Forfeit**.\n"
                    "• **Score Manipulation:** Intentionally manipulating the score or allowing goals for an advantage = **Match Forfeit**."
                ),
            },
            {
                "key": "dpl_penalties_conduct",
                "label": "04 · Conduct, False Evidence & Full Penalty Ladder",
                "description": "Timeouts, Manager responsibility & all DPL penalties",
                "title": "Conduct, Evidence & Full Penalty List",
                "content": (
                    "### Behavior & Evidence\n"
                    "• **Respect Opponents:** Arguing, insulting, or disrespecting opponents = **1 Hour Timeout**.\n"
                    "• **False Evidence:** Submitting fake, edited, or misleading evidence = **1 Hour Timeout → Match Penalty**.\n"
                    "• **Manager Responsibility:** Managers are responsible for their club's behavior in matches and in the server (**Manager Warning → Manager Suspension**).\n\n"
                    "### DPL Penalties\n"
                    "• 🟨 **Warning**\n"
                    "• 🟥 **`-1 Goal`**\n"
                    "• ⛔ **Match Forfeit**\n"
                    "• 🔴 **1 Hour Timeout**\n"
                    "• 🔄 **Rematch**\n"
                    "• 🚫 **Player Suspension**\n"
                    "• 👑 **Manager Ban**\n"
                    "• 💰 **Money / Transfer Penalty**"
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
    changed = False

    defaults = [
        ("PCA", PCA_CONTENT_VERSION, _default_pca_league),
        ("NACL", NACL_CONTENT_VERSION, _default_nacl_league),
        ("NACL-CAS", NACL_CAS_CONTENT_VERSION, _default_nacl_cas_league),
        ("NAPC", NAPC_CONTENT_VERSION, _default_napc_league),
        ("DPL", DPL_CONTENT_VERSION, _default_dpl_league),
    ]
    for code, version, builder in defaults:
        existing = leagues.get(code)
        if not existing or existing.get("content_version") != version:
            fresh = builder()
            if isinstance(existing, dict):
                if existing.get("channels"):
                    fresh["channels"] = existing["channels"]
                if existing.get("posted_message"):
                    fresh["posted_message"] = existing["posted_message"]
            leagues[code] = fresh
            changed = True

    if changed or not LEAGUE_RULES_FILE.exists():
        LEAGUE_RULES_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


def save_league_rules_store(data: Dict[str, Any]) -> None:
    LEAGUE_RULES_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def get_league_profile(league_name: str) -> Optional[Dict[str, Any]]:
    """Helper for announcements.py to look up a league by code, alias, or name."""
    store = load_league_rules_store()
    target = (league_name or "").strip().lower()
    if not target:
        return None
    for code, lg in store.get("leagues", {}).items():
        aliases = [a.lower() for a in lg.get("aliases", [])]
        if target == code.lower() or target == lg.get("name", "").lower() or target in aliases:
            return lg
    for code, lg in store.get("leagues", {}).items():
        aliases = [a.lower() for a in lg.get("aliases", [])]
        if (
            target in code.lower()
            or code.lower() in target
            or target in lg.get("name", "").lower()
            or any(a in target or target in a for a in aliases)
        ):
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
    official_url = (league.get("official_url") or "").strip()
    header_tag = f"{code} RULEBOOK  —  PREVIEW" if is_preview else f"{code} OFFICIAL RULEBOOK"

    lines: List[str] = [
        f"# {name}",
        f"-# {season}",
        "━━━━━━━━━━━━━━━━━━━━",
        "",
    ]
    for sec in league.get("quick_sections", []):
        lines.append(f"### {sec['title']}")
        lines.append(sec["body"])
        lines.append("")

    lines.append("━━━━━━━━━━━━━━━━━━━━")
    if official_url:
        lines.append(
            f"-# Pick a topic below for full details, or read the [Official {code} Rulebook]({official_url})."
        )
    else:
        lines.append("-# Select any topic in the menu below to read the full rules privately.")

    desc = "\n".join(lines).strip()
    if len(desc) > 4000:
        desc = desc[:3980].rstrip() + "\n…*(truncated)*"

    embed = discord.Embed(description=desc, color=ROYAL_GOLD)
    icon_url = guild.icon.url if (guild and guild.icon) else None
    embed.set_author(name=f"NEXUS ROYALS FC  —  {header_tag}", icon_url=icon_url)
    embed.set_footer(text=f"{code} Matchday Guide  •  Tap dropdown below for full details", icon_url=icon_url)
    return embed


def build_detail_section_embed(
    league: Dict[str, Any],
    sec: Dict[str, Any],
    guild: Optional[discord.Guild] = None,
) -> discord.Embed:
    code = league.get("code", "LEAGUE")
    season = league.get("season", "")
    official_url = (league.get("official_url") or "").strip()
    footer_note = f"\n\n-# Full source: [Official {code} Rulebook]({official_url})" if official_url else ""
    desc = f"# {sec['title']}\n-# {code}  •  {season}\n━━━━━━━━━━━━━━━━━━━━\n\n{sec['content']}{footer_note}"
    if len(desc) > 4000:
        desc = desc[:3980].rstrip() + "\n…*(truncated)*"

    embed = discord.Embed(description=desc, color=ROYAL_GOLD)
    icon_url = guild.icon.url if (guild and guild.icon) else None
    embed.set_author(name=f"NEXUS ROYALS FC  —  {code} RULEBOOK", icon_url=icon_url)
    embed.set_footer(text="Only visible to you  •  Pick another topic from the menu anytime", icon_url=icon_url)
    return embed


def build_checklist_embed(
    league: Dict[str, Any],
    guild: Optional[discord.Guild] = None,
) -> discord.Embed:
    code = league.get("code", "LEAGUE")
    chk = league.get("matchday_checklist", {})
    official_url = (league.get("official_url") or "").strip()
    lines = [
        f"# {code} Pre-Kickoff Checklist",
        f"-# {league.get('season', '')}",
        "━━━━━━━━━━━━━━━━━━━━",
        "",
    ]
    labels = [
        ("kickoff", "⏳ Kickoff & Grace Period"),
        ("builds", "📏 Heights, Builds & Sheets"),
        ("minimums", "⚖️ Minimums, ANY & Subs"),
        ("subs_exploits", "🚫 Gameplay & Violations"),
        ("lobby", "🔌 Hosting & Restarts"),
        ("streaming", "🎥 Streaming & Deadlines"),
    ]
    for k, title in labels:
        if chk.get(k):
            lines.append(f"**{title}**\n{chk[k]}")
            lines.append("")
    if official_url:
        lines.append(f"-# Full source: [Official {code} Rulebook]({official_url})")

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
            label="Quick Checklist",
            style=discord.ButtonStyle.secondary,
            custom_id=f"nrfc_lrules:{self.league_code}:checklist",
            row=1,
        )
        btn_chk.callback = self._on_checklist
        self.add_item(btn_chk)

        official_url = (league.get("official_url") or "").strip()
        if official_url:
            self.add_item(
                discord.ui.Button(
                    label="Official Rulebook",
                    style=discord.ButtonStyle.link,
                    url=official_url,
                    row=1,
                )
            )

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
        description="View and manage official league rulebooks (PCA, NACL, NACL-CAS, NAPC, DPL)",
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

    @lrules_group.command(name="view", description="Open a league's Matchday Guide & full rulebook privately")
    @app_commands.describe(league="League code (PCA, NACL, NACL-CAS, NAPC, or DPL)")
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
    @app_commands.describe(league="League code (PCA, NACL, NACL-CAS, NAPC, or DPL)")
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
        league="League code (PCA, NACL, NACL-CAS, NAPC, or DPL)",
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
    @app_commands.describe(league="League code (PCA, NACL, NACL-CAS, NAPC, or DPL)")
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
        league="League code (PCA, NACL, NACL-CAS, NAPC, or DPL)",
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
