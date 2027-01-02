import copy
import json
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

import discord
from discord import app_commands
from discord.ext import commands

ROYAL_GOLD = 0xC9A227
GOLD_COLOR = ROYAL_GOLD
EST_TZ = ZoneInfo("America/New_York")
SCHEDULE_DATA_FILE = Path("schedule_data.json")
LEAGUE_RULES_FILE = Path("league_rules.json")

DEFAULT_SCHEDULE_CHANNEL_ID = 1546299359287836762      # 🗓️│match-schedule
DEFAULT_AVAILABILITY_CHANNEL_ID = 1542646321817587852  # 📋│weekly-availability

DAY_ORDER = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
DAY_ABBR = {
    "Monday": "MON",
    "Tuesday": "TUE",
    "Wednesday": "WED",
    "Thursday": "THU",
    "Friday": "FRI",
    "Saturday": "SAT",
    "Sunday": "SUN",
}

LEAGUE_BOARDS: List[Dict[str, Any]] = [
    {
        "code": "PCA",
        "title": "PCA LEAGUE",
        "tokens": ("pca",),
        "phrases": ("pro clubs association",),
        "rules_code": "PCA",
    },
    {
        "code": "NAPC",
        "title": "NAPC SUNDAY CIRCUIT",
        "tokens": ("napc",),
        "phrases": ("sunday circuit",),
        "rules_code": "NAPC",
    },
    {
        "code": "DPL",
        "title": "DPL LEAGUE",
        "tokens": ("dpl",),
        "phrases": ("dependent league",),
        "rules_code": "DPL",
    },
    {
        "code": "NACL-CAS",
        "title": "NACL CASUAL LEAGUE",
        "tokens": ("cas", "casual"),
        "phrases": ("nacl-cas", "nacl cas", "nacl casual", "casual league", "entry league", "champions cup", "ggg cup", "super cup"),
        "rules_code": "NACL-CAS",
    },
    {
        "code": "NACL",
        "title": "NACL PRO LEAGUE",
        "tokens": ("nacl",),
        "exclude_tokens": ("cas", "casual"),
        "phrases": ("pro west", "pro open", "nacl pro"),
        "rules_code": "NACL",
    },
    {
        "code": "NAL",
        "title": "NORTH AMERICAN LEAGUE",
        "tokens": ("nal",),
        "phrases": ("north american league", "north american"),
        "rules_code": "NAL",
    },
]


def _tokenize(text: str) -> set:
    return {t for t in re.split(r"[^a-z0-9]+", (text or "").lower()) if t}


def _match_league_code(league_label: str) -> Optional[str]:
    raw = (league_label or "").strip().lower()
    if not raw:
        return None
    toks = _tokenize(raw)
    for b in LEAGUE_BOARDS:
        if any(tok in toks for tok in b["tokens"]):
            return b["code"]
        if any(ph in raw for ph in b["phrases"]):
            return b["code"]
    return None


def _get_board_def(code: str) -> Optional[Dict[str, Any]]:
    c = (code or "").strip().upper()
    return next((b for b in LEAGUE_BOARDS if b["code"] == c), None)


def _parse_est_timestamp(date_str: str, time_str: str) -> Optional[int]:
    """Parse YYYY-MM-DD + '9:00 PM' (or '21:00') in America/New_York to Unix timestamp."""
    d_clean = date_str.strip()
    t_clean = re.sub(r"\s*(EST|EDT|ET)\s*$", "", time_str.strip(), flags=re.IGNORECASE).strip().upper()
    t_clean = re.sub(r"(AM|PM)$", r" \1", t_clean).strip()
    t_clean = re.sub(r"\s+", " ", t_clean)

    for fmt in ("%Y-%m-%d %I:%M %p", "%Y-%m-%d %I %p", "%Y-%m-%d %H:%M"):
        try:
            dt = datetime.strptime(f"{d_clean} {t_clean}", fmt).replace(tzinfo=EST_TZ)
            return int(dt.timestamp())
        except ValueError:
            continue
    return None


def _compute_day_warmup_line(day_name: str, matches: List[dict], is_archive: bool = False) -> str:
    is_sun = day_name.strip().lower() == "sunday"
    default_lbl = "7:30 PM EST" if is_sun else "8:00 PM EST"
    hm = (19, 30) if is_sun else (20, 0)

    valid_ts = sorted(int(m["timestamp"]) for m in matches if m.get("timestamp"))
    if valid_ts:
        base_dt = datetime.fromtimestamp(valid_ts[0], tz=EST_TZ)
        w_dt = base_dt.replace(hour=hm[0], minute=hm[1], second=0)
        w_ts = int(w_dt.timestamp())
        if is_archive:
            return f"⏱️ **Warm-Up:** **{default_lbl}** • <t:{w_ts}:t>"
        return f"⏱️ **Warm-Up:** **{default_lbl}** • <t:{w_ts}:t> (<t:{w_ts}:R>)"
    return f"⏱️ **Warm-Up:** **{default_lbl}**"


def _default_guild_schedule() -> dict:
    return {
        "channel_id": DEFAULT_SCHEDULE_CHANNEL_ID,
        "availability_channel_id": DEFAULT_AVAILABILITY_CHANNEL_ID,
        "last_message_id": None,
        "league_cards": {},
        "week_label": "DEC 28 – JAN 3",
        "status_note": "Full weekend schedule locked",
        "offday_note": "Division grind on off days — stay active!",
        "completed_leagues": [
            {"name": "NAL League", "badge": "🏆", "result": "CHAMPIONS"},
            {"name": "DPL League", "badge": "🥈", "result": "FINALISTS"},
        ],
        "active_leagues": [
            {"name": "PCA", "summary": "3 of 3 Scheduled (Sat)", "prize": "$500", "standing": "#5"},
            {"name": "NAPC", "summary": "2 Games + 1 FF (Sun)", "prize": "$350", "standing": "#6"},
        ],
        "days": {
            "Saturday": {
                "date_label": "JAN 2",
                "league": "PCA",
                "matches": [
                    {
                        "time_label": "9:00 PM EST",
                        "timestamp": 1798941600,
                        "opponent": "Real Vendetta",
                        "home_away": "Home",
                        "note": "",
                        "league": "PCA",
                    },
                    {
                        "time_label": "9:30 PM EST",
                        "timestamp": 1798943400,
                        "opponent": "Orion FC",
                        "home_away": "Away",
                        "note": "",
                        "league": "PCA",
                    },
                    {
                        "time_label": "10:00 PM EST",
                        "timestamp": 1798945200,
                        "opponent": "P3SOS",
                        "home_away": "Home",
                        "note": "",
                        "league": "PCA",
                    },
                ],
                "tbd_text": "",
                "tbd_timestamp": None,
                "tbd_time_label": "",
            },
            "Sunday": {
                "date_label": "JAN 3",
                "league": "NAPC",
                "matches": [
                    {
                        "time_label": "8:00 PM EST",
                        "timestamp": 1799024400,
                        "opponent": "Es Alderlane CF",
                        "home_away": "Away",
                        "note": "",
                        "league": "NAPC",
                    },
                    {
                        "time_label": "8:30 PM EST",
                        "timestamp": 1799026200,
                        "opponent": "Forfeit (FF)",
                        "home_away": "FF",
                        "note": "No match — 30 min break before Game 3",
                        "league": "NAPC",
                    },
                    {
                        "time_label": "9:00 PM EST",
                        "timestamp": 1799028000,
                        "opponent": "AC Vendetta",
                        "home_away": "Away",
                        "note": "",
                        "league": "NAPC",
                    },
                ],
                "tbd_text": "",
                "tbd_timestamp": None,
                "tbd_time_label": "",
            },
        },
        "history": [],
    }


