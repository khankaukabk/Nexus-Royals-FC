import asyncio
import io
import json
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple
from zoneinfo import ZoneInfo

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands, tasks
from discord.http import Route
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ==============================================================================
# CONFIG & CONSTANTS
# ==============================================================================

DATA_FILE = Path("lineups_data.json")
STAFF_FILE = Path("lineups_staff.json")
FONTS_DIR = Path(".fonts")
CLUB_TZ = ZoneInfo("America/New_York")

DEFAULT_FORMATION = "3-5-2"
DEFAULT_TIME = "20:00"  # 8:00 PM EST/EDT
DEFAULT_MATCH_TYPE = "League"
SECTION_DIVIDER = "──────────────────"

MATCH_TYPES = [
    "League",
    "Cup / Tournament",
    "Playoffs",
    "Friendly",
    "Tryout",
]

FONT_URLS = {
    "Roboto-Bold.ttf": "https://github.com/googlefonts/roboto/raw/main/src/hinted/Roboto-Bold.ttf",
    "Roboto-Medium.ttf": "https://github.com/googlefonts/roboto/raw/main/src/hinted/Roboto-Medium.ttf",
}

FORMATIONS: Dict[str, List[Tuple[str, float, float]]] = {
    "3-5-2": [
        ("LS", 0.30, 0.00),
        ("RS", 0.70, 0.00),
        ("CAM", 0.50, 0.24),
        ("LM", 0.01, 0.38),
        ("LDM", 0.31, 0.50),
        ("RDM", 0.69, 0.50),
        ("RM", 0.99, 0.38),
        ("LCB", 0.17, 0.73),
        ("CB", 0.50, 0.74),
        ("RCB", 0.83, 0.73),
        ("GK", 0.50, 1.00),
    ],
    "4-2-3-1": [
        ("ST", 0.50, 0.00),
        ("LAM", 0.12, 0.24),
        ("CAM", 0.50, 0.26),
        ("RAM", 0.88, 0.24),
        ("LDM", 0.31, 0.50),
        ("RDM", 0.69, 0.50),
        ("LB", 0.01, 0.72),
        ("LCB", 0.33, 0.74),
        ("RCB", 0.67, 0.74),
        ("RB", 0.99, 0.72),
        ("GK", 0.50, 1.00),
    ],
    "4-3-3": [
        ("LW", 0.12, 0.06),
        ("ST", 0.50, 0.00),
        ("RW", 0.88, 0.06),
        ("LCM", 0.23, 0.37),
        ("CDM", 0.50, 0.50),
        ("RCM", 0.77, 0.37),
        ("LB", 0.01, 0.72),
        ("LCB", 0.33, 0.74),
        ("RCB", 0.67, 0.74),
        ("RB", 0.99, 0.72),
        ("GK", 0.50, 1.00),
    ],
    "4-1-2-1-2": [
        ("LS", 0.30, 0.00),
        ("RS", 0.70, 0.00),
        ("CAM", 0.50, 0.24),
        ("LM", 0.08, 0.39),
        ("RM", 0.92, 0.39),
        ("CDM", 0.50, 0.51),
        ("LB", 0.01, 0.72),
        ("LCB", 0.33, 0.74),
        ("RCB", 0.67, 0.74),
        ("RB", 0.99, 0.72),
        ("GK", 0.50, 1.00),
    ],
    "4-4-2": [
        ("LS", 0.30, 0.02),
        ("RS", 0.70, 0.02),
        ("LM", 0.01, 0.38),
        ("LCM", 0.33, 0.46),
        ("RCM", 0.67, 0.46),
        ("RM", 0.99, 0.38),
        ("LB", 0.01, 0.72),
        ("LCB", 0.33, 0.74),
        ("RCB", 0.67, 0.74),
        ("RB", 0.99, 0.72),
        ("GK", 0.50, 1.00),
    ],
    "3-4-1-2": [
        ("LS", 0.30, 0.00),
        ("RS", 0.70, 0.00),
        ("CAM", 0.50, 0.24),
        ("LM", 0.01, 0.42),
        ("LCM", 0.33, 0.50),
        ("RCM", 0.67, 0.50),
        ("RM", 0.99, 0.42),
        ("LCB", 0.17, 0.73),
        ("CB", 0.50, 0.74),
        ("RCB", 0.83, 0.73),
        ("GK", 0.50, 1.00),
    ],
    "5-3-2": [
        ("LS", 0.30, 0.01),
        ("RS", 0.70, 0.01),
        ("LCM", 0.19, 0.38),
        ("CM", 0.50, 0.45),
        ("RCM", 0.81, 0.38),
        ("LWB", 0.01, 0.60),
        ("LCB", 0.23, 0.74),
        ("CB", 0.50, 0.75),
        ("RCB", 0.77, 0.74),
        ("RWB", 0.99, 0.60),
        ("GK", 0.50, 1.00),
    ],
}

SELECTION_ORDER: Dict[str, List[str]] = {
    "3-5-2": ["GK", "LCB", "CB", "RCB", "LM", "LDM", "CAM", "RDM", "RM", "LS", "RS"],
    "4-2-3-1": ["GK", "LB", "LCB", "RCB", "RB", "LDM", "RDM", "LAM", "CAM", "RAM", "ST"],
    "4-3-3": ["GK", "LB", "LCB", "RCB", "RB", "CDM", "LCM", "RCM", "LW", "ST", "RW"],
    "4-1-2-1-2": ["GK", "LB", "LCB", "RCB", "RB", "CDM", "LM", "RM", "CAM", "LS", "RS"],
    "4-4-2": ["GK", "LB", "LCB", "RCB", "RB", "LM", "LCM", "RCM", "RM", "LS", "RS"],
    "3-4-1-2": ["GK", "LCB", "CB", "RCB", "LM", "LCM", "RCM", "RM", "CAM", "LS", "RS"],
    "5-3-2": ["GK", "LWB", "LCB", "CB", "RCB", "RWB", "LCM", "CM", "RCM", "LS", "RS"],
}

GOLD = (212, 175, 55)
GOLD_LIGHT = (248, 222, 132)
OBSIDIAN = (11, 14, 19)
TURF_DARK = (17, 88, 49)
TURF_LIGHT = (23, 106, 60)
LINE_WHITE = (242, 252, 245, 215)

STATUS_COLORS = {
    "pending": (218, 178, 52),
    "checked_in": (34, 204, 98),
    "sub_out": (242, 70, 70),
}

PILL_BG = {
    "pending": (13, 16, 22, 246),
    "checked_in": (8, 26, 17, 246),
    "sub_out": (30, 12, 14, 246),
}

POS_TEXT_COLOR = {
    "pending": (248, 220, 125, 255),
    "checked_in": (86, 236, 142, 255),
    "sub_out": (255, 166, 166, 255),
}

_SHORT_AVAIL_TIMES = {
    "20:00-21:00": "8–9 PM",
    "20:00-21:30": "8–9:30 PM",
    "20:00-22:00": "8–10 PM",
    "20:30-23:00": "8:30–11 PM",
    "21:00-23:00": "9–11 PM",
    "21:30-23:00": "9:30–11 PM",
    "22:00-23:00": "10–11 PM",
    "21:30+": "9:30 PM+",
    "sub_only": "Sub Only",
}


# ==============================================================================
# HELPERS: EST DATES/TIMES, SUB FORMATTING, MODAL PARSING & FONTS
# ==============================================================================

def get_ordered_positions(formation: str) -> List[str]:
    return SELECTION_ORDER.get(
        formation,
        [p[0] for p in reversed(FORMATIONS.get(formation, FORMATIONS[DEFAULT_FORMATION]))],
    )


def format_sub_entry(uid: int, sub_positions: Dict[str, List[str]], bullet: bool = True) -> str:
    prefix = "• " if bullet else ""
    pos_list = sub_positions.get(str(uid), [])
    if "ANY" in pos_list:
        return f"{prefix}<@{uid}> (`Any Position`)"
    if pos_list:
        return f"{prefix}<@{uid}> (`{', '.join(pos_list)}`)"
    return f"{prefix}<@{uid}>"


def build_day_option_dicts(selected_date: Optional[str] = None) -> List[dict]:
    now = datetime.now(CLUB_TZ)
    options: List[dict] = []
    seen: Set[str] = set()
    for offset in range(14):
        dt = now + timedelta(days=offset)
        val = dt.strftime("%Y-%m-%d")
        seen.add(val)
        weekday = dt.strftime("%A")
        short_date = dt.strftime("%b %d")
        if offset == 0:
            label = f"Today ({weekday}) — {short_date}"
        elif offset == 1:
            label = f"Tomorrow ({weekday}) — {short_date}"
        else:
            label = f"{weekday} — {short_date}"
        is_def = (val == selected_date) if selected_date else (offset == 0)
        options.append({"label": label, "value": val, "default": is_def})

    if selected_date and selected_date not in seen:
        try:
            dt = datetime.strptime(selected_date, "%Y-%m-%d").replace(tzinfo=CLUB_TZ)
            label = f"{dt.strftime('%A')} — {dt.strftime('%b %d')}"
            for opt in options:
                opt["default"] = False
            options = [{"label": label, "value": selected_date, "default": True}] + options[:13]
        except Exception:
            pass
    return options


def build_time_option_dicts(selected_time: str = DEFAULT_TIME) -> List[dict]:
    options: List[dict] = []
    for hour in range(12, 24):
        for minute in (0, 30):
            val = f"{hour:02d}:{minute:02d}"
            display_hour = hour - 12 if hour > 12 else 12
            label = f"{display_hour}:{minute:02d} PM EST"
            options.append({"label": label, "value": val, "default": (val == selected_time)})
    return options


def combine_to_timestamp(date_str: str, time_str: str) -> int:
    dt = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M").replace(tzinfo=CLUB_TZ)
    return int(dt.timestamp())


def extract_modal_values(components: list) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for item in components or []:
        if not isinstance(item, dict):
            continue
        inner = item.get("component")
        if isinstance(inner, dict):
            cid = inner.get("custom_id")
            if cid:
                if "value" in inner and inner["value"] is not None:
                    out[cid] = str(inner["value"])
                elif "values" in inner and inner["values"]:
                    out[cid] = str(inner["values"][0])
        if isinstance(item.get("components"), list):
            out.update(extract_modal_values(item["components"]))
        cid = item.get("custom_id")
        if cid:
            if "value" in item and item["value"] is not None:
                out[cid] = str(item["value"])
            elif "values" in item and item["values"]:
                out[cid] = str(item["values"][0])
    return out