def _extract_league_days(snap_or_cfg: dict, code: str) -> List[Tuple[str, dict, List[dict]]]:
    """Return [(day_name, day_dict, filtered_matches), ...] belonging to `code`."""
    target = code.upper()
    days_map: Dict[str, dict] = snap_or_cfg.get("days") or {}
    results: List[Tuple[str, dict, List[dict]]] = []

    for day_name in DAY_ORDER:
        d = days_map.get(day_name)
        if not isinstance(d, dict):
            continue
        day_league = d.get("league") or ""
        day_code = _match_league_code(day_league)
        raw_matches = d.get("matches") or []

        matched_matches = []
        for m in raw_matches:
            m_code = _match_league_code(m.get("league") or day_league)
            if m_code == target:
                matched_matches.append(m)

        tbd_text = (d.get("tbd_text") or "").strip()
        has_tbd = bool(tbd_text) and day_code == target

        if matched_matches or has_tbd:
            results.append((day_name, d, matched_matches))
    return results


def build_schedule_history_view(cfg: dict) -> Optional[discord.ui.View]:
    """Attach a persistent Past Weeks History dropdown to the master schedule when archived weeks exist."""
    history = cfg.get("history") or []
    if not history:
        return None

    options: List[discord.SelectOption] = []
    for idx, snap in enumerate(history[:25]):
        w_lbl = (snap.get("week_label") or f"Past Week #{idx + 1}").strip()
        m_cnt = sum(len((d or {}).get("matches") or []) for d in (snap.get("days") or {}).values())
        leagues = ", ".join(lg.get("name", "") for lg in (snap.get("active_leagues") or []) if lg.get("name"))
        desc_parts = [f"{m_cnt} match{'es' if m_cnt != 1 else ''}"]
        if leagues:
            desc_parts.append(leagues)
        options.append(
            discord.SelectOption(
                label=f"Week: {w_lbl}"[:100],
                value=str(idx),
                description=" • ".join(desc_parts)[:100],
            )
        )

    view = discord.ui.View(timeout=None)
    view.add_item(
        discord.ui.Select(
            placeholder="📂 Past Weeks History — pick a week to view…",
            min_values=1,
            max_values=1,
            options=options,
            custom_id="nrfc_sched:history",
            row=0,
        )
    )
    return view


def build_league_history_view(cfg: dict, code: str) -> Optional[discord.ui.View]:
    """Attach a per-league Past Weeks History dropdown filtered only to weeks where `code` had fixtures."""
    history = cfg.get("history") or []
    code_up = code.upper()
    options: List[discord.SelectOption] = []

    for idx, snap in enumerate(history):
        lg_days = _extract_league_days(snap, code_up)
        if not lg_days:
            continue
        w_lbl = (snap.get("week_label") or f"Past Week #{idx + 1}").strip()
        real_cnt = sum(
            1
            for _, _, ms in lg_days
            for m in ms
            if (m.get("home_away") or "").strip().lower() != "ff"
        )
        day_tags = ", ".join(DAY_ABBR.get(dn, dn[:3].upper()) for dn, _, _ in lg_days)
        cnt_lbl = f"{real_cnt} match{'es' if real_cnt != 1 else ''}" if real_cnt else "TBD / Bye"
        desc = f"{cnt_lbl} ({day_tags})" if day_tags else cnt_lbl

        options.append(
            discord.SelectOption(
                label=f"Week: {w_lbl}"[:100],
                value=str(idx),
                description=desc[:100],
            )
        )
        if len(options) >= 25:
            break

    if not options:
        return None

    view = discord.ui.View(timeout=None)
    view.add_item(
        discord.ui.Select(
            placeholder=f"📂 Past {code_up} Weeks — pick a week to view…",
            min_values=1,
            max_values=1,
            options=options,
            custom_id=f"nrfc_sched:lghist:{code_up}",
            row=0,
        )
    )
    return view


class ScheduleCog(commands.Cog):
    schedule_group = app_commands.Group(
        name="schedule",
        description="Manage and post the weekly Nexus Royals FC match calendar & league fixture boards",
        default_permissions=discord.Permissions(manage_messages=True),
    )

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.data: dict = self._load_data()

    def _load_data(self) -> dict:
        if SCHEDULE_DATA_FILE.exists():
            try:
                return json.loads(SCHEDULE_DATA_FILE.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {"guilds": {}}

    def _save_data(self) -> None:
        SCHEDULE_DATA_FILE.write_text(json.dumps(self.data, indent=2), encoding="utf-8")

    def _guild_cfg(self, guild: discord.Guild) -> dict:
        guilds = self.data.setdefault("guilds", {})
        gid = str(guild.id)
        if gid not in guilds:
            guilds[gid] = _default_guild_schedule()
            self._save_data()
        guilds[gid].setdefault("history", [])
        guilds[gid].setdefault("league_cards", {})
        return guilds[gid]

    def _find_active_league(self, cfg: dict, league_name_or_code: str) -> Optional[dict]:
        target_raw = (league_name_or_code or "").strip().lower()
        target_code = _match_league_code(target_raw)
        for lg in cfg.get("active_leagues", []):
            nm = (lg.get("name") or "").strip()
            if nm.lower() == target_raw:
                return lg
            if target_code and _match_league_code(nm) == target_code:
                return lg
        return None

    def _find_completed_league(self, cfg: dict, code: str) -> Optional[dict]:
        target_code = code.upper()
        for c in cfg.get("completed_leagues", []):
            if _match_league_code(c.get("name", "")) == target_code:
                return c
        return None

    def _resolve_league_channels(
        self, guild: discord.Guild, cfg: dict, code: str
    ) -> Dict[str, Optional[discord.TextChannel]]:
        """Locate a league's fixture, rules, and lineup channels automatically."""
        board = _get_board_def(code)
        if not board:
            return {"fixture": None, "rules": None, "lineup": None}

        main_sched_id = int(cfg.get("channel_id", DEFAULT_SCHEDULE_CHANNEL_ID))
        lg_cards = cfg.setdefault("league_cards", {})
        saved_card = lg_cards.get(code.upper()) or {}

        # Load league_rules.json if present for explicit links
        lrules_chs: Dict[str, Any] = {}
        lrules_cog = self.bot.get_cog("LeagueRulesCog")
        if lrules_cog and hasattr(lrules_cog, "store"):
            lrules_chs = ((lrules_cog.store.get("leagues") or {}).get(board["rules_code"]) or {}).get("channels") or {}
        elif LEAGUE_RULES_FILE.exists():
            try:
                lr_data = json.loads(LEAGUE_RULES_FILE.read_text(encoding="utf-8"))
                lrules_chs = ((lr_data.get("leagues") or {}).get(board["rules_code"]) or {}).get("channels") or {}
            except Exception:
                pass

        def _get_ch(cid_val: Any) -> Optional[discord.TextChannel]:
            if cid_val and str(cid_val).isdigit():
                ch_obj = guild.get_channel(int(cid_val))
                if isinstance(ch_obj, discord.TextChannel):
                    return ch_obj
            return None

        fixture_ch = _get_ch(saved_card.get("channel_id")) or _get_ch(lrules_chs.get("fixture_channel_id"))
        rules_ch = _get_ch(lrules_chs.get("rules_channel_id"))
        lineup_ch = _get_ch(lrules_chs.get("scoreboard_channel_id"))

        def _matches_board(ch: discord.TextChannel) -> bool:
            ch_low = ch.name.lower()
            cat_low = ch.category.name.lower() if ch.category else ""
            combined_toks = _tokenize(ch_low) | _tokenize(cat_low)
            if any(ex in combined_toks for ex in board.get("exclude_tokens", ())):
                return False
            if any(tok in combined_toks for tok in board["tokens"]):
                return True
            if any(ph in ch_low or ph in cat_low for ph in board["phrases"]):
                return True
            return False

        if fixture_ch is None:
            for ch in guild.text_channels:
                if ch.id == main_sched_id:
                    continue
                low = ch.name.lower()
                if "match-schedule" in low or "weekly-schedule" in low:
                    continue
                if "fixture" in low and _matches_board(ch):
                    fixture_ch = ch
                    break

        # Look inside the same category (or matching board tokens) for rules & lineup sibling channels
        candidate_Pool = fixture_ch.category.text_channels if (fixture_ch and fixture_ch.category) else guild.text_channels
        for ch in candidate_Pool:
            low = ch.name.lower()
            if rules_ch is None and "rules" in low and _matches_board(ch):
                rules_ch = ch
            if lineup_ch is None and ("lineup" in low or "scoreboard" in low) and _matches_board(ch):
                lineup_ch = ch

        # Backfill missing channel IDs into LeagueRulesCog so /announce matchday picks them up automatically
        if lrules_cog and hasattr(lrules_cog, "store"):
            lg_entry = (lrules_cog.store.get("leagues") or {}).get(board["rules_code"])
            if isinstance(lg_entry, dict):
                chs_dict = lg_entry.setdefault("channels", {})
                dirty = False
                if fixture_ch and not chs_dict.get("fixture_channel_id"):
                    chs_dict["fixture_channel_id"] = str(fixture_ch.id)
                    dirty = True
                if rules_ch and not chs_dict.get("rules_channel_id"):
                    chs_dict["rules_channel_id"] = str(rules_ch.id)
                    dirty = True
                if lineup_ch and not chs_dict.get("scoreboard_channel_id"):
                    chs_dict["scoreboard_channel_id"] = str(lineup_ch.id)
                    dirty = True
                if dirty:
                    try:
                        from leaguerules import save_league_rules_store
                        save_league_rules_store(lrules_cog.store)
                    except Exception:
                        pass

        return {"fixture": fixture_ch, "rules": rules_ch, "lineup": lineup_ch}

    def _archive_current_week(self, cfg: dict) -> bool:
        """Snapshot current week into cfg['history'] (newest first, max 25). Returns True if archived."""
        days = cfg.get("days") or {}
        has_content = any(
            (d.get("matches") or (d.get("tbd_text") or "").strip())
            for d in days.values()
            if isinstance(d, dict)
        )
        if not has_content:
            return False

        snap = {
            "week_label": cfg.get("week_label", "Past Week"),
            "status_note": cfg.get("status_note", ""),
            "offday_note": cfg.get("offday_note", ""),
            "completed_leagues": copy.deepcopy(cfg.get("completed_leagues") or []),
            "active_leagues": copy.deepcopy(cfg.get("active_leagues") or []),
            "days": copy.deepcopy(days),
            "availability_channel_id": cfg.get("availability_channel_id", DEFAULT_AVAILABILITY_CHANNEL_ID),
            "archived_at": int(time.time()),
        }
        hist = cfg.setdefault("history", [])
        hist[:] = [h for h in hist if (h.get("week_label") or "").strip().lower() != snap["week_label"].strip().lower()]
        hist.insert(0, snap)
        del hist[25:]
        return True

    def build_schedule_embed(
        self,
        cfg: dict,
        guild: Optional[discord.Guild] = None,
        is_archive: bool = False,
    ) -> discord.Embed:
        now_est = datetime.now(EST_TZ)
        if is_archive and cfg.get("archived_at"):
            arch_str = datetime.fromtimestamp(int(cfg["archived_at"]), tz=EST_TZ).strftime("%a, %b %d").replace(" 0", " ")
            meta_line = f"-# Archived {arch_str}"
        else:
            updated_str = now_est.strftime("%a, %b %d").replace(" 0", " ")
            status_note = cfg.get("status_note", "").strip()
            meta_line = f"-# Updated {updated_str}" + (f" • {status_note}" if status_note else "")

        avail_cid = cfg.get("availability_channel_id", DEFAULT_AVAILABILITY_CHANNEL_ID)
        offday = cfg.get("offday_note", "").strip()

        desc_lines = [meta_line]
        if not is_archive:
            desc_lines.extend(["", f"Log availability in <#{avail_cid}> early."])
            if offday:
                desc_lines.append(f"-# {offday}")
        desc_lines.append("\u200b")

        prefix = "📂 ARCHIVED SCHEDULE" if is_archive else "📅 WEEKLY SCHEDULE"
        embed = discord.Embed(
            title=f"{prefix} • {cfg.get('week_label', 'THIS WEEK').upper()}",
            description="\n".join(desc_lines),
            color=ROYAL_GOLD,
        )
        icon_url = guild.icon.url if (guild and guild.icon) else None
        embed.set_author(name="NEXUS ROYALS FC • MATCHDAY OPS", icon_url=icon_url)

        fields: List[tuple] = []

        completed = cfg.get("completed_leagues") or []
        if completed:
            c_lines = [
                f"{c.get('badge', '🏆')} **{c['name']}** — **{c['result']}**"
                for c in completed
            ]
            fields.append(("▸ COMPLETED SEASONS", "\n".join(c_lines)))

        active = cfg.get("active_leagues") or []
        if active:
            a_blocks = []
            for lg in active:
                top_parts = [f"**{lg['name']}**"]
                if lg.get("standing"):
                    top_parts.append(f"Standing **{lg['standing']}**")
                if lg.get("prize"):
                    prize_clean = lg["prize"].replace(" Prize", "").strip()
                    top_parts.append(f"💰 **{prize_clean}**")
                block = " • ".join(top_parts)
                if lg.get("summary"):
                    block += f"\n-# {lg['summary']}"
                a_blocks.append(block)
            fields.append(("▸ ACTIVE THIS WEEK", "\n\n".join(a_blocks)))

        days_map: Dict[str, dict] = cfg.get("days") or {}
        for day_name in DAY_ORDER:
            d = days_map.get(day_name)
            if not d:
                continue
            matches = d.get("matches") or []
            tbd_text = (d.get("tbd_text") or "").strip()
            if not matches and not tbd_text:
                continue

            distinct_leagues: List[str] = []
            for m in matches:
                ml = (m.get("league") or d.get("league") or "").strip()
                if ml and ml.lower() not in [x.lower() for x in distinct_leagues]:
                    distinct_leagues.append(ml)
            if not distinct_leagues:
                distinct_leagues = [(d.get("league") or "Matchday").strip()]

            lg_header = " / ".join(x.upper() for x in distinct_leagues)
            lg_meta = self._find_active_league(cfg, distinct_leagues[0]) if len(distinct_leagues) == 1 else None
            sub_parts = []
            if lg_meta:
                if lg_meta.get("standing"):
                    sub_parts.append(f"Standing {lg_meta['standing']}")
                if lg_meta.get("prize"):
                    p_txt = lg_meta["prize"]
                    sub_parts.append(p_txt if "prize" in p_txt.lower() else f"{p_txt} Prize")

            body_blocks: List[str] = []
            if sub_parts:
                body_blocks.append(f"-# {' • '.join(sub_parts)}")

            if matches:
                multi_lg = len(distinct_leagues) > 1
                for m in sorted(matches, key=lambda x: int(x.get("timestamp") or 0)):
                    ts = m.get("timestamp")
                    t_label = m.get("time_label") or "TBD"
                    ha = (m.get("home_away") or "Home").strip().lower()
                    icon = "⏭️" if ha == "ff" else "⚽"
                    if ts:
                        time_line = (
                            f"{icon} **{t_label}** • <t:{ts}:t>"
                            if is_archive
                            else f"{icon} **{t_label}** • <t:{ts}:t> (<t:{ts}:R>)"
                        )
                    else:
                        time_line = f"{icon} **{t_label}**"
                    if multi_lg and m.get("league"):
                        time_line += f"  `[{m['league']}]`"

                    opp = m.get("opponent") or "TBD"
                    if ha == "ff":
                        fixture = f"> **{opp}**"
                    elif ha == "away":
                        fixture = f"> {opp} vs **Nexus Royals FC** *(A)*"
                    elif ha == "home":
                        fixture = f"> **Nexus Royals FC** vs {opp} *(H)*"
                    else:
                        fixture = f"> **Nexus Royals FC** vs {opp}"
                    note = (m.get("note") or "").strip()
                    if note:
                        fixture += f"\n-# {note}"
                    body_blocks.append(f"{time_line}\n{fixture}")
            elif tbd_text:
                tbd_ts = d.get("tbd_timestamp")
                tbd_tlabel = (d.get("tbd_time_label") or "Kickoff TBD").strip()
                if tbd_ts:
                    time_line = (
                        f"⏳ **{tbd_tlabel}** • <t:{tbd_ts}:t>"
                        if is_archive
                        else f"⏳ **{tbd_tlabel}** • <t:{tbd_ts}:t> (<t:{tbd_ts}:R>)"
                    )
                else:
                    time_line = f"⏳ **{tbd_tlabel}**"
                body_blocks.append(
                    f"{time_line}\n> **{tbd_text}**\n-# Updates in-place once fixtures drop."
                )

            day_short = DAY_ABBR.get(day_name, day_name[:3].upper())
            date_suffix = f", {d['date_label'].upper()}" if d.get("date_label") else ""
            field_title = f"🗓️ {day_short}{date_suffix} • {lg_header}"
            fields.append((field_title, "\n\n".join(body_blocks)))

        for idx, (fname, fval) in enumerate(fields):
            if idx < len(fields) - 1:
                val = fval[:1020] + "\n\u200b"
            else:
                val = fval[:1024]
            embed.add_field(name=fname, value=val, inline=False)

        has_hist = bool(cfg.get("history"))
        footer_extra = " • Visible only to you" if is_archive else (" • Use dropdown below for past weeks" if has_hist else "")
        embed.set_footer(text=f"👑 Advantage Royals! • {cfg.get('week_label', 'This Week')}{footer_extra}", icon_url=icon_url)
        return embed

    def build_league_fixture_embed(
        self,
        cfg: dict,
        code: str,
        guild: Optional[discord.Guild] = None,
        is_archive: bool = False,
    ) -> discord.Embed:
        """Build a mobile-first Royal Gold single-league fixture card pulled straight from cfg."""
        code_up = code.upper()
        board = _get_board_def(code_up) or {"code": code_up, "title": f"{code_up} LEAGUE"}
        lg_days = _extract_league_days(cfg, code_up)
        active_meta = self._find_active_league(cfg, code_up) or {}
        comp_meta = self._find_completed_league(cfg, code_up)

        prize_raw = (active_meta.get("prize") or "").strip()
        standing_raw = (active_meta.get("standing") or "").strip()
        week_lbl = (cfg.get("week_label") or "THIS WEEK").strip().upper()

        if prize_raw:
            p_up = prize_raw.upper()
            p_tag = p_up if "PRIZE" in p_up else f"{p_up} PRIZE"
            headline = f"📂 {board['title']} — ARCHIVE" if is_archive else f"🏆 {board['title']} — {p_tag}"
        else:
            headline = f"📂 {board['title']} — ARCHIVE" if is_archive else f"🏆 {board['title']} — FIXTURES"

        real_match_cnt = sum(
            1
            for _, _, ms in lg_days
            for m in ms
            if (m.get("home_away") or "").strip().lower() != "ff"
        )

        sub_bits = [f"WEEK OF {week_lbl}"]
        if standing_raw:
            sub_bits.append(f"Standing {standing_raw}")
        elif comp_meta and not lg_days:
            sub_bits.append(f"{comp_meta.get('badge', '🏆')} {comp_meta.get('result', 'COMPLETED')}")
        if real_match_cnt:
            sub_bits.append(f"{real_match_cnt} Match" if real_match_cnt == 1 else f"{real_match_cnt} Matches")
        if not is_archive:
            updated_str = datetime.now(EST_TZ).strftime("%b %d").replace(" 0", " ")
            sub_bits.append(f"Updated {updated_str}")

        lines: List[str] = [
            f"## {headline}",
            f"-# {'  •  '.join(sub_bits)}",
        ]

        if not is_archive and guild:
            avail_cid = cfg.get("availability_channel_id", DEFAULT_AVAILABILITY_CHANNEL_ID)
            chs = self._resolve_league_channels(guild, cfg, code_up)
            nav_bits = [f"📋 **RSVP:** <#{avail_cid}>"]
            if chs.get("rules"):
                nav_bits.append(f"📜 **Rules:** {chs['rules'].mention}")
            if chs.get("lineup"):
                nav_bits.append(f"👥 **Lineup:** {chs['lineup'].mention}")
            lines.extend(["", "  •  ".join(nav_bits)])

        lines.extend(["", "━━━━━━━━━━━━━━"])

        if lg_days:
            for idx, (day_name, d, ms) in enumerate(lg_days):
                if idx > 0:
                    lines.extend(["", "━━━━━━━━━━━━━━"])
                date_Part = f", {d['date_label'].upper()}" if d.get("date_label") else ""
                # Show specific sub-competition tag if e.g. NACL Pro vs NACL CAS
                sub_lg = (d.get("league") or "").strip()
                sub_tag = ""
                if code_up == "NACL" and sub_lg and sub_lg.upper() not in ("NACL", "NACL PRO", "NACL PRO LEAGUE"):
                    sub_tag = f"  •  {sub_lg.upper()}"
                lines.append(f"### 🗓️ {day_name.upper()}{date_Part}{sub_tag}")

                if ms:
                    lines.append(_compute_day_warmup_line(day_name, ms, is_archive=is_archive))
                    lines.append("")
                    for m in sorted(ms, key=lambda x: int(x.get("timestamp") or 0)):
                        ts = m.get("timestamp")
                        t_label = m.get("time_label") or "TBD"
                        ha = (m.get("home_away") or "Home").strip().lower()
                        icon = "⏭️" if ha == "ff" else "⚽"
                        if ts:
                            t_str = (
                                f"**{t_label}** • <t:{ts}:t>"
                                if is_archive
                                else f"**{t_label}** • <t:{ts}:t> (<t:{ts}:R>)"
                            )
                        else:
                            t_str = f"**{t_label}**"

                        opp = m.get("opponent") or "TBD"
                        if ha == "ff":
                            fix_line = f"> **{opp}**"
                        elif ha == "away":
                            fix_line = f"> {opp} vs **Nexus Royals FC** *(A)*"
                        elif ha == "home":
                            fix_line = f"> **Nexus Royals FC** vs {opp} *(H)*"
                        else:
                            fix_line = f"> **Nexus Royals FC** vs {opp}"
                        note = (m.get("note") or "").strip()
                        if note:
                            fix_line += f"\n-# {note}"
                        lines.append(f"{icon} {t_str}\n{fix_line}")
                        lines.append("")
                else:
                    tbd_text = (d.get("tbd_text") or "Fixtures TBD").strip()
                    tbd_ts = d.get("tbd_timestamp")
                    tbd_tlabel = (d.get("tbd_time_label") or "Kickoff TBD").strip()
                    if tbd_ts:
                        t_str = (
                            f"**{tbd_tlabel}** • <t:{tbd_ts}:t>"
                            if is_archive
                            else f"**{tbd_tlabel}** • <t:{tbd_ts}:t> (<t:{tbd_ts}:R>)"
                        )
                    else:
                        t_str = f"**{tbd_tlabel}**"
                    lines.append(f"⏳ {t_str}\n> **{tbd_text}**")
                    if not is_archive:
                        lines.append("-# Updates automatically in-place once opponents drop.")
                    lines.append("")
        else:
            lines.append("")
            if comp_meta:
                lines.append(
                    f"{comp_meta.get('badge', '🏆')} **Season Result:** **{comp_meta.get('result', 'COMPLETED')}** ({comp_meta.get('name', board['title'])})"
                )
            lines.append(f"⏳ **No {code_up} fixtures scheduled yet for {week_lbl}.**")
            main_cid = cfg.get("channel_id", DEFAULT_SCHEDULE_CHANNEL_ID)
            lines.append(f"-# Auto-synced with <#{main_cid}> — updates in-place as soon as {code_up} matches are scheduled.")

        desc = "\n".join(lines).strip()
        if len(desc) > 4000:
            desc = desc[:3980].rstrip() + "\n…*(truncated)*"

        embed = discord.Embed(description=desc, color=ROYAL_GOLD)
        icon_url = guild.icon.url if (guild and guild.icon) else None
        embed.set_author(
            name=f"NEXUS ROYALS FC  •  {code_up} OFFICIAL FIXTURES",
            icon_url=icon_url,
        )
        has_lg_hist = build_league_history_view(cfg, code_up) is not None
        if is_archive:
            footer_txt = f"👑 Advantage Royals!  •  {code_up} ({week_lbl})  •  Visible only to you"
        elif has_lg_hist:
            footer_txt = f"👑 Advantage Royals!  •  Auto-synced  •  Tap dropdown for past {code_up} weeks"
        else:
            footer_txt = "👑 Advantage Royals!  •  Auto-synced from #match-schedule"
        embed.set_footer(text=footer_txt, icon_url=icon_url)
        return embed

    async def sync_all_league_boards(
        self, guild: discord.Guild, cfg: dict, force_new: bool = False
    ) -> List[str]:
        """Create or in-place update the single live Royal Gold post in every detected #...-fixture channel."""
        synced_notes: List[str] = []
        lg_cards = cfg.setdefault("league_cards", {})

        for board in LEAGUE_BOARDS:
            code = board["code"]
            chs = self._resolve_league_channels(guild, cfg, code)
            fix_ch = chs.get("fixture")
            if not isinstance(fix_ch, discord.TextChannel):
                continue

            perms = fix_ch.permissions_for(guild.me)
            if not (perms.view_channel and perms.send_messages and perms.embed_links):
                synced_notes.append(f"⚠️ {fix_ch.mention} *(missing send/embed permission)*")
                continue

            embed = self.build_league_fixture_embed(cfg, code, guild=guild, is_archive=False)
            view = build_league_history_view(cfg, code)
            card_rec = lg_cards.setdefault(code, {})
            saved_mid = card_rec.get("last_message_id")

            msg: Optional[discord.Message] = None
            if saved_mid and not force_new and int(card_rec.get("channel_id") or fix_ch.id) == fix_ch.id:
                try:
                    msg = await fix_ch.fetch_message(int(saved_mid))
                    await msg.edit(embed=embed, view=view)
                except Exception:
                    msg = None

            # If no saved message ID yet, check recent messages so we adopt an existing bot fixture post instead of duplicating
            if msg is None and not force_new and perms.read_message_history:
                try:
                    async for recent in fix_ch.history(limit=15):
                        if recent.author.id == guild.me.id and recent.embeds:
                            auth_name = (recent.embeds[0].author.name or "") if recent.embeds[0].author else ""
                            if "OFFICIAL FIXTURES" in auth_name.upper():
                                await recent.edit(embed=embed, view=view)
                                msg = recent
                                break
                except Exception:
                    msg = None

            if msg is None:
                kwargs: Dict[str, Any] = {
                    "embed": embed,
                    "allowed_mentions": discord.AllowedMentions.none(), "silent": True,
                }
                if view:
                    kwargs["view"] = view
                try:
                    msg = await fix_ch.send(**kwargs)
                except Exception as exc:
                    synced_notes.append(f"⚠️ {fix_ch.mention} (`{exc}`)")
                    continue

            card_rec["channel_id"] = fix_ch.id
            card_rec["last_message_id"] = msg.id
            synced_notes.append(f"{fix_ch.mention}")

        self._save_data()
        return synced_notes

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        if interaction.type != discord.InteractionType.component or not interaction.guild:
            return
        cid = (interaction.data or {}).get("custom_id", "")
        if cid == "nrfc_sched:history":
            cfg = self._guild_cfg(interaction.guild)
            history = cfg.get("history") or []
            vals = (interaction.data or {}).get("values") or []
            if not vals or not vals[0].isdigit():
                await interaction.response.send_message("Archived week not found.", ephemeral=True)
                return
            idx = int(vals[0])
            if idx < 0 or idx >= len(history):
                await interaction.response.send_message("Archived week not found.", ephemeral=True)
                return
            embed = self.build_schedule_embed(history[idx], guild=interaction.guild, is_archive=True)
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return

        if cid.startswith("nrfc_sched:lghist:"):
            code = cid.split(":", 2)[2].upper()
            cfg = self._guild_cfg(interaction.guild)
            history = cfg.get("history") or []
            vals = (interaction.data or {}).get("values") or []
            if not vals or not vals[0].isdigit():
                await interaction.response.send_message("Archived week not found.", ephemeral=True)
                return
            idx = int(vals[0])
            if idx < 0 or idx >= len(history):
                await interaction.response.send_message("Archived week not found.", ephemeral=True)
                return
            embed = self.build_league_fixture_embed(
                history[idx], code, guild=interaction.guild, is_archive=True
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)

    # ==========================================================================
    # SLASH COMMANDS (/schedule ...)
    # ==========================================================================
    @schedule_group.command(name="preview", description="Privately preview the Master Weekly Calendar or an individual league fixture board")
    @app_commands.describe(board="Choose Master Calendar or a specific league fixture card")
    @app_commands.choices(
        board=[
            app_commands.Choice(name="Master Weekly Calendar (#match-schedule)", value="MASTER"),
            app_commands.Choice(name="PCA Fixture Board (#pca-fixture)", value="PCA"),
            app_commands.Choice(name="NAPC Fixture Board (#napc-fixture)", value="NAPC"),
            app_commands.Choice(name="DPL Fixture Board (#dpl-fixture)", value="DPL"),
            app_commands.Choice(name="NACL Pro Fixture Board (#nacl-fixture)", value="NACL"),
            app_commands.Choice(name="NACL Casual Fixture Board (#nacl-cas-fixture)", value="NACL-CAS"),
            app_commands.Choice(name="NAL Fixture Board (#nal-fixture)", value="NAL"),
        ]
    )
    async def schedule_preview(
        self,
        interaction: discord.Interaction,
        board: Optional[app_commands.Choice[str]] = None,
    ):
        cfg = self._guild_cfg(interaction.guild)
        chosen = board.value if board else "MASTER"
        if chosen == "MASTER":
            embed = self.build_schedule_embed(cfg, guild=interaction.guild)
            view = build_schedule_history_view(cfg)
        else:
            embed = self.build_league_fixture_embed(cfg, chosen, guild=interaction.guild)
            view = build_league_history_view(cfg, chosen)

        if view:
            await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
        else:
            await interaction.response.send_message(embed=embed, ephemeral=True)

    @schedule_group.command(name="post", description="Update/post #match-schedule AND auto-sync all individual league #...-fixture channels")
    @app_commands.describe(
        channel="Optional override for master schedule channel (defaults to #🗓️│match-schedule)",
        force_new="Post fresh messages instead of editing existing live posts in-place (default: False)",
    )
    async def schedule_post(
        self,
        interaction: discord.Interaction,
        channel: Optional[discord.TextChannel] = None,
        force_new: bool = False,
    ):
        await interaction.response.defer(ephemeral=True)
        cfg = self._guild_cfg(interaction.guild)
        target = channel or interaction.guild.get_channel(int(cfg.get("channel_id", DEFAULT_SCHEDULE_CHANNEL_ID)))
        if not isinstance(target, discord.TextChannel):
            await interaction.followup.send("Could not find `#match-schedule`. Pass `channel:` explicitly.", ephemeral=True)
            return

        embed = self.build_schedule_embed(cfg, guild=interaction.guild)
        view = build_schedule_history_view(cfg)

        msg = None
        existing_mid = cfg.get("last_message_id")
        if existing_mid and not force_new and int(cfg.get("channel_id", target.id)) == target.id:
            try:
                old_msg = await target.fetch_message(int(existing_mid))
                await old_msg.edit(embed=embed, view=view)
                msg = old_msg
            except Exception:
                msg = None

        if msg is None:
            kwargs: Dict[str, Any] = {"embed": embed, "allowed_mentions": discord.AllowedMentions.none(), "silent": True}
            if view:
                kwargs["view"] = view
            msg = await target.send(**kwargs)

        cfg["channel_id"] = target.id
        cfg["last_message_id"] = msg.id
        self._save_data()

        synced_boards = await self.sync_all_league_boards(interaction.guild, cfg, force_new=force_new)
        boards_str = ", ".join(synced_boards) if synced_boards else "*No `#...-fixture` channels detected*"
        await interaction.followup.send(
            f"✅ **Master Calendar:** Updated in {target.mention} (`{msg.id}`).\n"
            f"✅ **Auto-Synced League Fixture Boards ({len(synced_boards)}):** {boards_str}",
            ephemeral=True,
        )

    @schedule_group.command(name="update", description="Edit #match-schedule AND all individual league #...-fixture cards in-place")
    @app_commands.describe(message_id="Optional message ID if adopting a specific existing master schedule post")
    async def schedule_update(self, interaction: discord.Interaction, message_id: Optional[str] = None):
        await interaction.response.defer(ephemeral=True)
        cfg = self._guild_cfg(interaction.guild)
        target = interaction.guild.get_channel(int(cfg.get("channel_id", DEFAULT_SCHEDULE_CHANNEL_ID)))
        mid = int(message_id.strip()) if (message_id and message_id.strip().isdigit()) else cfg.get("last_message_id")
        if not isinstance(target, discord.TextChannel) or not mid:
            await interaction.followup.send(
                "No saved master weekly calendar message found yet. Run `/schedule post` once (or pass `message_id:`).",
                ephemeral=True,
            )
            return

        try:
            msg = await target.fetch_message(int(mid))
            embed = self.build_schedule_embed(cfg, guild=interaction.guild)
            view = build_schedule_history_view(cfg)
            await msg.edit(embed=embed, view=view)
            cfg["last_message_id"] = msg.id
            self._save_data()
        except Exception as e:
            await interaction.followup.send(f"Could not edit master message `{mid}`: `{e}`", ephemeral=True)
            return

        synced_boards = await self.sync_all_league_boards(interaction.guild, cfg, force_new=False)
        boards_str = ", ".join(synced_boards) if synced_boards else "*None*"
        await interaction.followup.send(
            f"✅ Updated {target.mention} in-place + synced **{len(synced_boards)}** league fixture board(s): {boards_str}.",
            ephemeral=True,
        )

    @schedule_group.command(name="bind_fixture", description="Manually bind a league's auto-synced fixture card to a specific channel")
    @app_commands.choices(
        league=[
            app_commands.Choice(name="PCA", value="PCA"),
            app_commands.Choice(name="NAPC", value="NAPC"),
            app_commands.Choice(name="DPL", value="DPL"),
            app_commands.Choice(name="NACL", value="NACL"),
            app_commands.Choice(name="NACL-CAS", value="NACL-CAS"),
            app_commands.Choice(name="NAL", value="NAL"),
        ]
    )
    async def schedule_bind_fixture(
        self,
        interaction: discord.Interaction,
        league: app_commands.Choice[str],
        channel: discord.TextChannel,
    ):
        cfg = self._guild_cfg(interaction.guild)
        rec = cfg.setdefault("league_cards", {}).setdefault(league.value, {})
        if rec.get("channel_id") != channel.id:
            rec["channel_id"] = channel.id
            rec["last_message_id"] = None
        self._save_data()
        await interaction.response.send_message(
            f"Bound **{league.value}** fixture board to {channel.mention}. Run `/schedule post` or `/schedule update` to sync it.",
            ephemeral=True,
        )

    @schedule_group.command(name="archive", description="Save the current week into the Past Weeks History dropdowns (Master + Per-League)")
    async def schedule_archive(self, interaction: discord.Interaction):
        cfg = self._guild_cfg(interaction.guild)
        if not self._archive_current_week(cfg):
            await interaction.response.send_message("Current week has no matches to archive.", ephemeral=True)
            return
        self._save_data()
        await interaction.response.send_message(
            f"Archived **`{cfg['week_label']}`** into the Past Weeks History dropdowns ({len(cfg['history'])} saved). Run `/schedule update` to refresh all live boards.",
            ephemeral=True,
        )

    @schedule_group.command(name="week", description="Start a new week (auto-archives previous week to all History dropdowns when resetting)")
    @app_commands.describe(
        week_label="e.g. Jan 4 – Jan 10",
        status_note="Short status line (e.g. 'Sunday NAPC opponents pending' or 'Schedule locked')",
        reset_days="Archive previous week to History dropdowns & clear matchdays? (default: False)",
    )
    async def schedule_week(
        self,
        interaction: discord.Interaction,
        week_label: str,
        status_note: Optional[str] = None,
        reset_days: bool = False,
    ):
        cfg = self._guild_cfg(interaction.guild)
        archived_old = False
        old_label = cfg.get("week_label", "")
        if reset_days:
            archived_old = self._archive_current_week(cfg)
            cfg["days"] = {}

        cfg["week_label"] = week_label.strip()
        if status_note is not None:
            cfg["status_note"] = status_note.strip()
        self._save_data()

        arch_msg = (
            f" Archived **`{old_label}`** into the Master & League Past Weeks dropdowns and cleared matchdays."
            if archived_old
            else (" Cleared old matchdays." if reset_days else "")
        )
        await interaction.response.send_message(
            f"Updated week to **`{cfg['week_label']}`**.{arch_msg} Run `/schedule update` once new matches are added.",
            ephemeral=True,
        )

    @schedule_group.command(name="league", description="Add, update, or remove a league in Active or Completed Seasons")
    @app_commands.describe(
        section="Active This Week, Completed Seasons, or Remove",
        name="League name (e.g. PCA, NAPC, NAL League, DPL League)",
        standing_or_result="Standing (e.g. #5) for Active, or finish (e.g. CHAMPIONS / FINALISTS) for Completed",
        prize="Prize pool for Active leagues (e.g. $500)",
        summary="Weekly summary for Active leagues (e.g. 3 of 3 Scheduled (Sat))",
        badge="Emoji badge for Completed Seasons (default 🏆)",
    )
    @app_commands.choices(
        section=[
            app_commands.Choice(name="Active This Week", value="active"),
            app_commands.Choice(name="Completed Seasons", value="completed"),
            app_commands.Choice(name="Remove League", value="remove"),
        ]
    )
    async def schedule_league(
        self,
        interaction: discord.Interaction,
        section: app_commands.Choice[str],
        name: str,
        standing_or_result: Optional[str] = None,
        prize: Optional[str] = None,
        summary: Optional[str] = None,
        badge: Optional[str] = None,
    ):
        cfg = self._guild_cfg(interaction.guild)
        lname = name.strip()

        if section.value == "remove":
            cfg["active_leagues"] = [x for x in cfg.get("active_leagues", []) if x["name"].lower() != lname.lower()]
            cfg["completed_leagues"] = [x for x in cfg.get("completed_leagues", []) if x["name"].lower() != lname.lower()]
            self._save_data()
            await interaction.response.send_message(f"Removed **`{lname}`** from the weekly calendar.", ephemeral=True)
            return

        if section.value == "completed":
            lst = cfg.setdefault("completed_leagues", [])
            existing = next((x for x in lst if x["name"].lower() == lname.lower()), None)
            if existing:
                if standing_or_result:
                    existing["result"] = standing_or_result.strip()
                if badge:
                    existing["badge"] = badge.strip()
            else:
                lst.append(
                    {
                        "name": lname,
                        "badge": (badge or "🏆").strip(),
                        "result": (standing_or_result or "COMPLETED").strip(),
                    }
                )
            self._save_data()
            await interaction.response.send_message(f"Saved **`{lname}`** in Completed Seasons.", ephemeral=True)
            return

        lst = cfg.setdefault("active_leagues", [])
        existing = next((x for x in lst if x["name"].lower() == lname.lower()), None)
        if existing:
            if standing_or_result is not None:
                existing["standing"] = standing_or_result.strip()
            if prize is not None:
                existing["prize"] = prize.strip()
            if summary is not None:
                existing["summary"] = summary.strip()
        else:
            lst.append(
                {
                    "name": lname,
                    "summary": (summary or "Scheduled").strip(),
                    "prize": (prize or "").strip(),
                    "standing": (standing_or_result or "").strip(),
                }
            )
        self._save_data()
        await interaction.response.send_message(f"Saved **`{lname}`** in Active This Week.", ephemeral=True)

    @schedule_group.command(name="add_match", description="Add a scheduled match to a day (auto-converts EST & syncs to that league's board)")
    @app_commands.describe(
        day="Day of the week",
        league="League name (e.g. PCA, NAPC, DPL, NACL Pro, NACL CAS)",
        date_est="Match date in YYYY-MM-DD (e.g. 2027-01-03)",
        time_est="Kickoff time in EST (e.g. 8:00 PM)",
        opponent="Opponent club name",
        home_away="Home, Away, Neutral, or Forfeit (FF)",
        note="Optional tag (e.g. Round 4, Leg 1)",
    )
    @app_commands.choices(
        day=[app_commands.Choice(name=d, value=d) for d in DAY_ORDER],
        home_away=[
            app_commands.Choice(name="Home", value="Home"),
            app_commands.Choice(name="Away", value="Away"),
            app_commands.Choice(name="Neutral", value="Neutral"),
            app_commands.Choice(name="Forfeit (FF)", value="FF"),
        ],
    )
    async def schedule_add_match(
        self,
        interaction: discord.Interaction,
        day: app_commands.Choice[str],
        league: str,
        date_est: str,
        time_est: str,
        opponent: str,
        home_away: app_commands.Choice[str],
        note: Optional[str] = None,
    ):
        ts = _parse_est_timestamp(date_est, time_est)
        if ts is None:
            await interaction.response.send_message(
                "Invalid date/time format. Use `date_est: 2027-01-03` and `time_est: 8:00 PM`.",
                ephemeral=True,
            )
            return

        dt_obj = datetime.fromtimestamp(ts, tz=EST_TZ)
        date_label = dt_obj.strftime("%b %d").replace(" 0", " ").upper()
        time_label = dt_obj.strftime("%I:%M %p EST").lstrip("0")

        cfg = self._guild_cfg(interaction.guild)
        days = cfg.setdefault("days", {})
        entry = days.setdefault(
            day.value,
            {"date_label": date_label, "league": league.strip(), "matches": [], "tbd_text": ""},
        )
        entry["date_label"] = date_label
        if not entry.get("matches"):
            entry["league"] = league.strip()
        entry["tbd_text"] = ""
        entry.setdefault("matches", []).append(
            {
                "time_label": time_label,
                "timestamp": ts,
                "opponent": opponent.strip(),
                "home_away": home_away.value,
                "note": (note or "").strip(),
                "league": league.strip(),
            }
        )
        self._save_data()
        await interaction.response.send_message(
            f"Added **{day.value} ({date_label})** — **{time_label}** vs **{opponent.strip()}** ({home_away.value}) `[{league.strip()}]`. "
            f"Run `/schedule update` to refresh `#match-schedule` and all `#...-fixture` channels.",
            ephemeral=True,
        )

    @schedule_group.command(name="set_tbd", description="Set a TBD/pending fixture block for a matchday")
    @app_commands.describe(
        day="Day of the week",
        league="League name (e.g. NAPC, DPL, NACL)",
        date_est="Match date in YYYY-MM-DD (e.g. 2027-01-03)",
        start_time_est="Start time in EST (e.g. 8:00 PM)",
        label="Start time label (e.g. '8:00 PM EST')",
        details="Details line (e.g. '3 Games — Opponents TBD')",
    )
    @app_commands.choices(day=[app_commands.Choice(name=d, value=d) for d in DAY_ORDER])
    async def schedule_set_tbd(
        self,
        interaction: discord.Interaction,
        day: app_commands.Choice[str],
        league: str,
        date_est: str,
        start_time_est: str,
        label: str = "8:00 PM EST",
        details: str = "3 Games — Opponents TBD",
    ):
        ts = _parse_est_timestamp(date_est, start_time_est)
        date_label = ""
        if ts is not None:
            date_label = datetime.fromtimestamp(ts, tz=EST_TZ).strftime("%b %d").replace(" 0", " ").upper()

        cfg = self._guild_cfg(interaction.guild)
        cfg.setdefault("days", {})[day.value] = {
            "date_label": date_label,
            "league": league.strip(),
            "matches": [],
            "tbd_time_label": label.strip(),
            "tbd_timestamp": ts,
            "tbd_text": details.strip(),
        }
        self._save_data()
        await interaction.response.send_message(
            f"Saved TBD block for **{day.value}** ({league.strip()}). Run `/schedule update` to refresh `#match-schedule` and `#...-fixture`.",
            ephemeral=True,
        )

    @schedule_group.command(name="clear_day", description="Clear all matches/TBD for a specific day or the entire week")
    @app_commands.choices(
        day=[app_commands.Choice(name="ALL DAYS", value="ALL")] + [app_commands.Choice(name=d, value=d) for d in DAY_ORDER]
    )
    async def schedule_clear_day(self, interaction: discord.Interaction, day: app_commands.Choice[str]):
        cfg = self._guild_cfg(interaction.guild)
        if day.value == "ALL":
            cfg["days"] = {}
            self._save_data()
            await interaction.response.send_message("Cleared all matchdays from the weekly calendar. Run `/schedule update` to sync.", ephemeral=True)
        else:
            cfg.setdefault("days", {}).pop(day.value, None)
            self._save_data()
            await interaction.response.send_message(f"Cleared **{day.value}** from the weekly calendar. Run `/schedule update` to sync.", ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(ScheduleCog(bot))