def get_day_availability_breakdown(
    guild_id: int,
    kickoff_ts: int,
) -> Tuple[str, List[Tuple[int, str]], List[Tuple[int, str]], List[str]]:
    dt = datetime.fromtimestamp(kickoff_ts, tz=CLUB_TZ)
    day_iso = dt.strftime("%Y-%m-%d")
    day_label = dt.strftime("%a, %b %d")
    avail_path = Path("availability_data.json")
    if not avail_path.exists():
        return day_label, [], [], []
    try:
        raw = json.loads(avail_path.read_text(encoding="utf-8"))
    except Exception:
        return day_label, [], [], []

    avail_found: Dict[int, str] = {}
    late_found: Dict[int, str] = {}
    unavail_found: Set[str] = set()
    for week in raw.get("weeks", {}).values():
        if int(week.get("guild_id", 0)) != int(guild_id):
            continue
        week_isos = [
            (datetime.strptime(week["week_start"], "%Y-%m-%d") + timedelta(days=i)).strftime("%Y-%m-%d")
            for i in range(7)
        ]
        if day_iso not in week_isos:
            continue
        for uid_str, resp in week.get("responses", {}).items():
            if resp.get("unavailable"):
                unavail_found.add(resp.get("name", "Player"))
            elif day_iso in resp.get("days", []):
                avail_found[int(uid_str)] = resp.get("name", "Player")
            elif day_iso in resp.get("late_days", []):
                tcode = resp.get("late_times", {}).get(day_iso, "21:30+")
                tshort = _SHORT_AVAIL_TIMES.get(tcode, "9:30 PM+")
                late_found[int(uid_str)] = f"{resp.get('name', 'Player')} ({tshort})"

    ordered_full = sorted(avail_found.items(), key=lambda x: x[1].lower())
    ordered_late = sorted(late_found.items(), key=lambda x: x[1].lower())
    return day_label, ordered_full, ordered_late, sorted(unavail_found, key=lambda s: s.lower())


def format_dm_report(sent_entries: List[Tuple[str, int]], failed_uids: List[int], prefix: str = "Check-in DMs") -> str:
    lines: List[str] = []
    if sent_entries:
        formatted = ", ".join(
            f"**{pos}** <@{uid}>" if pos != "SUB" else f"<@{uid}> (Sub)"
            for pos, uid in sent_entries
        )
        lines.append(f"{prefix} sent (**{len(sent_entries)}**): {formatted}")
    if failed_uids:
        failed_txt = ", ".join(f"<@{uid}>" for uid in failed_uids)
        lines.append(f"Could not DM (DMs disabled): {failed_txt}")
    return "\n".join(lines)


async def ensure_fonts() -> None:
    FONTS_DIR.mkdir(exist_ok=True)
    missing = [name for name in FONT_URLS if not (FONTS_DIR / name).exists()]
    if not missing:
        return
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
            for name in missing:
                async with session.get(FONT_URLS[name]) as resp:
                    if resp.status == 200:
                        (FONTS_DIR / name).write_bytes(await resp.read())
    except Exception:
        pass


def load_font(bold: bool, size: int) -> ImageFont.FreeTypeFont:
    candidates = [
        FONTS_DIR / ("Roboto-Bold.ttf" if bold else "Roboto-Medium.ttf"),
        Path("/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf"),
    ]
    for path in candidates:
        if path.exists():
            try:
                return ImageFont.truetype(str(path), size)
            except Exception:
                continue
    return ImageFont.load_default()


# ==============================================================================
# MOBILE & PC MAX-CLARITY STADIUM PITCH RENDERER (1260x1240 — 144px AVATARS)
# ==============================================================================

def _truncate_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: int) -> str:
    if draw.textbbox((0, 0), text, font=font)[2] <= max_w:
        return text
    while len(text) > 2 and draw.textbbox((0, 0), text + "…", font=font)[2] > max_w:
        text = text[:-1]
    return text + "…"


def _make_circular_avatar(avatar_bytes: Optional[bytes], size: int, initials: str) -> Image.Image:
    ss = 3
    big = size * ss
    mask = Image.new("L", (big, big), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.ellipse((0, 0, big - 1, big - 1), fill=255)

    src = None
    if avatar_bytes:
        try:
            src = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA")
            w, h = src.size
            side = min(w, h)
            src = src.crop(((w - side) // 2, (h - side) // 2, (w + side) // 2, (h + side) // 2))
            src = src.resize((big, big), Image.Resampling.LANCZOS)
        except Exception:
            src = None

    if src is None:
        src = Image.new("RGBA", (big, big), (24, 30, 40, 255))
        sdraw = ImageDraw.Draw(src)
        fnt = load_font(True, int(big * 0.36))
        bbox = sdraw.textbbox((0, 0), initials, font=fnt)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        sdraw.text(((big - tw) // 2, (big - th) // 2 - bbox[1]), initials, font=fnt, fill=GOLD_LIGHT)

    out = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    out.paste(src, (0, 0), mask)
    return out.resize((size, size), Image.Resampling.LANCZOS)


def _draw_status_badge(draw: ImageDraw.ImageDraw, bx: int, by: int, status: str) -> None:
    r = 19
    color = STATUS_COLORS.get(status, STATUS_COLORS["pending"])
    draw.ellipse((bx - r - 3, by - r - 3, bx + r + 3, by + r + 3), fill=(*OBSIDIAN, 255))
    draw.ellipse((bx - r, by - r, bx + r, by + r), fill=(*color, 255))

    if status == "checked_in":
        draw.line([(bx - 8, by + 1), (bx - 2, by + 7), (bx + 9, by - 6)], fill=(255, 255, 255, 255), width=4)
    elif status == "sub_out":
        draw.line([(bx, by - 8), (bx, by + 2)], fill=(255, 255, 255, 255), width=4)
        draw.ellipse((bx - 2, by + 6, bx + 2, by + 10), fill=(255, 255, 255, 255))
    else:
        draw.ellipse((bx - 5, by - 5, bx + 5, by + 5), fill=(*OBSIDIAN, 235))


def render_pitch_sync(
    formation: str,
    slots: Dict[str, dict],
    avatars: Dict[int, Optional[bytes]],
) -> bytes:
    W, H = 1260, 1240
    MARGIN = 12

    img = Image.new("RGBA", (W, H), (*TURF_DARK, 255))
    draw = ImageDraw.Draw(img, "RGBA")

    stripe_count = 12
    stripe_h = H / stripe_count
    for i in range(stripe_count):
        y0 = int(i * stripe_h)
        y1 = int((i + 1) * stripe_h) + 1
        color = TURF_DARK if i % 2 == 0 else TURF_LIGHT
        draw.rectangle((0, y0, W, y1), fill=(*color, 255))

    S = 2
    lines_layer = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    ld = ImageDraw.Draw(lines_layer, "RGBA")

    px0 = MARGIN * S
    py0 = MARGIN * S
    px1 = (W - MARGIN) * S
    py1 = (H - MARGIN) * S
    pw = px1 - px0
    ph = py1 - py0
    cx = (px0 + px1) // 2
    cy = (py0 + py1) // 2
    lw = 4 * S

    ld.rectangle((px0, py0, px1, py1), outline=LINE_WHITE, width=lw)
    ld.line((px0, cy, px1, cy), fill=LINE_WHITE, width=lw)

    cr = int(pw * 0.138)
    ld.ellipse((cx - cr, cy - cr, cx + cr, cy + cr), outline=LINE_WHITE, width=lw)
    cr_gold = cr - 12 * S
    ld.ellipse((cx - cr_gold, cy - cr_gold, cx + cr_gold, cy + cr_gold), outline=(*GOLD, 85), width=2 * S)
    ld.ellipse((cx - 6 * S, cy - 6 * S, cx + 6 * S, cy + 6 * S), fill=LINE_WHITE)

    pen_w = int(pw * 0.54)
    pen_h = int(ph * 0.148)
    six_w = int(pw * 0.26)
    six_h = int(ph * 0.056)
    arc_r = int(pw * 0.105)

    ld.rectangle((cx - pen_w // 2, py0, cx + pen_w // 2, py0 + pen_h), outline=LINE_WHITE, width=lw)
    ld.rectangle((cx - six_w // 2, py0, cx + six_w // 2, py0 + six_h), outline=LINE_WHITE, width=lw)
    spot_top = py0 + int(ph * 0.106)
    ld.ellipse((cx - 5 * S, spot_top - 5 * S, cx + 5 * S, spot_top + 5 * S), fill=LINE_WHITE)
    ld.arc((cx - arc_r, spot_top - arc_r, cx + arc_r, spot_top + arc_r), start=36, end=144, fill=LINE_WHITE, width=lw)

    ld.rectangle((cx - pen_w // 2, py1 - pen_h, cx + pen_w // 2, py1), outline=LINE_WHITE, width=lw)
    ld.rectangle((cx - six_w // 2, py1 - six_h, cx + six_w // 2, py1), outline=LINE_WHITE, width=lw)
    spot_bot = py1 - int(ph * 0.106)
    ld.ellipse((cx - 5 * S, spot_bot - 5 * S, cx + 5 * S, spot_bot + 5 * S), fill=LINE_WHITE)
    ld.arc((cx - arc_r, spot_bot - arc_r, cx + arc_r, spot_bot + arc_r), start=216, end=324, fill=LINE_WHITE, width=lw)

    ca = 28 * S
    ld.arc((px0 - ca, py0 - ca, px0 + ca, py0 + ca), start=0, end=90, fill=LINE_WHITE, width=lw)
    ld.arc((px1 - ca, py0 - ca, px1 + ca, py0 + ca), start=90, end=180, fill=LINE_WHITE, width=lw)
    ld.arc((px0 - ca, py1 - ca, px0 + ca, py1 + ca), start=270, end=360, fill=LINE_WHITE, width=lw)
    ld.arc((px1 - ca, py1 - ca, px1 + ca, py1 + ca), start=180, end=270, fill=LINE_WHITE, width=lw)

    img = Image.alpha_composite(img, lines_layer.resize((W, H), Image.Resampling.LANCZOS))
    draw = ImageDraw.Draw(img, "RGBA")

    f_name = load_font(True, 26)
    f_pos = load_font(True, 19)
    f_blank = load_font(True, 30)

    coords = FORMATIONS.get(formation, FORMATIONS[DEFAULT_FORMATION])
    area_x0 = 128
    area_w = W - 256
    area_y0 = 102
    area_h = 984

    AVATAR_SIZE = 144
    RING_PAD = 7

    shadow_size = AVATAR_SIZE + 50
    base_shadow = Image.new("RGBA", (shadow_size, shadow_size), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(base_shadow, "RGBA")
    sdraw.ellipse((14, 18, shadow_size - 14, shadow_size - 10), fill=(0, 0, 0, 180))
    base_shadow = base_shadow.filter(ImageFilter.GaussianBlur(8))

    for pos, nx, ny in coords:
        cx_p = int(area_x0 + nx * area_w)
        cy_p = int(area_y0 + ny * area_h)
        slot = slots.get(pos)

        if not slot or not slot.get("user_id"):
            r = 60
            draw.ellipse(
                (cx_p - r, cy_p - r, cx_p + r, cy_p + r),
                fill=(10, 20, 15, 175),
                outline=(255, 255, 255, 155),
                width=3,
            )
            bb = draw.textbbox((0, 0), pos, font=f_blank)
            tw, th = bb[2] - bb[0], bb[3] - bb[1]
            draw.text((cx_p - tw // 2, cy_p - th // 2 - bb[1]), pos, font=f_blank, fill=(238, 248, 241, 240))
            continue

        uid = int(slot["user_id"])
        name = slot.get("name", "Player")
        status = slot.get("status", "pending")
        ring_color = STATUS_COLORS.get(status, STATUS_COLORS["pending"])

        img.alpha_composite(base_shadow, (cx_p - shadow_size // 2, cy_p - shadow_size // 2))
        draw = ImageDraw.Draw(img, "RGBA")

        rr = AVATAR_SIZE // 2 + RING_PAD
        draw.ellipse((cx_p - rr - 3, cy_p - rr - 3, cx_p + rr + 3, cy_p + rr + 3), fill=(*OBSIDIAN, 240))
        draw.ellipse((cx_p - rr, cy_p - rr, cx_p + rr, cy_p + rr), fill=(*ring_color, 255))

        initials = "".join(part[0] for part in name.split()[:2]).upper() or "NR"
        av_img = _make_circular_avatar(avatars.get(uid), AVATAR_SIZE, initials)
        img.alpha_composite(av_img, (cx_p - AVATAR_SIZE // 2, cy_p - AVATAR_SIZE // 2))
        draw = ImageDraw.Draw(img, "RGBA")

        _draw_status_badge(draw, cx_p + 53, cy_p + 53, status)

        display_name = _truncate_text(draw, name, f_name, 192)
        sub_label = f"{pos} • SUB OUT" if status == "sub_out" else pos
        sub_color = POS_TEXT_COLOR.get(status, POS_TEXT_COLOR["pending"])
        pill_fill = PILL_BG.get(status, PILL_BG["pending"])

        nb = draw.textbbox((0, 0), display_name, font=f_name)
        sb = draw.textbbox((0, 0), sub_label, font=f_pos)
        pill_w = min(220, max(max(nb[2] - nb[0], sb[2] - sb[0]) + 28, 128))
        pill_h = 58
        px = max(MARGIN + 10, min(W - MARGIN - 10 - pill_w, cx_p - pill_w // 2))
        pill_cx = px + pill_w // 2
        py = cy_p + AVATAR_SIZE // 2 + 6

        draw.rounded_rectangle(
            (px, py, px + pill_w, py + pill_h),
            radius=14,
            fill=pill_fill,
            outline=(*ring_color, 225),
            width=2,
        )
        draw.text((pill_cx - (nb[2] - nb[0]) // 2, py + 6 - nb[1]), display_name, font=f_name, fill=(252, 253, 255, 255))
        draw.text((pill_cx - (sb[2] - sb[0]) // 2, py + 34 - sb[1]), sub_label, font=f_pos, fill=sub_color)

    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG", compress_level=6)
    return buf.getvalue()


# ==============================================================================
# PUBLIC TEAM SHEET VIEW, MULTI-POSITION SUB PICKER & DM VIEW
# ==============================================================================

class SubPositionPickerView(discord.ui.View):
    def __init__(self, cog: "LineupsCog", lineup_id: str, user_id: int):
        super().__init__(timeout=300)
        self.cog = cog
        self.lineup_id = lineup_id
        self.user_id = user_id

        data = self.cog.lineups[lineup_id]
        self.formation = data.get("formation", DEFAULT_FORMATION)
        self.ordered_positions = get_ordered_positions(self.formation)
        self.is_already_sub = user_id in data.get("sub_in", [])
        self.existing_pos: List[str] = list(data.get("sub_positions", {}).get(str(user_id), []))
        self._build_items()

    def build_prompt(self) -> str:
        data = self.cog.lineups.get(self.lineup_id, {})
        title = data.get("title", "Match")
        if self.is_already_sub:
            if "ANY" in self.existing_pos:
                cur = "Any Position"
            elif self.existing_pos:
                cur = ", ".join(self.existing_pos)
            else:
                cur = "No specific position selected yet"
            return (
                f"**Ready to Sub · {title}**\n"
                f"Currently listed for: **{cur}**\n"
                "Select one or more positions below to update, or tap **Remove Me** to leave the sub list."
            )
        return (
            f"**Ready to Sub · {title}**\n"
            "Select all positions you can cover from the dropdown below:"
        )

    def _build_items(self) -> None:
        self.clear_items()
        existing_set = set(self.existing_pos)

        opts: List[discord.SelectOption] = [
            discord.SelectOption(
                label="Any Position",
                value="ANY",
                description="Happy to fill in anywhere needed",
                default=("ANY" in existing_set),
            )
        ]
        for pos in self.ordered_positions:
            opts.append(
                discord.SelectOption(
                    label=pos,
                    value=pos,
                    default=(pos in existing_set),
                )
            )

        sel = discord.ui.Select(
            placeholder="Choose position(s) to sub in...",
            min_values=1,
            max_values=len(opts),
            options=opts,
            row=0,
        )
        sel.callback = self._on_select_positions
        self.add_item(sel)

        if self.is_already_sub:
            btn_rem = discord.ui.Button(
                label="Remove Me",
                style=discord.ButtonStyle.danger,
                row=1,
            )
            btn_rem.callback = self._on_remove_sub
            self.add_item(btn_rem)

    async def _on_select_positions(self, interaction: discord.Interaction):
        data = self.cog.lineups.get(self.lineup_id)
        if not data or data.get("locked"):
            await interaction.response.edit_message(
                content="This team sheet is locked or no longer active.",
                view=None,
            )
            return

        starter_pos = next(
            (pos for pos, s in data["slots"].items() if s and int(s["user_id"]) == self.user_id),
            None,
        )
        if starter_pos:
            await interaction.response.edit_message(
                content=f"You are starting at **{starter_pos}**. Use **Check In** or **Sub Out** instead.",
                view=None,
            )
            return

        chosen = list(interaction.data.get("values", []))

        if "ANY" in chosen and len(chosen) > 1:
            if "ANY" in self.existing_pos:
                chosen = [p for p in chosen if p != "ANY"]
            else:
                chosen = ["ANY"]

        if "ANY" in chosen:
            final_positions = ["ANY"]
            display_str = "Any Position"
        else:
            chosen_set = set(chosen)
            final_positions = [p for p in self.ordered_positions if p in chosen_set] or chosen
            display_str = ", ".join(final_positions)

        sub_in_list: List[int] = data.setdefault("sub_in", [])
        if self.user_id not in sub_in_list:
            sub_in_list.append(self.user_id)
        data.setdefault("sub_positions", {})[str(self.user_id)] = final_positions

        self.cog.save_data()
        await interaction.response.edit_message(
            content=f"Saved! Listed under **Ready to Sub** for **{display_str}**.",
            view=None,
        )
        self.cog.schedule_channel_refresh(self.lineup_id)

    async def _on_remove_sub(self, interaction: discord.Interaction):
        data = self.cog.lineups.get(self.lineup_id)
        if not data or data.get("locked"):
            await interaction.response.edit_message(
                content="This team sheet is locked or no longer active.",
                view=None,
            )
            return

        if self.user_id in data.get("sub_in", []):
            data["sub_in"].remove(self.user_id)
        data.get("sub_positions", {}).pop(str(self.user_id), None)

        self.cog.save_data()
        await interaction.response.edit_message(
            content="Removed from **Ready to Sub**.",
            view=None,
        )
        self.cog.schedule_channel_refresh(self.lineup_id)


class LineupPublicView(discord.ui.View):
    def __init__(self, cog: "LineupsCog", locked: bool = False):
        super().__init__(timeout=None)
        self.cog = cog
        if locked:
            for item in self.children:
                if isinstance(item, discord.ui.Button):
                    item.disabled = True

    @discord.ui.button(label="Check In", style=discord.ButtonStyle.success, custom_id="nrfc_lineup:checkin")
    async def check_in_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.cog.handle_public_action(interaction, "check_in")

    @discord.ui.button(label="Sub Out", style=discord.ButtonStyle.danger, custom_id="nrfc_lineup:subout")
    async def sub_out_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.cog.handle_public_action(interaction, "sub_out")

    @discord.ui.button(label="Ready to Sub", style=discord.ButtonStyle.primary, custom_id="nrfc_lineup:subin")
    async def sub_in_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.cog.handle_public_action(interaction, "sub_in")


def build_dm_action_view(
    lineup_id: str,
    jump_url: Optional[str],
    include_actions: bool = True,
    locked: bool = False,
) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    if include_actions:
        view.add_item(
            discord.ui.Button(
                label="Check In",
                style=discord.ButtonStyle.success,
                custom_id=f"nrfc_dm:check_in:{lineup_id}",
                disabled=locked,
            )
        )
        view.add_item(
            discord.ui.Button(
                label="Sub Out",
                style=discord.ButtonStyle.danger,
                custom_id=f"nrfc_dm:sub_out:{lineup_id}",
                disabled=locked,
            )
        )
    if jump_url:
        view.add_item(
            discord.ui.Button(
                label="Team Sheet",
                style=discord.ButtonStyle.link,
                url=jump_url,
            )
        )
    return view


# ==============================================================================
# SQUAD BUILDER (STAFF EPHEMERAL PANEL)
# ==============================================================================

class LineupBuilderView(discord.ui.View):
    def __init__(self, cog: "LineupsCog", lineup_id: str, selected_pos: Optional[str] = None):
        super().__init__(timeout=900)
        self.cog = cog
        self.lineup_id = lineup_id
        data = self.cog.lineups[lineup_id]
        positions = [p[0] for p in FORMATIONS[data["formation"]]]
        if selected_pos in positions:
            self.selected_pos = selected_pos
        else:
            self.selected_pos = next((p for p in positions if not data["slots"].get(p)), positions[0])
        self._build_items()

    def build_header_and_embed(self) -> Tuple[str, discord.Embed]:
        data = self.cog.lineups[self.lineup_id]
        positions = [p[0] for p in FORMATIONS[data["formation"]]]
        filled = sum(1 for p in positions if data["slots"].get(p))
        posted = data.get("messages", [])
        channels_txt = ", ".join(f"<#{m['channel_id']}>" for m in posted) if posted else "Draft (not posted yet)"

        header = (
            f"## {data['title']}\n"
            f"<t:{data['kickoff_ts']}:F> (<t:{data['kickoff_ts']}:R>)\n"
            f"Formation: **{data['formation']}**  ·  **{data.get('match_type', DEFAULT_MATCH_TYPE)}**"
        )

        day_label, avail_list, late_list, _ = get_day_availability_breakdown(data["guild_id"], data["kickoff_ts"])
        picked_uids = {int(s["user_id"]) for s in data["slots"].values() if s and s.get("user_id")}
        if avail_list or late_list:
            parts = []
            if avail_list:
                avail_names = [f"~~{nm}~~" if uid in picked_uids else nm for uid, nm in avail_list]
                parts.append(f"**Available {day_label} ({len(avail_list)}):** " + ", ".join(avail_names))
            if late_list:
                late_names = [f"~~{nm}~~" if uid in picked_uids else nm for uid, nm in late_list]
                parts.append("**Partial / Late:** " + ", ".join(late_names))
            avail_line = "\n" + "  ·  ".join(parts)
        else:
            avail_line = f"\n**Available {day_label}:** *No schedule responses yet*"

        embed = discord.Embed(
            description=(
                f"**Squad Builder**  ·  **XI:** `{filled}/11`\n"
                f"**Posted In:** {channels_txt}\n"
                f"**Editing Slot:** `{self.selected_pos}` *(auto-advances as you pick)*"
                f"{avail_line}"
            ),
            color=0xD4AF37,
        )
        return header, embed

    def _build_items(self) -> None:
        self.clear_items()
        data = self.cog.lineups[self.lineup_id]
        positions = [p[0] for p in FORMATIONS[data["formation"]]]
        filled = sum(1 for p in positions if data["slots"].get(p))

        pos_opts = []
        for p in positions:
            slot = data["slots"].get(p)
            if slot:
                tag = {"checked_in": "Checked In", "sub_out": "Sub Out"}.get(slot.get("status"), "Pending")
                label = f"{p} — {slot['name']} ({tag})"[:100]
            else:
                label = f"{p} — Open"
            pos_opts.append(discord.SelectOption(label=label, value=p, default=(p == self.selected_pos)))

        pos_sel = discord.ui.Select(placeholder="Select Position Slot", options=pos_opts, row=0)
        pos_sel.callback = self._on_pos
        self.add_item(pos_sel)

        user_sel = discord.ui.UserSelect(
            placeholder=f"Assign Player to {self.selected_pos}...",
            min_values=1,
            max_values=1,
            row=1,
        )
        user_sel.callback = self._on_assign_user
        self.add_item(user_sel)

        ch_sel = discord.ui.ChannelSelect(
            placeholder="Post to Multiple Channels (Auto-DMs Squad)...",
            channel_types=[discord.ChannelType.text, discord.ChannelType.news],
            min_values=1,
            max_values=10,
            row=2,
        )
        ch_sel.callback = self._on_post_channels
        self.add_item(ch_sel)

        btn_post_here = discord.ui.Button(label="Post Here", style=discord.ButtonStyle.primary, row=3)
        btn_post_here.callback = self._on_post_here
        self.add_item(btn_post_here)

        btn_dm = discord.ui.Button(label="DM Squad", style=discord.ButtonStyle.success, row=3)
        btn_dm.callback = self._on_dm_squad
        self.add_item(btn_dm)

        btn_edit = discord.ui.Button(label="Edit", style=discord.ButtonStyle.secondary, row=3)
        btn_edit.callback = self._on_edit_details
        self.add_item(btn_edit)

        btn_avail = discord.ui.Button(label="Available", style=discord.ButtonStyle.secondary, row=3)
        btn_avail.callback = self._on_quick_avail
        self.add_item(btn_avail)

        btn_remove = discord.ui.Button(label=f"Clear {self.selected_pos}", style=discord.ButtonStyle.danger, row=4)
        btn_remove.callback = self._on_remove
        self.add_item(btn_remove)

        if filled == 0:
            btn_load = discord.ui.Button(label="Load Last XI", style=discord.ButtonStyle.primary, row=4)
            btn_load.callback = self._on_load_last_xi
            self.add_item(btn_load)
        else:
            btn_clear = discord.ui.Button(label="Clear XI", style=discord.ButtonStyle.secondary, row=4)
            btn_clear.callback = self._on_clear_all
            self.add_item(btn_clear)

        btn_done = discord.ui.Button(label="Done", style=discord.ButtonStyle.secondary, row=4)
        btn_done.callback = self._on_done
        self.add_item(btn_done)

    def _advance_to_next_open(self) -> None:
        data = self.cog.lineups[self.lineup_id]
        positions = [p[0] for p in FORMATIONS[data["formation"]]]
        for p in positions:
            if not data["slots"].get(p):
                self.selected_pos = p
                return

    async def _refresh_builder(self, interaction: discord.Interaction, regenerate_img: bool = True):
        self._build_items()
        header, embed = self.build_header_and_embed()
        if regenerate_img:
            png_bytes = await self.cog.render_lineup_png(self.lineup_id)
            file = discord.File(io.BytesIO(png_bytes), filename="lineup.png")
            await interaction.edit_original_response(content=header, embed=embed, attachments=[file], view=self)
        else:
            await interaction.response.edit_message(content=header, embed=embed, view=self)

    async def _on_pos(self, interaction: discord.Interaction):
        self.selected_pos = interaction.data["values"][0]
        await self._refresh_builder(interaction, regenerate_img=False)

    async def _on_assign_user(self, interaction: discord.Interaction):
        await interaction.response.defer()
        assigned_pos = self.selected_pos
        uid = int(interaction.data["values"][0])
        member = interaction.guild.get_member(uid) or await self.cog.bot.fetch_user(uid)
        display_name = member.display_name if isinstance(member, discord.Member) else member.name

        data = self.cog.lineups[self.lineup_id]
        notified = data.setdefault("notified_uids", [])
        is_live = bool(data.get("messages"))

        prev_slot = data["slots"].get(assigned_pos)
        replaced_uid = None
        replaced_status = "pending"
        if prev_slot and int(prev_slot["user_id"]) != uid:
            replaced_uid = int(prev_slot["user_id"])
            replaced_status = prev_slot.get("status", "pending")

        existing_status = "pending"
        for pos_key, slot in list(data["slots"].items()):
            if slot and int(slot["user_id"]) == uid:
                existing_status = slot.get("status", "pending")
                del data["slots"][pos_key]

        if uid in data["sub_in"]:
            data["sub_in"].remove(uid)
        data.get("sub_positions", {}).pop(str(uid), None)

        data["slots"][assigned_pos] = {
            "user_id": uid,
            "name": display_name,
            "status": existing_status,
        }
        self.cog.save_data()
        self._advance_to_next_open()
        await self.cog.refresh_all_channel_messages(self.lineup_id)
        await self._refresh_builder(interaction, regenerate_img=True)

        notes: List[str] = []
        if is_live and uid not in notified:
            sent_entries, failed_uids = await self.cog.send_squad_dms(
                self.lineup_id,
                mode="callup",
                only_unnotified=True,
            )
            dm_txt = format_dm_report(sent_entries, failed_uids, prefix="Call-up DM")
            if dm_txt:
                notes.append(dm_txt)

        if is_live and replaced_uid and replaced_uid in notified:
            self.cog.schedule_removal_dms(
                self.lineup_id,
                [(replaced_uid, assigned_pos, replaced_status)],
                interaction=interaction,
            )
            notes.append(
                f"Rotation update DM queued for <@{replaced_uid}> (`{assigned_pos}`) in 20s *(cancels if reassigned)*."
            )

        if notes:
            await interaction.followup.send("\n".join(notes), ephemeral=True)

    async def _on_load_last_xi(self, interaction: discord.Interaction):
        await interaction.response.defer()
        count = self.cog.clone_previous_xi(self.lineup_id)
        if count == 0:
            await interaction.followup.send("No previous lineup with players was found to copy.", ephemeral=True)
            return
        self._advance_to_next_open()
        await self.cog.refresh_all_channel_messages(self.lineup_id)
        await self._refresh_builder(interaction, regenerate_img=True)
        await interaction.followup.send(f"Loaded **{count}** player(s) from your previous lineup.", ephemeral=True)

    async def _on_post_channels(self, interaction: discord.Interaction):
        await interaction.response.defer()
        channel_ids = [int(cid) for cid in interaction.data["values"]]
        posted_now, skipped = await self.cog.post_to_channels(self.lineup_id, channel_ids)

        sent_entries, failed_uids = await self.cog.send_squad_dms(
            self.lineup_id,
            mode="callup",
            only_unnotified=True,
        )
        await self._refresh_builder(interaction, regenerate_img=True)

        notes: List[str] = []
        if posted_now:
            notes.append("Posted team sheet to: " + ", ".join(f"<#{cid}>" for cid in posted_now))
        if skipped:
            notes.append("Already posted / skipped: " + ", ".join(f"<#{cid}>" for cid in skipped))

        dm_txt = format_dm_report(sent_entries, failed_uids, prefix="Check-in DMs")
        if dm_txt:
            notes.append(dm_txt)
        else:
            assigned_count = len(self.cog.lineups[self.lineup_id]["slots"])
            if assigned_count == 0:
                notes.append("No player DMs sent yet (no starters assigned).")
            else:
                notes.append("No new player DMs sent (all assigned starters were already notified).")

        await interaction.followup.send("\n".join(notes), ephemeral=True)

    async def _on_post_here(self, interaction: discord.Interaction):
        await interaction.response.defer()
        if not interaction.channel_id:
            return
        posted_now, _ = await self.cog.post_to_channels(self.lineup_id, [interaction.channel_id])

        sent_entries, failed_uids = await self.cog.send_squad_dms(
            self.lineup_id,
            mode="callup",
            only_unnotified=True,
        )
        await self._refresh_builder(interaction, regenerate_img=True)

        notes: List[str] = []
        if posted_now:
            notes.append(f"Posted team sheet in <#{interaction.channel_id}>.")
        else:
            notes.append(f"Updated existing team sheet in <#{interaction.channel_id}>.")

        dm_txt = format_dm_report(sent_entries, failed_uids, prefix="Check-in DMs")
        if dm_txt:
            notes.append(dm_txt)
        else:
            assigned_count = len(self.cog.lineups[self.lineup_id]["slots"])
            if assigned_count == 0:
                notes.append("No player DMs sent yet (no starters assigned).")
            else:
                notes.append("No new player DMs sent (all assigned starters were already notified).")

        await interaction.followup.send("\n".join(notes), ephemeral=True)

    async def _on_remove(self, interaction: discord.Interaction):
        await interaction.response.defer()
        cleared_pos = self.selected_pos
        data = self.cog.lineups[self.lineup_id]
        removed = data["slots"].pop(cleared_pos, None)
        self.cog.save_data()
        await self.cog.refresh_all_channel_messages(self.lineup_id)
        await self._refresh_builder(interaction, regenerate_img=True)

        if removed and data.get("messages"):
            ruid = int(removed["user_id"])
            if ruid in data.get("notified_uids", []):
                self.cog.schedule_removal_dms(
                    self.lineup_id,
                    [(ruid, cleared_pos, removed.get("status", "pending"))],
                    interaction=interaction,
                )
                await interaction.followup.send(
                    f"Cleared **{cleared_pos}**. Rotation update DM queued for <@{ruid}> in 20s *(cancels if reassigned)*.",
                    ephemeral=True,
                )

    async def _on_clear_all(self, interaction: discord.Interaction):
        await interaction.response.defer()
        data = self.cog.lineups[self.lineup_id]
        old_slots = dict(data["slots"])
        is_live = bool(data.get("messages"))
        notified = list(data.get("notified_uids", []))

        data["slots"] = {}
        self.selected_pos = FORMATIONS[data["formation"]][0][0]
        self.cog.save_data()
        await self.cog.refresh_all_channel_messages(self.lineup_id)
        await self._refresh_builder(interaction, regenerate_img=True)

        if is_live:
            to_notify = [
                (int(slot["user_id"]), pos, slot.get("status", "pending"))
                for pos, slot in old_slots.items()
                if slot and int(slot["user_id"]) in notified
            ]
            if to_notify:
                self.cog.schedule_removal_dms(self.lineup_id, to_notify, interaction=interaction)
                await interaction.followup.send(
                    f"Cleared Starting XI. Rotation update DMs queued for **{len(to_notify)}** player(s) in 20s.",
                    ephemeral=True,
                )

    async def _on_edit_details(self, interaction: discord.Interaction):
        await self.cog.open_details_modal(interaction, lineup_id=self.lineup_id)

    async def _on_dm_squad(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        sent_entries, failed_uids = await self.cog.send_squad_dms(
            self.lineup_id,
            mode="callup",
            only_unnotified=False,
        )
        total = len(sent_entries) + len(failed_uids)
        if total == 0:
            await interaction.followup.send("Assign at least one player before sending squad DMs.", ephemeral=True)
            return
        report = format_dm_report(sent_entries, failed_uids, prefix="Squad call-up DMs")
        await interaction.followup.send(report, ephemeral=True)

    async def _on_quick_avail(self, interaction: discord.Interaction):
        data = self.cog.lineups[self.lineup_id]
        day_label, avail_list, late_list, unavail_list = get_day_availability_breakdown(
            data["guild_id"], data["kickoff_ts"]
        )
        picked_uids = {int(s["user_id"]): pos for pos, s in data["slots"].items() if s and s.get("user_id")}

        if not avail_list and not late_list and not unavail_list:
            await interaction.response.send_message(
                f"No weekly availability responses found yet for **{day_label}**.",
                ephemeral=True,
            )
            return

        free_lines = [f"• **{nm}** (<@{uid}>)" for uid, nm in avail_list if uid not in picked_uids]
        in_xi_lines = [f"• **{nm}** — `{picked_uids[uid]}`" for uid, nm in avail_list if uid in picked_uids]
        late_lines = [f"• **{nm}** (<@{uid}>)" for uid, nm in late_list if uid not in picked_uids]

        parts = [f"**Full Window & Not Picked Yet ({len(free_lines)})**"]
        parts.append("\n".join(free_lines) if free_lines else "*Everyone available full-window is already in the XI*")
        if late_lines:
            parts.extend(["", f"**Partial / Late / Sub Only ({len(late_lines)})**", "\n".join(late_lines)])
        if in_xi_lines:
            parts.extend(["", f"**Already in Starting XI ({len(in_xi_lines)})**", "\n".join(in_xi_lines)])
        if unavail_list:
            parts.extend(["", f"**Out This Week ({len(unavail_list)}):** " + ", ".join(unavail_list)])

        em = discord.Embed(title=f"Available · {day_label}", description="\n".join(parts), color=0xD4AF37)
        await interaction.response.send_message(embed=em, ephemeral=True)

    async def _on_done(self, interaction: discord.Interaction):
        await interaction.response.edit_message(
            content="Squad Builder closed. Run `/lineup edit` (or `/nrfc`) anytime to reopen.",
            embed=None,
            attachments=[],
            view=None,
        )


# ==============================================================================
# MAIN LINEUPS COG (/lineup create, /lineup edit, /lineup remind)
# ==============================================================================

class LineupsCog(commands.Cog):
    lineup_group = app_commands.Group(
        name="lineup",
        description="Create, edit, and send reminders for Nexus Royals FC team sheets",
        default_permissions=discord.Permissions(manage_messages=True),
    )

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.lineups: Dict[str, dict] = {}
        self.staff_config: Dict[str, dict] = {}
        self._avatar_cache: Dict[str, bytes] = {}
        self._refresh_tasks: Dict[str, asyncio.Task] = {}
        self._refresh_dirty: Set[str] = set()
        self.load_data()
        self.load_staff_config()

        self.bot.add_view(LineupPublicView(self))

        self.ctx_menu = app_commands.ContextMenu(
            name="Edit Team Sheet",
            callback=self.edit_context_menu,
        )
        self.ctx_menu.default_permissions = discord.Permissions(manage_messages=True)
        self.bot.tree.add_command(self.ctx_menu)

        self.reminder_loop.start()

    async def cog_load(self) -> None:
        await ensure_fonts()
        asyncio.create_task(self._refresh_active_on_startup())

    async def _refresh_active_on_startup(self) -> None:
        await self.bot.wait_until_ready()
        await asyncio.sleep(2)
        now = int(time.time())
        for lid, data in list(self.lineups.items()):
            if data.get("messages") and not data.get("locked") and data.get("kickoff_ts", 0) > now - 1800:
                try:
                    await self.refresh_all_channel_messages(lid)
                except Exception:
                    pass

    def cog_unload(self) -> None:
        self.reminder_loop.cancel()
        self.bot.tree.remove_command(self.ctx_menu.name, type=self.ctx_menu.type)

    def load_data(self) -> None:
        if DATA_FILE.exists():
            try:
                self.lineups = json.loads(DATA_FILE.read_text(encoding="utf-8"))
            except Exception:
                self.lineups = {}

    def save_data(self) -> None:
        DATA_FILE.write_text(json.dumps(self.lineups, indent=2), encoding="utf-8")

    def load_staff_config(self) -> None:
        if STAFF_FILE.exists():
            try:
                self.staff_config = json.loads(STAFF_FILE.read_text(encoding="utf-8"))
            except Exception:
                self.staff_config = {}

    def save_staff_config(self) -> None:
        STAFF_FILE.write_text(json.dumps(self.staff_config, indent=2), encoding="utf-8")

    def get_guild_staff_roles(self, guild_id: int) -> List[int]:
        gcfg = self.staff_config.get(str(guild_id), {})
        return [int(r) for r in gcfg.get("role_ids", [])]

    async def resolve_staff_recipient_ids(self, data: dict, exclude_uid: Optional[int] = None) -> Set[int]:
        recipients: Set[int] = set()
        creator_id = data.get("creator_id")
        if creator_id:
            recipients.add(int(creator_id))

        guild = self.bot.get_guild(int(data["guild_id"]))
        if guild:
            if self.bot.intents.members and not guild.chunked:
                try:
                    await guild.chunk(cache=True)
                except Exception:
                    pass
            for rid in self.get_guild_staff_roles(guild.id):
                role = guild.get_role(rid)
                if role:
                    for member in role.members:
                        if not member.bot:
                            recipients.add(member.id)

        if exclude_uid and exclude_uid in recipients:
            recipients.discard(exclude_uid)
        return recipients

    async def open_details_modal(
        self,
        interaction: discord.Interaction,
        lineup_id: Optional[str] = None,
        default_date: Optional[str] = None,
    ) -> None:
        is_edit = lineup_id is not None and lineup_id in self.lineups
        if is_edit:
            data = self.lineups[lineup_id]
            cur_title = data["title"]
            cur_type = data.get("match_type", DEFAULT_MATCH_TYPE)
            cur_form = data["formation"]
            dt = datetime.fromtimestamp(data["kickoff_ts"], tz=CLUB_TZ)
            cur_date = dt.strftime("%Y-%m-%d")
            snapped_h = max(12, min(23, dt.hour))
            snapped_m = 30 if dt.minute >= 30 else 0
            cur_time = f"{snapped_h:02d}:{snapped_m:02d}"
            custom_id = f"nrfc_modal:edit:{lineup_id}"
            modal_title = "Edit Match Details"
        else:
            cur_title = ""
            cur_type = DEFAULT_MATCH_TYPE
            cur_form = DEFAULT_FORMATION
            cur_date = default_date or datetime.now(CLUB_TZ).strftime("%Y-%m-%d")
            cur_time = DEFAULT_TIME
            custom_id = "nrfc_modal:create"
            modal_title = "Create Team Sheet"

        title_comp = {
            "type": 4,
            "custom_id": "title",
            "style": 1,
            "placeholder": "e.g. DPL/UFL Night",
            "required": True,
            "max_length": 60,
        }
        if cur_title:
            title_comp["value"] = cur_title

        payload = {
            "type": 9,
            "data": {
                "custom_id": custom_id,
                "title": modal_title,
                "components": [
                    {"type": 18, "label": "Match Title", "component": title_comp},
                    {
                        "type": 18,
                        "label": "Match Type",
                        "component": {
                            "type": 3,
                            "custom_id": "match_type",
                            "placeholder": "Select Match Type",
                            "options": [
                                {"label": mt, "value": mt, "default": (mt == cur_type)}
                                for mt in MATCH_TYPES
                            ],
                        },
                    },
                    {
                        "type": 18,
                        "label": "Formation",
                        "component": {
                            "type": 3,
                            "custom_id": "formation",
                            "placeholder": "Select Formation",
                            "options": [
                                {"label": f, "value": f, "default": (f == cur_form)}
                                for f in FORMATIONS.keys()
                            ],
                        },
                    },
                    {
                        "type": 18,
                        "label": "Match Day (America EST)",
                        "component": {
                            "type": 3,
                            "custom_id": "match_day",
                            "placeholder": "Select Match Day",
                            "options": build_day_option_dicts(cur_date),
                        },
                    },
                    {
                        "type": 18,
                        "label": "Kickoff Time (America EST)",
                        "component": {
                            "type": 3,
                            "custom_id": "kickoff_time",
                            "placeholder": "Select Kickoff Time",
                            "options": build_time_option_dicts(cur_time),
                        },
                    },
                ],
            },
        }

        route = Route(
            "POST",
            "/interactions/{interaction_id}/{interaction_token}/callback",
            interaction_id=interaction.id,
            interaction_token=interaction.token,
        )
        await self.bot.http.request(route, json=payload)

    def create_draft_lineup(
        self,
        guild_id: int,
        creator_id: int,
        title: str,
        match_type: str,
        formation: str,
        kickoff_ts: int,
    ) -> str:
        lineup_id = uuid.uuid4().hex[:10]
        self.lineups[lineup_id] = {
            "guild_id": guild_id,
            "creator_id": creator_id,
            "title": title,
            "match_type": match_type,
            "formation": formation,
            "kickoff_ts": kickoff_ts,
            "created_at": int(time.time()),
            "messages": [],
            "slots": {},
            "sub_in": [],
            "sub_positions": {},
            "notified_uids": [],
            "reminded_3h": False,
            "reminded_1h_staff": False,
            "reminded_kickoff": False,
            "locked": False,
        }
        self.save_data()
        return lineup_id

    def clone_previous_xi(self, target_lineup_id: str) -> int:
        target = self.lineups.get(target_lineup_id)
        if not target:
            return 0
        guild_id = target["guild_id"]
        candidates = [
            (d.get("created_at", 0), d)
            for lid, d in self.lineups.items()
            if lid != target_lineup_id and d.get("guild_id") == guild_id and d.get("slots")
        ]
        if not candidates:
            return 0
        candidates.sort(key=lambda x: x[0], reverse=True)
        prev_slots = candidates[0][1]["slots"]

        new_positions = [p[0] for p in FORMATIONS[target["formation"]]]
        new_slots: Dict[str, dict] = {}
        leftovers: List[dict] = []

        for pos, slot in prev_slots.items():
            copied = {"user_id": int(slot["user_id"]), "name": slot.get("name", "Player"), "status": "pending"}
            if pos in new_positions:
                new_slots[pos] = copied
            else:
                leftovers.append(copied)

        for pos in new_positions:
            if pos not in new_slots and leftovers:
                new_slots[pos] = leftovers.pop(0)

        target["slots"] = new_slots
        self.save_data()
        return len(new_slots)

    def apply_formation_change(self, data: dict, new_form: str) -> None:
        old_slots = data["slots"]
        new_positions = [p[0] for p in FORMATIONS[new_form]]
        new_slots: Dict[str, dict] = {}
        leftovers: List[dict] = []

        for pos, slot in old_slots.items():
            if pos in new_positions:
                new_slots[pos] = slot
            else:
                leftovers.append(slot)

        for pos in new_positions:
            if pos not in new_slots and leftovers:
                new_slots[pos] = leftovers.pop(0)

        data["formation"] = new_form
        data["slots"] = new_slots

    def find_lineup_by_message(self, message_id: int) -> Optional[str]:
        for lid, data in self.lineups.items():
            for m in data.get("messages", []):
                if int(m["message_id"]) == message_id:
                    return lid
        return None

    def get_primary_jump_url(self, data: dict) -> Optional[str]:
        msgs = data.get("messages", [])
        if not msgs:
            return None
        first = msgs[0]
        return f"https://discord.com/channels/{data['guild_id']}/{first['channel_id']}/{first['message_id']}"

    def latest_lineup_id(self, guild_id: int, channel_id: Optional[int] = None) -> Optional[str]:
        in_channel = []
        in_guild = []
        for lid, data in self.lineups.items():
            if data.get("guild_id") != guild_id:
                continue
            created = data.get("created_at", 0)
            in_guild.append((created, lid))
            if channel_id and any(int(m["channel_id"]) == channel_id for m in data.get("messages", [])):
                in_channel.append((created, lid))
        if in_channel:
            in_channel.sort(reverse=True)
            return in_channel[0][1]
        if in_guild:
            in_guild.sort(reverse=True)
            return in_guild[0][1]
        return None

    def schedule_removal_dms(
        self,
        lineup_id: str,
        removed_entries: List[Tuple[int, str, str]],
        interaction: Optional[discord.Interaction] = None,
    ) -> None:
        async def _delayed():
            await asyncio.sleep(20)
            data = self.lineups.get(lineup_id)
            if not data or not data.get("messages"):
                return

            notified = data.get("notified_uids", [])
            sent_list: List[Tuple[str, int]] = []
            failed_list: List[int] = []
            changed = False

            for uid, old_pos, prev_status in removed_entries:
                still_in_xi = any(s and int(s["user_id"]) == uid for s in data["slots"].values())
                if still_in_xi:
                    continue

                if uid in notified:
                    notified.remove(uid)
                    changed = True

                try:
                    user = self.bot.get_user(uid) or await self.bot.fetch_user(uid)
                    title = data["title"]
                    ts = data["kickoff_ts"]
                    if prev_status == "sub_out":
                        embed = discord.Embed(
                            title=f"{title} · Sub Out Covered",
                            description=(
                                f"Your Sub Out request at **`{old_pos}`** (<t:{ts}:F>) has been covered.\n"
                                "Thanks for letting management know in advance."
                            ),
                            color=0x22CC62,
                        )
                    else:
                        embed = discord.Embed(
                            title=f"{title} · Lineup Update",
                            description=(
                                f"You have been rotated out of the Starting XI (previously **`{old_pos}`**) for <t:{ts}:F>.\n\n"
                                "Please stay available on the bench if you can, or reach out to coach/management if you have any questions."
                            ),
                            color=0xD4AF37,
                        )
                    jump_url = self.get_primary_jump_url(data)
                    view = build_dm_action_view(lineup_id, jump_url, include_actions=False)
                    await user.send(embed=embed, view=view)
                    sent_list.append((old_pos, uid))
                except Exception:
                    failed_list.append(uid)

            if changed:
                self.save_data()

            if interaction and (sent_list or failed_list):
                try:
                    report = format_dm_report(sent_list, failed_list, prefix="Rotation update DM")
                    await interaction.followup.send(report, ephemeral=True)
                except Exception:
                    pass

        asyncio.create_task(_delayed())

    async def notify_staff_sub_out(self, lineup_id: str, player_uid: int, pos: str) -> None:
        data = self.lineups.get(lineup_id)
        if not data:
            return
        recipient_ids = await self.resolve_staff_recipient_ids(data, exclude_uid=player_uid)
        if not recipient_ids:
            return

        sub_in_ids = data.get("sub_in", [])
        sub_positions = data.get("sub_positions", {})
        if sub_in_ids:
            subs_txt = "\n".join(format_sub_entry(int(u), sub_positions, bullet=True) for u in sub_in_ids)
        else:
            subs_txt = "• None yet"

        matching = [
            f"<@{u}>"
            for u in sub_in_ids
            if "ANY" in sub_positions.get(str(u), []) or pos in sub_positions.get(str(u), [])
        ]
        match_line = f"**Covers `{pos}` ({len(matching)}):** {', '.join(matching)}\n\n" if matching else ""

        embed = discord.Embed(
            title=f"Sub Out Requested · {data['title']}",
            description=(
                f"<@{player_uid}> requested **Sub Out** at **`{pos}`**.\n"
                f"**Kickoff:** <t:{data['kickoff_ts']}:F> (<t:{data['kickoff_ts']}:R>)\n\n"
                f"{match_line}"
                f"**Ready to Sub ({len(sub_in_ids)})**\n{subs_txt}\n\n"
                "Run `/lineup edit` to assign a replacement."
            ),
            color=0xF24646,
        )
        jump_url = self.get_primary_jump_url(data)

        for staff_uid in recipient_ids:
            try:
                staff_user = self.bot.get_user(staff_uid) or await self.bot.fetch_user(staff_uid)
                view = build_dm_action_view(lineup_id, jump_url, include_actions=False)
                await staff_user.send(embed=embed, view=view)
            except Exception:
                pass

    async def notify_staff_1h_warning(self, lineup_id: str) -> None:
        data = self.lineups.get(lineup_id)
        if not data:
            return
        slots = data["slots"]
        pending = [f"**{pos}** (<@{s['user_id']}>)" for pos, s in slots.items() if s and s.get("status") == "pending"]
        sub_out = [f"**{pos}** (<@{s['user_id']}>)" for pos, s in slots.items() if s and s.get("status") == "sub_out"]
        open_count = max(0, 11 - len(slots))

        if not pending and not sub_out and open_count == 0:
            return

        recipient_ids = await self.resolve_staff_recipient_ids(data)
        if not recipient_ids:
            return

        lines = [
            f"Kickoff <t:{data['kickoff_ts']}:R> (<t:{data['kickoff_ts']}:F>)",
            "",
        ]
        if pending:
            lines.append(f"**Still Pending ({len(pending)}):** {', '.join(pending)}")
        if sub_out:
            lines.append(f"**Sub Out ({len(sub_out)}):** {', '.join(sub_out)}")
        if open_count:
            lines.append(f"**Open Slots:** `{open_count}`")

        sub_in_ids = data.get("sub_in", [])
        sub_positions = data.get("sub_positions", {})
        if sub_in_ids:
            subs_txt = "\n".join(format_sub_entry(int(u), sub_positions, bullet=True) for u in sub_in_ids)
            lines.append(f"\n**Ready to Sub ({len(sub_in_ids)})**\n{subs_txt}")
        else:
            lines.append("\n**Ready to Sub:** None yet")

        embed = discord.Embed(
            title=f"1 Hour to Kickoff · {data['title']}",
            description="\n".join(lines),
            color=0xD4AF37,
        )
        jump_url = self.get_primary_jump_url(data)

        for staff_uid in recipient_ids:
            try:
                staff_user = self.bot.get_user(staff_uid) or await self.bot.fetch_user(staff_uid)
                view = build_dm_action_view(lineup_id, jump_url, include_actions=False)
                await staff_user.send(embed=embed, view=view)
            except Exception:
                pass

    async def fetch_avatars(self, guild: Optional[discord.Guild], slots: Dict[str, dict]) -> Dict[int, Optional[bytes]]:
        avatars: Dict[int, Optional[bytes]] = {}
        to_download: Dict[int, str] = {}

        for slot in slots.values():
            if not slot or not slot.get("user_id"):
                continue
            uid = int(slot["user_id"])
            member = guild.get_member(uid) if guild else None
            if member is None:
                try:
                    member = await self.bot.fetch_user(uid)
                except Exception:
                    member = None
            if member and member.display_avatar:
                url = member.display_avatar.with_size(256).url
                if url in self._avatar_cache:
                    avatars[uid] = self._avatar_cache[url]
                else:
                    to_download[uid] = url

        if to_download:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as session:
                async def _get(uid: int, url: str):
                    try:
                        async with session.get(url) as resp:
                            if resp.status == 200:
                                raw = await resp.read()
                                if len(self._avatar_cache) > 200:
                                    self._avatar_cache.clear()
                                self._avatar_cache[url] = raw
                                avatars[uid] = raw
                    except Exception:
                        avatars[uid] = None

                await asyncio.gather(*(_get(u, url) for u, url in to_download.items()))
        return avatars

    async def render_lineup_png(self, lineup_id: str) -> bytes:
        data = self.lineups[lineup_id]
        guild = self.bot.get_guild(data["guild_id"])
        avatars = await self.fetch_avatars(guild, data["slots"])
        return await asyncio.to_thread(
            render_pitch_sync,
            data["formation"],
            data["slots"],
            avatars,
        )

    def build_public_content_and_embed(self, data: dict) -> Tuple[str, discord.Embed]:
        slots = data["slots"]
        formation = data.get("formation", DEFAULT_FORMATION)
        mtype = data.get("match_type", DEFAULT_MATCH_TYPE)
        assigned = sum(1 for s in slots.values() if s and s.get("user_id"))
        locked = data.get("locked", False)

        top_content = (
            f"## {data['title']}\n"
            f"<t:{data['kickoff_ts']}:F> (<t:{data['kickoff_ts']}:R>)\n"
            f"Formation: **{formation}**  ·  **{mtype}**"
        )

        ordered_positions = get_ordered_positions(formation)
        checked_bullets: List[str] = []
        sub_out_bullets: List[str] = []

        for pos in ordered_positions:
            slot = slots.get(pos)
            if not slot or not slot.get("user_id"):
                continue
            uid = int(slot["user_id"])
            status = slot.get("status", "pending")
            if status == "checked_in":
                checked_bullets.append(f"• **{pos}:** <@{uid}>")
            elif status == "sub_out":
                sub_out_bullets.append(f"• **{pos}:** <@{uid}>")

        total_slots = assigned or 11
        lines: List[str] = [f"**Checked In (`{len(checked_bullets)}/{total_slots}`)**"]
        if checked_bullets:
            lines.extend(checked_bullets)
        else:
            lines.append("• None yet")

        if sub_out_bullets:
            lines.append(SECTION_DIVIDER)
            lines.append(f"**Sub Out (`{len(sub_out_bullets)}`)**")
            lines.extend(sub_out_bullets)

        sub_in_ids = data.get("sub_in", [])
        sub_positions = data.get("sub_positions", {})
        if sub_in_ids:
            lines.append(SECTION_DIVIDER)
            lines.append(f"**Ready to Sub (`{len(sub_in_ids)}`)**")
            for uid in sub_in_ids:
                lines.append(format_sub_entry(int(uid), sub_positions, bullet=True))

        bottom_embed = discord.Embed(
            description="\n".join(lines),
            color=0xD4AF37,
        )
        if locked:
            bottom_embed.set_footer(text="Locked • Match Started")
        else:
            bottom_embed.set_footer(text="Gold = Pending  •  Green = Checked In  •  Red = Sub Out")
        return top_content, bottom_embed

    async def sync_scheduled_event(self, lineup_id: str, png_bytes: Optional[bytes] = None) -> None:
        """Create or update a native top-of-sidebar Discord Scheduled Event tied to kickoff_ts."""
        try:
            data = self.lineups.get(lineup_id)
            if not data or not data.get("messages"):
                return
            guild = self.bot.get_guild(int(data["guild_id"]))
            if guild is None:
                return

            kickoff_ts = int(data.get("kickoff_ts") or 0)
            now_ts = int(time.time())
            if kickoff_ts <= 0:
                return

            mtype = str(data.get("match_type") or "Match").strip()
            title = str(data.get("title") or "Nexus Royals FC").strip()
            ev_name = title if title.lower().startswith(mtype.lower()) else f"{mtype} · {title}"
            ev_name = ev_name[:100]

            slots = data.get("slots") or {}
            checked_in = sum(1 for s in slots.values() if s.get("status") == "in")
            total_xi = len(slots)

            jump_url = ""
            loc_label = "Nexus Royals FC · Match Lobby"
            for m in data.get("messages", []):
                ch = guild.get_channel(int(m["channel_id"]))
                if ch:
                    loc_label = f"#{ch.name} · Nexus Royals FC"[:100]
                    jump_url = f"https://discord.com/channels/{guild.id}/{ch.id}/{m['message_id']}"
                    break

            desc_lines = [
                f"**{ev_name}**",
                f"Formation: **{data.get('formation', '')}**  ·  Checked In: **{checked_in}/{total_xi}**",
            ]
            if jump_url:
                desc_lines.extend(["", f"Team Sheet & Check-In: {jump_url}"])
            description = "\n".join(desc_lines)[:950]

            existing_ev = None
            ev_id = data.get("scheduled_event_id")
            if ev_id:
                existing_ev = guild.get_scheduled_event(int(ev_id))
                if existing_ev is None:
                    try:
                        existing_ev = await guild.fetch_scheduled_event(int(ev_id))
                    except Exception:
                        existing_ev = None

            if existing_ev and existing_ev.status in (discord.EventStatus.scheduled, discord.EventStatus.active):
                edit_kwargs = {
                    "name": ev_name,
                    "description": description,
                    "location": loc_label,
                }
                if existing_ev.status == discord.EventStatus.scheduled and kickoff_ts > now_ts + 60:
                    start_dt = datetime.fromtimestamp(kickoff_ts, tz=timezone.utc)
                    edit_kwargs["start_time"] = start_dt
                    edit_kwargs["end_time"] = start_dt + timedelta(hours=2)
                await existing_ev.edit(**edit_kwargs)
                return

            # Only create a new event if kickoff is upcoming (or kicked off within the last 30 mins)
            if kickoff_ts < now_ts - 1800:
                return

            start_dt = datetime.fromtimestamp(max(kickoff_ts, now_ts + 90), tz=timezone.utc)
            end_dt = start_dt + timedelta(hours=2)
            create_kwargs = {
                "name": ev_name,
                "description": description,
                "start_time": start_dt,
                "end_time": end_dt,
                "entity_type": discord.EntityType.external,
                "location": loc_label,
                "privacy_level": discord.PrivacyLevel.guild_only,
            }
            if png_bytes:
                create_kwargs["image"] = png_bytes

            try:
                ev = await guild.create_scheduled_event(**create_kwargs)
            except discord.HTTPException:
                create_kwargs.pop("image", None)
                ev = await guild.create_scheduled_event(**create_kwargs)

            data["scheduled_event_id"] = ev.id
            self.save_data()
        except Exception as e:
            print(f"[Lineups] Scheduled event sync warning: {e}", flush=True)

    async def post_to_channels(self, lineup_id: str, channel_ids: List[int]) -> Tuple[List[int], List[int]]:
        data = self.lineups[lineup_id]
        existing_cids = {int(m["channel_id"]) for m in data.get("messages", [])}
        png_bytes = await self.render_lineup_png(lineup_id)
        asyncio.create_task(self.sync_scheduled_event(lineup_id, png_bytes=png_bytes))
        top_content, bottom_embed = self.build_public_content_and_embed(data)
        locked = data.get("locked", False)

        posted_now: List[int] = []
        skipped: List[int] = []

        for cid in channel_ids:
            if cid in existing_cids:
                skipped.append(cid)
                continue
            channel = self.bot.get_channel(cid)
            if channel is None:
                try:
                    channel = await self.bot.fetch_channel(cid)
                except Exception:
                    skipped.append(cid)
                    continue
            try:
                file = discord.File(io.BytesIO(png_bytes), filename="lineup.png")
                msg = await channel.send(
                    content=top_content,
                    file=file,
                    embed=bottom_embed,
                    view=LineupPublicView(self, locked=locked),
                )
                data["messages"].append({"channel_id": cid, "message_id": msg.id})
                posted_now.append(cid)
            except Exception:
                skipped.append(cid)

        if posted_now:
            self.save_data()
            asyncio.create_task(self.sync_scheduled_event(lineup_id, png_bytes=png_bytes))
        return posted_now, skipped

    async def refresh_all_channel_messages(self, lineup_id: str) -> None:
        data = self.lineups.get(lineup_id)
        if not data or not data.get("messages"):
            return

        png_bytes = await self.render_lineup_png(lineup_id)
        top_content, bottom_embed = self.build_public_content_and_embed(data)
        locked = data.get("locked", False)
        valid_msgs = []

        for m in data["messages"]:
            channel = self.bot.get_channel(int(m["channel_id"]))
            if channel is None:
                try:
                    channel = await self.bot.fetch_channel(int(m["channel_id"]))
                except Exception:
                    valid_msgs.append(m)
                    continue
            try:
                msg = await channel.fetch_message(int(m["message_id"]))
                file = discord.File(io.BytesIO(png_bytes), filename="lineup.png")
                await msg.edit(
                    content=top_content,
                    embeds=[bottom_embed],
                    attachments=[file],
                    view=LineupPublicView(self, locked=locked),
                )
                valid_msgs.append(m)
            except discord.NotFound:
                continue
            except Exception:
                valid_msgs.append(m)

        if len(valid_msgs) != len(data["messages"]):
            data["messages"] = valid_msgs
            self.save_data()

    def schedule_channel_refresh(self, lineup_id: str) -> None:
        existing = self._refresh_tasks.get(lineup_id)
        if existing and not existing.done():
            self._refresh_dirty.add(lineup_id)
            return

        async def _runner():
            try:
                while True:
                    self._refresh_dirty.discard(lineup_id)
                    try:
                        await self.refresh_all_channel_messages(lineup_id)
                    except Exception:
                        pass
                    if lineup_id not in self._refresh_dirty:
                        break
            finally:
                self._refresh_tasks.pop(lineup_id, None)

        self._refresh_tasks[lineup_id] = asyncio.create_task(_runner())

    def build_dm_payload(
        self,
        data: dict,
        pos: Optional[str],
        mode: str,
        status: str = "pending",
    ) -> Tuple[str, discord.Embed]:
        title = data["title"]
        mtype = data.get("match_type", DEFAULT_MATCH_TYPE)
        form = data["formation"]
        ts = data["kickoff_ts"]

        top_content = (
            f"## {title}\n"
            f"<t:{ts}:F> (<t:{ts}:R>)\n"
            f"Formation: **{form}**  ·  **{mtype}**"
        )

        if mode == "callup":
            body = f"**Starting XI:** You are at **`{pos}`**.\nTap **Check In** or **Sub Out** below."
        elif mode == "reminder_pending":
            body = f"**3-Hour Reminder:** Still **Pending** at **`{pos}`** — please confirm below."
        elif mode == "reminder_confirmed":
            body = f"**3 Hours to Kickoff:** Confirmed at **`{pos}`**."
        elif mode == "reminder_subin":
            body = "**Sub Cover Needed:** Open or sub-out spots on the sheet — stay ready if called in."
        elif mode == "kickoff":
            body = f"**KICKOFF NOW:** Playing **`{pos}`** — head to the lobby and voice channel."
        else:
            status_label = "Checked In" if status == "checked_in" else "Sub Out Requested"
            body = f"**Status Updated:** **`{pos}`** is now **{status_label}**."

        bottom_embed = discord.Embed(description=body, color=0xD4AF37)
        bottom_embed.set_footer(text="Gold = Pending  •  Green = Checked In  •  Red = Sub Out")
        return top_content, bottom_embed

    async def send_squad_dms(
        self,
        lineup_id: str,
        mode: str,
        only_unnotified: bool = False,
    ) -> Tuple[List[Tuple[str, int]], List[int]]:
        data = self.lineups.get(lineup_id)
        if not data:
            return [], []

        notified = data.setdefault("notified_uids", [])
        png_bytes = await self.render_lineup_png(lineup_id)
        jump_url = self.get_primary_jump_url(data)
        sent_entries: List[Tuple[str, int]] = []
        failed_uids: List[int] = []
        changed = False

        for pos, slot in data["slots"].items():
            if not slot or not slot.get("user_id"):
                continue
            uid = int(slot["user_id"])
            status = slot.get("status", "pending")

            if mode == "callup" and only_unnotified and uid in notified:
                continue
            if mode == "kickoff" and status == "sub_out":
                continue

            if mode == "callup":
                dm_mode = "callup"
                include_actions = True
            elif mode == "reminder_3h":
                if status == "sub_out":
                    continue
                dm_mode = "reminder_confirmed" if status == "checked_in" else "reminder_pending"
                include_actions = (status == "pending")
            else:
                dm_mode = "kickoff"
                include_actions = False

            user = self.bot.get_user(uid)
            if user is None:
                try:
                    user = await self.bot.fetch_user(uid)
                except Exception:
                    failed_uids.append(uid)
                    continue

            try:
                top_content, bottom_embed = self.build_dm_payload(data, pos, dm_mode, status)
                file = discord.File(io.BytesIO(png_bytes), filename="lineup.png")
                view = build_dm_action_view(lineup_id, jump_url, include_actions=include_actions)
                await user.send(content=top_content, file=file, embed=bottom_embed, view=view)
                sent_entries.append((pos, uid))
                if mode == "callup" and uid not in notified:
                    notified.append(uid)
                    changed = True
            except Exception:
                failed_uids.append(uid)

        if changed:
            self.save_data()

        if mode == "reminder_3h":
            has_cover_need = (len(data["slots"]) < 11) or any(
                s.get("status") == "sub_out" for s in data["slots"].values()
            )
            if has_cover_need:
                for uid in data.get("sub_in", []):
                    try:
                        user = self.bot.get_user(uid) or await self.bot.fetch_user(uid)
                        top_content, bottom_embed = self.build_dm_payload(data, None, "reminder_subin")
                        file = discord.File(io.BytesIO(png_bytes), filename="lineup.png")
                        view = build_dm_action_view(lineup_id, jump_url, include_actions=False)
                        await user.send(content=top_content, file=file, embed=bottom_embed, view=view)
                        sent_entries.append(("SUB", uid))
                    except Exception:
                        failed_uids.append(uid)

        return sent_entries, failed_uids

    async def handle_public_action(self, interaction: discord.Interaction, action: str) -> None:
        lineup_id = self.find_lineup_by_message(interaction.message.id)
        if not lineup_id:
            await interaction.response.send_message("This team sheet is no longer active.", ephemeral=True)
            return

        data = self.lineups[lineup_id]
        if data.get("locked"):
            await interaction.response.send_message("This team sheet is locked because the match has already started.", ephemeral=True)
            return

        uid = interaction.user.id
        starter_pos = next((pos for pos, s in data["slots"].items() if s and int(s["user_id"]) == uid), None)

        if action in ("check_in", "sub_out"):
            if not starter_pos:
                await interaction.response.send_message(
                    "You are not in the Starting XI. Tap **Ready to Sub** if you can cover off the bench.",
                    ephemeral=True,
                )
                return
            prev_status = data["slots"][starter_pos].get("status", "pending")
            new_status = "checked_in" if action == "check_in" else "sub_out"
            data["slots"][starter_pos]["status"] = new_status
            data["slots"][starter_pos]["name"] = interaction.user.display_name
            self.save_data()

            if action == "check_in":
                await interaction.response.send_message(
                    f"Checked in successfully at **{starter_pos}**! You're locked in for **{data['title']}**.",
                    ephemeral=True,
                )
            else:
                await interaction.response.send_message(
                    f"Sub Out requested for **{starter_pos}**. Management has been notified.",
                    ephemeral=True,
                )
                if prev_status != "sub_out":
                    asyncio.create_task(self.notify_staff_sub_out(lineup_id, uid, starter_pos))

            self.schedule_channel_refresh(lineup_id)

        elif action == "sub_in":
            if starter_pos:
                await interaction.response.send_message(
                    f"You are starting at **{starter_pos}**. Use **Check In** or **Sub Out** instead.",
                    ephemeral=True,
                )
                return
            picker = SubPositionPickerView(self, lineup_id, uid)
            await interaction.response.send_message(
                content=picker.build_prompt(),
                view=picker,
                ephemeral=True,
            )

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        if interaction.type == discord.InteractionType.modal_submit:
            custom_id = (interaction.data or {}).get("custom_id", "")
            if not custom_id.startswith("nrfc_modal:"):
                return

            vals = extract_modal_values((interaction.data or {}).get("components", []))
            title = (vals.get("title") or "Match Night").strip()
            match_type = vals.get("match_type") or DEFAULT_MATCH_TYPE
            formation = vals.get("formation") or DEFAULT_FORMATION
            date_str = vals.get("match_day") or datetime.now(CLUB_TZ).strftime("%Y-%m-%d")
            time_str = vals.get("kickoff_time") or DEFAULT_TIME
            kickoff_ts = combine_to_timestamp(date_str, time_str)

            if custom_id == "nrfc_modal:create":
                await interaction.response.defer(ephemeral=True)
                lineup_id = self.create_draft_lineup(
                    guild_id=interaction.guild_id,
                    creator_id=interaction.user.id,
                    title=title,
                    match_type=match_type,
                    formation=formation,
                    kickoff_ts=kickoff_ts,
                )
                builder = LineupBuilderView(self, lineup_id)
                header, embed = builder.build_header_and_embed()
                png_bytes = await self.render_lineup_png(lineup_id)
                file = discord.File(io.BytesIO(png_bytes), filename="lineup.png")
                await interaction.followup.send(
                    content=header,
                    file=file,
                    embed=embed,
                    view=builder,
                    ephemeral=True,
                )
                return

            if custom_id.startswith("nrfc_modal:edit:"):
                lineup_id = custom_id.split(":", 2)[2]
                data = self.lineups.get(lineup_id)
                if not data:
                    await interaction.response.send_message("Team sheet no longer exists.", ephemeral=True)
                    return

                has_msg = interaction.message is not None
                if has_msg:
                    await interaction.response.defer()
                else:
                    await interaction.response.defer(ephemeral=True)

                time_changed = kickoff_ts != data["kickoff_ts"]
                data["title"] = title
                data["match_type"] = match_type
                if formation != data["formation"]:
                    self.apply_formation_change(data, formation)
                if time_changed:
                    data["kickoff_ts"] = kickoff_ts
                    data["reminded_3h"] = False
                    data["reminded_1h_staff"] = False
                    data["reminded_kickoff"] = False
                    data["locked"] = False
                self.save_data()
                await self.refresh_all_channel_messages(lineup_id)

                builder = LineupBuilderView(self, lineup_id)
                header, embed = builder.build_header_and_embed()
                png_bytes = await self.render_lineup_png(lineup_id)
                file = discord.File(io.BytesIO(png_bytes), filename="lineup.png")
                if has_msg:
                    await interaction.edit_original_response(
                        content=header,
                        embed=embed,
                        attachments=[file],
                        view=builder,
                    )
                else:
                    await interaction.followup.send(
                        content=header,
                        file=file,
                        embed=embed,
                        view=builder,
                        ephemeral=True,
                    )

                if data.get("messages"):
                    note = "Match details updated across posted channels."
                    if time_changed:
                        note += " Kickoff time changed — tap **DM Squad** if you want to DM players the updated schedule."
                    await interaction.followup.send(note, ephemeral=True)
                return

        if interaction.type != discord.InteractionType.component:
            return
        custom_id = (interaction.data or {}).get("custom_id", "")
        if not custom_id.startswith("nrfc_dm:"):
            return

        parts = custom_id.split(":")
        if len(parts) != 3:
            return
        _, action, lineup_id = parts

        data = self.lineups.get(lineup_id)
        if not data:
            await interaction.response.send_message("This team sheet is no longer active.", ephemeral=True)
            return

        if data.get("locked"):
            await interaction.response.send_message("This team sheet is locked because the match has already started.", ephemeral=True)
            return

        uid = interaction.user.id
        starter_pos = next((pos for pos, s in data["slots"].items() if s and int(s["user_id"]) == uid), None)
        if not starter_pos:
            await interaction.response.send_message("You are no longer in the Starting XI for this sheet.", ephemeral=True)
            return

        await interaction.response.defer()
        prev_status = data["slots"][starter_pos].get("status", "pending")
        new_status = "checked_in" if action == "check_in" else "sub_out"
        data["slots"][starter_pos]["status"] = new_status
        self.save_data()

        self.schedule_channel_refresh(lineup_id)

        png_bytes = await self.render_lineup_png(lineup_id)
        top_content, bottom_embed = self.build_dm_payload(data, starter_pos, "updated", new_status)
        file = discord.File(io.BytesIO(png_bytes), filename="lineup.png")
        view = build_dm_action_view(lineup_id, self.get_primary_jump_url(data), include_actions=True)
        await interaction.edit_original_response(
            content=top_content,
            embeds=[bottom_embed],
            attachments=[file],
            view=view,
        )

        if action == "check_in":
            await interaction.followup.send(
                f"Checked in successfully at **{starter_pos}**! The team sheet has been updated.",
                ephemeral=True,
            )
        else:
            await interaction.followup.send(
                f"Sub Out requested for **{starter_pos}**. Management has been notified and the team sheet has been updated.",
                ephemeral=True,
            )
            if prev_status != "sub_out":
                asyncio.create_task(self.notify_staff_sub_out(lineup_id, uid, starter_pos))

    @tasks.loop(seconds=30)
    async def reminder_loop(self) -> None:
        now = int(time.time())
        to_prune = []
        changed = False

        for lid, data in list(self.lineups.items()):
            kickoff = data.get("kickoff_ts", 0)
            if now - kickoff > 48 * 3600:
                to_prune.append(lid)
                continue

            if not data.get("reminded_3h") and 0 < (kickoff - now) <= 3 * 3600:
                data["reminded_3h"] = True
                changed = True
                await self.send_squad_dms(lid, mode="reminder_3h")

            if not data.get("reminded_1h_staff") and 0 < (kickoff - now) <= 3600:
                data["reminded_1h_staff"] = True
                changed = True
                await self.notify_staff_1h_warning(lid)

            if not data.get("reminded_kickoff") and 0 <= (now - kickoff) <= 300:
                data["reminded_kickoff"] = True
                changed = True
                await self.send_squad_dms(lid, mode="kickoff")

            if not data.get("locked") and (now - kickoff) >= 1800:
                data["locked"] = True
                changed = True
                await self.refresh_all_channel_messages(lid)

        if to_prune:
            for lid in to_prune:
                self.lineups.pop(lid, None)
            changed = True

        if changed:
            self.save_data()

    @reminder_loop.before_loop
    async def before_reminder_loop(self) -> None:
        await self.bot.wait_until_ready()

    # --- Reusable Helpers (Called by /lineup commands & /nrfc Dashboard) ---
    async def open_latest_builder(self, interaction: discord.Interaction) -> None:
        lid = self.latest_lineup_id(interaction.guild_id, interaction.channel_id)
        if not lid:
            await interaction.response.send_message("No active team sheet found.", ephemeral=True)
            return
        if not self.lineups[lid].get("creator_id"):
            self.lineups[lid]["creator_id"] = interaction.user.id
            self.save_data()
        await interaction.response.defer(ephemeral=True)
        builder = LineupBuilderView(self, lid)
        header, embed = builder.build_header_and_embed()
        png_bytes = await self.render_lineup_png(lid)
        file = discord.File(io.BytesIO(png_bytes), filename="lineup.png")
        await interaction.followup.send(content=header, file=file, embed=embed, view=builder, ephemeral=True)

    async def trigger_latest_reminder(self, interaction: discord.Interaction) -> None:
        lid = self.latest_lineup_id(interaction.guild_id, interaction.channel_id)
        if not lid:
            await interaction.response.send_message("No active team sheet found.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        sent_entries, failed_uids = await self.send_squad_dms(lid, mode="reminder_3h")
        report = format_dm_report(sent_entries, failed_uids, prefix="Reminder DMs")
        if not report:
            report = "No players available to DM on this team sheet."
        await interaction.followup.send(report, ephemeral=True)

    async def build_staff_roles_text(self, guild: discord.Guild) -> str:
        role_ids = self.get_guild_staff_roles(guild.id)
        if not role_ids:
            return "No staff alert roles configured yet. Run `/club staff-add @Role` to add your Admin and Management roles."

        if self.bot.intents.members and not guild.chunked:
            try:
                await guild.chunk(cache=True)
            except Exception:
                pass

        lines: List[str] = []
        unique_members: Set[int] = set()
        for rid in role_ids:
            role = guild.get_role(rid)
            if role:
                members = [m for m in role.members if not m.bot]
                for m in members:
                    unique_members.add(m.id)
                m_txt = ", ".join(m.mention for m in members) if members else "None"
                lines.append(f"• {role.mention} (**{len(members)}**): {m_txt}")
            else:
                lines.append(f"• Deleted Role (`{rid}`)")

        lines.append(f"\n**Total unique staff receiving DM alerts:** `{len(unique_members)}` *(plus whoever created the sheet)*")
        return "\n".join(lines)

    # --- Slash Commands: /lineup create, /lineup edit, /lineup remind ---
    @lineup_group.command(name="create", description="Open the form to create a new team sheet")
    async def lineup_create(self, interaction: discord.Interaction):
        await self.open_details_modal(interaction)

    @lineup_group.command(name="edit", description="Reopen the Squad Builder for the latest team sheet")
    async def lineup_edit(self, interaction: discord.Interaction):
        await self.open_latest_builder(interaction)

    @lineup_group.command(name="remind", description="DM all starters a check-in reminder with the latest lineup")
    async def lineup_remind(self, interaction: discord.Interaction):
        await self.trigger_latest_reminder(interaction)

    async def edit_context_menu(self, interaction: discord.Interaction, message: discord.Message):
        lid = self.find_lineup_by_message(message.id)
        if not lid:
            await interaction.response.send_message("That message is not an active team sheet.", ephemeral=True)
            return
        if not self.lineups[lid].get("creator_id"):
            self.lineups[lid]["creator_id"] = interaction.user.id
            self.save_data()
        await interaction.response.defer(ephemeral=True)
        builder = LineupBuilderView(self, lid)
        header, embed = builder.build_header_and_embed()
        png_bytes = await self.render_lineup_png(lid)
        file = discord.File(io.BytesIO(png_bytes), filename="lineup.png")
        await interaction.followup.send(content=header, file=file, embed=embed, view=builder, ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(LineupsCog(bot))
