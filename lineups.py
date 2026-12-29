import asyncio
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands, tasks
from PIL import Image, ImageDraw, ImageFont, ImageOps

DATA_PATH = Path(__file__).parent / "lineups_data.json"
TICKETS_DATA_PATH = Path(__file__).parent / "tickets_data.json"
FONT_CACHE_DIR = Path(__file__).parent / ".fonts"

ROYAL_GOLD = 0xD4AF37
DEFAULT_TZ = ZoneInfo("America/New_York")

TZ_ALIASES = {
    "EST": "America/New_York",
    "EDT": "America/New_York",
    "ET": "America/New_York",
    "CST": "America/Chicago",
    "CDT": "America/Chicago",
    "CT": "America/Chicago",
    "MST": "America/Denver",
    "MDT": "America/Denver",
    "PST": "America/Los_Angeles",
    "PDT": "America/Los_Angeles",
    "PT": "America/Los_Angeles",
    "GMT": "Etc/GMT",
    "UTC": "UTC",
    "BST": "Europe/London",
    "UK": "Europe/London",
}

# Coordinates: (position_code, x_percent, y_percent) from top (attack) to bottom (GK)
FORMATIONS: dict[str, list[tuple[str, float, float]]] = {
    "3-5-2": [
        ("GK", 50, 89),
        ("LCB", 26, 72), ("CB", 50, 73), ("RCB", 74, 72),
        ("LDM", 34, 54), ("RDM", 66, 54),
        ("LM", 15, 36), ("CAM", 50, 36), ("RM", 85, 36),
        ("LS", 36, 16), ("RS", 64, 16),
    ],
    "4-2-3-1": [
        ("GK", 50, 89),
        ("LB", 15, 71), ("LCB", 38, 74), ("RCB", 62, 74), ("RB", 85, 71),
        ("LDM", 35, 54), ("RDM", 65, 54),
        ("LAM", 20, 35), ("CAM", 50, 35), ("RAM", 80, 35),
        ("ST", 50, 15),
    ],
    "4-3-3": [
        ("GK", 50, 89),
        ("LB", 15, 71), ("LCB", 38, 74), ("RCB", 62, 74), ("RB", 85, 71),
        ("LCM", 27, 49), ("CDM", 50, 56), ("RCM", 73, 49),
        ("LW", 19, 21), ("ST", 50, 15), ("RW", 81, 21),
    ],
    "4-1-2-1-2": [
        ("GK", 50, 89),
        ("LB", 15, 71), ("LCB", 38, 74), ("RCB", 62, 74), ("RB", 85, 71),
        ("CDM", 50, 57),
        ("LM", 20, 42), ("RM", 80, 42),
        ("CAM", 50, 31),
        ("LS", 36, 15), ("RS", 64, 15),
    ],
    "4-4-2": [
        ("GK", 50, 89),
        ("LB", 15, 71), ("LCB", 38, 74), ("RCB", 62, 74), ("RB", 85, 71),
        ("LM", 15, 47), ("LCM", 38, 50), ("RCM", 62, 50), ("RM", 85, 47),
        ("LS", 36, 17), ("RS", 64, 17),
    ],
    "3-4-1-2": [
        ("GK", 50, 89),
        ("LCB", 26, 72), ("CB", 50, 73), ("RCB", 74, 72),
        ("LM", 15, 48), ("LCM", 38, 52), ("RCM", 62, 52), ("RM", 85, 48),
        ("CAM", 50, 33),
        ("LS", 36, 15), ("RS", 64, 15),
    ],
    "5-3-2": [
        ("GK", 50, 89),
        ("LWB", 13, 67), ("LCB", 31, 74), ("CB", 50, 75), ("RCB", 69, 74), ("RWB", 87, 67),
        ("LCM", 27, 47), ("CDM", 50, 53), ("RCM", 73, 47),
        ("LS", 36, 17), ("RS", 64, 17),
    ],
}

FORMATION_CHOICES = [app_commands.Choice(name=f, value=f) for f in FORMATIONS.keys()]

AVATAR_CACHE: dict[str, bytes] = {}
LINEUP_LOCKS: dict[str, asyncio.Lock] = {}


def get_lock(message_id: int | str) -> asyncio.Lock:
    key = str(message_id)
    if key not in LINEUP_LOCKS:
        LINEUP_LOCKS[key] = asyncio.Lock()
    return LINEUP_LOCKS[key]


def load_data() -> dict:
    if DATA_PATH.exists():
        try:
            return json.loads(DATA_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {"guilds": {}, "lineups": {}}


def save_data(data: dict) -> None:
    DATA_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")


def get_lineup(message_id: int | str) -> dict | None:
    return load_data()["lineups"].get(str(message_id))


def set_lineup(message_id: int | str, meta: dict) -> None:
    data = load_data()
    data["lineups"][str(message_id)] = meta
    save_data(data)


def delete_lineup(message_id: int | str) -> None:
    data = load_data()
    if str(message_id) in data["lineups"]:
        del data["lineups"][str(message_id)]
        save_data(data)


def list_guild_lineups(guild_id: int, channel_id: int | None = None) -> list[tuple[str, dict]]:
    items = [
        (mid, meta)
        for mid, meta in load_data()["lineups"].items()
        if meta.get("guild_id") == guild_id
        and (channel_id is None or meta.get("channel_id") == channel_id)
    ]
    items.sort(key=lambda pair: pair[1].get("created_ts", 0), reverse=True)
    return items


def is_lineup_staff(member: discord.Member) -> bool:
    if (
        member.guild_permissions.administrator
        or member.guild_permissions.manage_channels
        or member.guild_permissions.manage_messages
    ):
        return True

    gid = str(member.guild.id)
    staff_ids = set()

    ldata = load_data().get("guilds", {}).get(gid, {})
    if ldata.get("staff_role_id"):
        staff_ids.add(ldata["staff_role_id"])

    if TICKETS_DATA_PATH.exists():
        try:
            tdata = json.loads(TICKETS_DATA_PATH.read_text(encoding="utf-8"))
            t_role = tdata.get("guilds", {}).get(gid, {}).get("staff_role_id")
            if t_role:
                staff_ids.add(t_role)
        except json.JSONDecodeError:
            pass

    return any(r.id in staff_ids for r in member.roles)


def parse_kickoff_input(raw: str) -> int | None:
    """
    Parses flexible date/time input into a UTC Unix timestamp (defaults to Eastern Time).
    Examples: 'today 8:00 PM', 'tomorrow 9:30 PM', 'Dec 29 8:00 PM', '2026-12-29 20:00', '12/29 8pm EST'
    """
    s = raw.strip()
    if not s:
        return None

    tz = DEFAULT_TZ
    parts = s.split()
    if len(parts) >= 2 and parts[-1].upper() in TZ_ALIASES:
        tz = ZoneInfo(TZ_ALIASES[parts[-1].upper()])
        s = " ".join(parts[:-1]).strip()

    # Strip leading weekday name like "Tue, " or "Tuesday "
    s = re.sub(
        r"^(mon|monday|tue|tues|tuesday|wed|wednesday|thu|thur|thurs|thursday|fri|friday|sat|saturday|sun|sunday),?\s+",
        "",
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(r"\s+at\s+", " ", s, flags=re.IGNORECASE)
    # Normalize compact am/pm like "8pm" -> "8:00 PM", "8:30pm" -> "8:30 PM"
    s = re.sub(r"(\d{1,2})(am|pm)\b", lambda m: f"{m.group(1)}:00 {m.group(2).upper()}", s, flags=re.IGNORECASE)
    s = re.sub(r"(\d{1,2}:\d{2})(am|pm)\b", lambda m: f"{m.group(1)} {m.group(2).upper()}", s, flags=re.IGNORECASE)
    s = re.sub(r"\s+", " ", s).strip()

    now_local = datetime.now(tz)

    rel_match = re.match(r"^(today|tonight|tomorrow)\s+(.+)$", s, flags=re.IGNORECASE)
    if rel_match:
        word, time_part = rel_match.group(1).lower(), rel_match.group(2).strip()
        base_date = now_local.date() + (timedelta(days=1) if word == "tomorrow" else timedelta(days=0))
        for tfmt in ("%I:%M %p", "%H:%M"):
            try:
                t_obj = datetime.strptime(time_part.upper(), tfmt).time()
                dt = datetime(base_date.year, base_date.month, base_date.day, t_obj.hour, t_obj.minute, tzinfo=tz)
                return int(dt.timestamp())
            except ValueError:
                continue

    # Time-only input like "8:00 PM" -> assumes today (or tomorrow if already passed)
    for tfmt in ("%I:%M %p", "%H:%M"):
        try:
            t_obj = datetime.strptime(s.upper(), tfmt).time()
            dt = datetime(now_local.year, now_local.month, now_local.day, t_obj.hour, t_obj.minute, tzinfo=tz)
            if dt < now_local - timedelta(minutes=15):
                dt += timedelta(days=1)
            return int(dt.timestamp())
        except ValueError:
            continue

    full_formats = [
        "%Y-%m-%d %I:%M %p",
        "%Y-%m-%d %H:%M",
        "%m/%d/%Y %I:%M %p",
        "%m/%d/%Y %H:%M",
        "%b %d %Y %I:%M %p",
        "%b %d, %Y %I:%M %p",
        "%B %d %Y %I:%M %p",
        "%B %d, %Y %I:%M %p",
    ]
    for fmt in full_formats:
        try:
            naive = datetime.strptime(s, fmt)
            return int(naive.replace(tzinfo=tz).timestamp())
        except ValueError:
            continue

    no_year_formats = [
        "%b %d %I:%M %p",
        "%b %d %H:%M",
        "%B %d %I:%M %p",
        "%B %d %H:%M",
        "%m/%d %I:%M %p",
        "%m/%d %H:%M",
    ]
    for fmt in no_year_formats:
        try:
            parsed = datetime.strptime(f"{now_local.year} {s}", f"%Y {fmt}")
            dt = parsed.replace(tzinfo=tz)
            if dt < now_local - timedelta(days=7):
                dt = dt.replace(year=now_local.year + 1)
            return int(dt.timestamp())
        except ValueError:
            continue

    return None


async def ensure_clean_fonts() -> None:
    """Downloads crisp Roboto Bold & Medium fonts once into .fonts/ if system fonts are missing."""
    FONT_CACHE_DIR.mkdir(exist_ok=True)
    targets = {
        "Roboto-Bold.ttf": "https://github.com/googlefonts/roboto-2/raw/main/src/hinted/Roboto-Bold.ttf",
        "Roboto-Medium.ttf": "https://github.com/googlefonts/roboto-2/raw/main/src/hinted/Roboto-Medium.ttf",
    }
    missing = {k: v for k, v in targets.items() if not (FONT_CACHE_DIR / k).exists()}
    if not missing:
        return
    try:
        timeout = aiohttp.ClientTimeout(total=5)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            for fname, url in missing.items():
                async with session.get(url) as resp:
                    if resp.status == 200:
                        data = await resp.read()
                        if len(data) > 20_000:
                            (FONT_CACHE_DIR / fname).write_bytes(data)
    except Exception:
        pass


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            str(FONT_CACHE_DIR / "Roboto-Bold.ttf"),
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf",
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
        ]
        if bold
        else [
            str(FONT_CACHE_DIR / "Roboto-Medium.ttf"),
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf",
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
        ]
    )
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


async def fetch_avatar_bytes(url: str) -> bytes | None:
    if not url:
        return None
    if url in AVATAR_CACHE:
        return AVATAR_CACHE[url]
    try:
        timeout = aiohttp.ClientTimeout(total=5)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(url) as resp:
                if resp.status == 200:
                    raw = await resp.read()
                    if len(AVATAR_CACHE) > 150:
                        AVATAR_CACHE.clear()
                    AVATAR_CACHE[url] = raw
                    return raw
    except Exception:
        return None
    return None


def make_aa_node(
    avatar_bytes: bytes | None,
    diameter: int,
    ring_color: tuple[int, int, int, int],
    ring_width: int = 5,
) -> Image.Image:
    """Renders a 4x supersampled anti-aliased circular avatar with status ring and soft drop shadow."""
    pad = 12
    total = diameter + ring_width * 2 + pad * 2
    scale = 4
    big = total * scale

    canvas = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    # Soft shadow
    s_off = 4 * scale
    r_ring_1 = pad * scale
    r_ring_2 = big - pad * scale
    draw.ellipse(
        [r_ring_1, r_ring_1 + s_off, r_ring_2, r_ring_2 + s_off],
        fill=(0, 0, 0, 115),
    )

    # Status ring
    draw.ellipse([r_ring_1, r_ring_1, r_ring_2, r_ring_2], fill=ring_color)

    # Inner dark separator border
    inner_1 = (pad + ring_width) * scale
    inner_2 = big - (pad + ring_width) * scale
    draw.ellipse([inner_1, inner_1, inner_2, inner_2], fill=(12, 24, 19, 255))

    canvas = canvas.resize((total, total), Image.Resampling.LANCZOS)

    # Paste fitted circular avatar
    av_mask_big = Image.new("L", (diameter * scale, diameter * scale), 0)
    ImageDraw.Draw(av_mask_big).ellipse(
        [0, 0, diameter * scale - 1, diameter * scale - 1], fill=255
    )
    av_mask = av_mask_big.resize((diameter, diameter), Image.Resampling.LANCZOS)

    if avatar_bytes:
        try:
            src = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA")
            fitted = ImageOps.fit(src, (diameter, diameter), method=Image.Resampling.LANCZOS)
            canvas.paste(fitted, (pad + ring_width, pad + ring_width), av_mask)
        except Exception:
            pass

    return canvas


def make_empty_node(diameter: int) -> Image.Image:
    """Low-profile translucent circle for blank / unassigned slots."""
    pad = 6
    total = diameter + pad * 2
    scale = 4
    big = total * scale

    canvas = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    c1 = pad * scale
    c2 = big - pad * scale
    draw.ellipse(
        [c1, c1, c2, c2],
        fill=(9, 26, 18, 150),
        outline=(150, 195, 170, 125),
        width=2 * scale,
    )
    return canvas.resize((total, total), Image.Resampling.LANCZOS)


def render_pitch_sync(meta: dict, avatar_map: dict[str, bytes | None]) -> bytes:
    W, H = 1080, 1350
    img = Image.new("RGBA", (W, H), (12, 42, 28, 255))

    # Edge-to-edge grass stripes below slim top header
    header_h = 92
    draw_bg = ImageDraw.Draw(img)
    stripe_count = 12
    grass_h = H - header_h
    stripe_h = grass_h / stripe_count
    for idx in range(stripe_count):
        y1 = int(header_h + idx * stripe_h)
        y2 = int(header_h + (idx + 1) * stripe_h) + 1
        col = (18, 60, 40, 255) if idx % 2 == 0 else (14, 50, 33, 255)
        draw_bg.rectangle([0, y1, W, min(H, y2)], fill=col)

    # Top obsidian header bar + Royal Gold trim
    draw_bg.rectangle([0, 0, W, header_h], fill=(10, 16, 20, 255))
    draw_bg.rectangle([0, header_h - 3, W, header_h], fill=(212, 175, 55, 255))

    font_title = load_font(31, bold=True)
    font_sub = load_font(16, bold=False)
    font_badge = load_font(20, bold=True)
    font_name = load_font(18, bold=True)
    font_pos = load_font(14, bold=True)
    font_empty_pos = load_font(18, bold=True)

    title_text = meta.get("title", "Matchday Lineup")[:38]
    formation = meta.get("formation", "3-5-2")
    draw_bg.text((30, 30), title_text, fill=(248, 250, 252, 255), font=font_title, anchor="lm")
    draw_bg.text(
        (30, 65),
        "NEXUS ROYALS FC  •  OFFICIAL TEAM SHEET",
        fill=(212, 175, 55, 230),
        font=font_sub,
        anchor="lm",
    )

    # Formation pill on top-right
    draw_bg.rounded_rectangle(
        [W - 156, 24, W - 26, 68],
        radius=10,
        fill=(22, 32, 38, 255),
        outline=(212, 175, 55, 190),
        width=2,
    )
    draw_bg.text((W - 91, 46), formation, fill=(248, 250, 252, 255), font=font_badge, anchor="mm")

    # Supersampled 2x pitch lines layer for crisp circles & arcs with minimal 22px border
    S = 2
    lines_big = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    dl = ImageDraw.Draw(lines_big)

    margin = 22
    left, top, right, bottom = margin, header_h + 20, W - margin, H - margin
    L, T, R, B = left * S, top * S, right * S, bottom * S
    mid_x = (L + R) // 2
    mid_y = (T + B) // 2
    line_col = (195, 230, 208, 145)
    gold_watermark = (212, 175, 55, 55)
    lw = 3 * S

    # Outer touchlines & halfway line
    dl.rectangle([L, T, R, B], outline=line_col, width=lw)
    dl.line([L, mid_y, R, mid_y], fill=line_col, width=lw)

    # Center circle + subtle gold inner ring
    cr = 118 * S
    dl.ellipse([mid_x - cr, mid_y - cr, mid_x + cr, mid_y + cr], outline=line_col, width=lw)
    dl.ellipse(
        [mid_x - cr + 12 * S, mid_y - cr + 12 * S, mid_x + cr - 12 * S, mid_y + cr - 12 * S],
        outline=gold_watermark,
        width=2 * S,
    )
    dl.ellipse([mid_x - 6 * S, mid_y - 6 * S, mid_x + 6 * S, mid_y + 6 * S], fill=line_col)

    # Corner arcs
    ca = 22 * S
    dl.arc([L - ca, T - ca, L + ca, T + ca], start=0, end=90, fill=line_col, width=lw)
    dl.arc([R - ca, T - ca, R + ca, T + ca], start=90, end=180, fill=line_col, width=lw)
    dl.arc([L - ca, B - ca, L + ca, B + ca], start=270, end=360, fill=line_col, width=lw)
    dl.arc([R - ca, B - ca, R + ca, B + ca], start=180, end=270, fill=line_col, width=lw)

    # Top & bottom penalty boxes, 6-yard boxes, penalty spots, and arcs
    box_w, box_h = 245 * S, 155 * S
    six_w, six_h = 115 * S, 56 * S
    arc_r = 86 * S

    # Top box
    dl.rectangle([mid_x - box_w, T, mid_x + box_w, T + box_h], outline=line_col, width=lw)
    dl.rectangle([mid_x - six_w, T, mid_x + six_w, T + six_h], outline=line_col, width=lw)
    pen_top_y = T + 108 * S
    dl.ellipse([mid_x - 5 * S, pen_top_y - 5 * S, mid_x + 5 * S, pen_top_y + 5 * S], fill=line_col)
    dl.arc(
        [mid_x - arc_r, pen_top_y - arc_r, mid_x + arc_r, pen_top_y + arc_r],
        start=33,
        end=147,
        fill=line_col,
        width=lw,
    )

    # Bottom box
    dl.rectangle([mid_x - box_w, B - box_h, mid_x + box_w, B], outline=line_col, width=lw)
    dl.rectangle([mid_x - six_w, B - six_h, mid_x + six_w, B], outline=line_col, width=lw)
    pen_bot_y = B - 108 * S
    dl.ellipse([mid_x - 5 * S, pen_bot_y - 5 * S, mid_x + 5 * S, pen_bot_y + 5 * S], fill=line_col)
    dl.arc(
        [mid_x - arc_r, pen_bot_y - arc_r, mid_x + arc_r, pen_bot_y + arc_r],
        start=213,
        end=327,
        fill=line_col,
        width=lw,
    )

    lines_layer = lines_big.resize((W, H), Image.Resampling.LANCZOS)
    img.alpha_composite(lines_layer)

    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    coords = FORMATIONS.get(formation, FORMATIONS["3-5-2"])
    slots = meta.get("slots", {})
    avatar_size = 96
    empty_size = 70

    ring_colors = {
        "checked_in": (46, 204, 113, 255),  # Emerald Green
        "pending": (218, 165, 52, 255),     # Royal Gold / Amber
        "sub_out": (231, 76, 60, 255),      # Crimson Red
    }

    for pos, x_pct, y_pct in coords:
        cx = int(left + (right - left) * (x_pct / 100.0))
        cy = int(top + (bottom - top) * (y_pct / 100.0))
        slot = slots.get(pos)

        if not slot:
            empty_node = make_empty_node(empty_size)
            overlay.paste(
                empty_node,
                (cx - empty_node.width // 2, cy - empty_node.height // 2),
                empty_node,
            )
            draw.text(
                (cx, cy),
                pos,
                fill=(185, 215, 198, 205),
                font=font_empty_pos,
                anchor="mm",
            )
            continue

        status = slot.get("status", "pending")
        ring_col = ring_colors.get(status, ring_colors["pending"])
        node = make_aa_node(avatar_map.get(pos), avatar_size, ring_col, ring_width=5)
        overlay.paste(node, (cx - node.width // 2, cy - node.height // 2), node)

        raw_name = slot.get("display_name", "Player")
        disp_name = raw_name[:16] + ("…" if len(raw_name) > 16 else "")
        pos_label = f"{pos}  •  SUB OUT" if status == "sub_out" else pos

        bbox_n = draw.textbbox((0, 0), disp_name, font=font_name)
        bbox_p = draw.textbbox((0, 0), pos_label, font=font_pos)
        pill_w = max(bbox_n[2] - bbox_n[0], bbox_p[2] - bbox_p[0], 82) + 28
        pill_h = 48
        px1 = cx - pill_w // 2
        py1 = cy + avatar_size // 2 + 8

        # Nameplate shadow + dark glass pill
        draw.rounded_rectangle(
            [px1, py1 + 3, px1 + pill_w, py1 + pill_h + 3],
            radius=10,
            fill=(0, 0, 0, 110),
        )
        draw.rounded_rectangle(
            [px1, py1, px1 + pill_w, py1 + pill_h],
            radius=10,
            fill=(10, 19, 15, 238),
            outline=(255, 255, 255, 32),
            width=1,
        )
        draw.text((cx, py1 + 15), disp_name, fill=(248, 250, 252, 255), font=font_name, anchor="mm")
        draw.text((cx, py1 + 35), pos_label, fill=ring_col, font=font_pos, anchor="mm")

    img.alpha_composite(overlay)

    out = io.BytesIO()
    img.convert("RGB").save(out, format="PNG", optimize=True)
    return out.getvalue()


async def build_lineup_payload(
    guild: discord.Guild, meta: dict
) -> tuple[discord.Embed, discord.File]:
    formation = meta.get("formation", "3-5-2")
    coords = FORMATIONS.get(formation, FORMATIONS["3-5-2"])
    slots = meta.get("slots", {})

    avatar_tasks: dict[str, asyncio.Task] = {}
    for pos, _, _ in coords:
        slot = slots.get(pos)
        if not slot:
            continue
        member = guild.get_member(slot["user_id"])
        if member:
            slot["display_name"] = member.display_name
            slot["avatar_url"] = member.display_avatar.with_size(256).with_format("png").url
        if slot.get("avatar_url"):
            avatar_tasks[pos] = asyncio.create_task(fetch_avatar_bytes(slot["avatar_url"]))

    avatar_map: dict[str, bytes | None] = {}
    for pos, task in avatar_tasks.items():
        avatar_map[pos] = await task

    png_bytes = await asyncio.to_thread(render_pitch_sync, meta, avatar_map)
    rev = int(meta.get("rev", 0)) + 1
    meta["rev"] = rev
    filename = f"teamsheet_v{rev}.png"
    d_file = discord.File(io.BytesIO(png_bytes), filename=filename)

    status_icons = {
        "checked_in": "✅",
        "pending": "⏳",
        "sub_out": "🟥",
    }

    selection_lines = []
    for pos, _, _ in coords:
        slot = slots.get(pos)
        if slot:
            icon = status_icons.get(slot.get("status", "pending"), "⏳")
            suffix = " *(Sub Out Requested)*" if slot.get("status") == "sub_out" else ""
            selection_lines.append(f"{icon} **{pos}** — <@{slot['user_id']}>{suffix}")
        else:
            selection_lines.append(f"➖ **{pos}** — *Blank*")

    subs = meta.get("subs", [])
    sub_block = ""
    if subs:
        sub_mentions = ", ".join(f"<@{uid}>" for uid in subs)
        sub_block = f"\n\n**Ready to Sub In ({len(subs)})**\n{sub_mentions}"

    kickoff_ts = meta.get("kickoff_ts")
    if kickoff_ts:
        kickoff_line = f"<t:{kickoff_ts}:F> (<t:{kickoff_ts}:R>)"
    else:
        kickoff_line = meta.get("kickoff_raw", "Kickoff TBA")

    desc = (
        f"{kickoff_line}\n"
        f"Formation: **{formation}**\n\n"
        f"**Selection**\n"
        + "\n".join(selection_lines)
        + sub_block
    )

    embed = discord.Embed(
        title=f"Lineup • {meta.get('title', 'Matchday')}",
        description=desc,
        color=ROYAL_GOLD,
    )
    embed.set_image(url=f"attachment://{filename}")

    checked_count = sum(1 for s in slots.values() if s and s.get("status") == "checked_in")
    filled_count = sum(1 for s in slots.values() if s)
    embed.set_footer(
        text=f"Nexus Royals FC  •  Checked In: {checked_count}/{filled_count} Starters"
    )

    return embed, d_file


async def refresh_public_lineup_message(
    guild: discord.Guild, channel_id: int, message_id: int
) -> bool:
    async with get_lock(message_id):
        meta = get_lineup(message_id)
        if not meta:
            return False
        channel = guild.get_channel(channel_id)
        if channel is None:
            return False
        try:
            msg = await channel.fetch_message(message_id)
        except discord.NotFound:
            delete_lineup(message_id)
            return False
        except discord.HTTPException:
            return False

        embed, d_file = await build_lineup_payload(guild, meta)
        set_lineup(message_id, meta)
        await msg.edit(embed=embed, attachments=[d_file], view=LineupPublicView())
        return True


async def send_lineup_reminder(
    guild: discord.Guild, message_id: int | str, meta: dict, is_auto: bool = False
) -> bool:
    channel = guild.get_channel(meta.get("channel_id", 0))
    if channel is None:
        return False

    slots = meta.get("slots", {})
    pending_ids = [
        s["user_id"] for s in slots.values() if s and s.get("status") == "pending"
    ]
    checked_ids = [
        s["user_id"] for s in slots.values() if s and s.get("status") == "checked_in"
    ]
    sub_out_positions = [
        pos for pos, s in slots.items() if s and s.get("status") == "sub_out"
    ]
    open_positions = [pos for pos, s in slots.items() if not s]

    all_active_ids = list(dict.fromkeys(pending_ids + checked_ids))
    if not all_active_ids and not meta.get("subs"):
        return False

    kickoff_ts = meta.get("kickoff_ts")
    time_display = (
        f"<t:{kickoff_ts}:F> (<t:{kickoff_ts}:R>)"
        if kickoff_ts
        else meta.get("kickoff_raw", "Soon")
    )
    jump_url = f"https://discord.com/channels/{guild.id}/{channel.id}/{message_id}"
    header = "3-Hour Matchday Reminder" if is_auto else "Matchday Lineup Reminder"

    lines = [
        f"**{header} — {meta.get('title', 'Matchday')}**",
        f"Kickoff (Your Local Time): {time_display}",
        f"Team Sheet: {jump_url}",
    ]

    if pending_ids:
        pings = " ".join(f"<@{uid}>" for uid in pending_ids)
        lines.append(f"\n**Awaiting Check-In:** {pings}\nPlease click **Check In** or **Request Sub Out** on the team sheet.")
    elif checked_ids:
        pings = " ".join(f"<@{uid}>" for uid in checked_ids)
        lines.append(f"\n**Confirmed Squad:** {pings}")

    needed = sub_out_positions + open_positions
    if needed:
        spots_str = ", ".join(f"**{p}**" for p in needed)
        sub_pings = " ".join(f"<@{uid}>" for uid in meta.get("subs", []))
        extra = f" ({sub_pings})" if sub_pings else ""
        lines.append(f"\n**Open / Sub Needed:** {spots_str}{extra}")

    try:
        await channel.send("\n".join(lines))
        return True
    except discord.HTTPException:
        return False


# ─────────────────────────── PRIVATE STAFF EDITOR UI ───────────────────────────


class EditHeaderModal(discord.ui.Modal, title="Edit Match Title & Kickoff"):
    match_title = discord.ui.TextInput(
        label="Match / League Title",
        placeholder="e.g. DPL / UFL Night",
        max_length=45,
    )
    kickoff_input = discord.ui.TextInput(
        label="Kickoff Date & Time (Defaults to EST/EDT)",
        placeholder="e.g. Dec 29 8:00 PM  or  tomorrow 9:30 PM",
        max_length=60,
    )

    def __init__(self, channel_id: int, message_id: int, current_meta: dict):
        super().__init__()
        self.channel_id = channel_id
        self.message_id = message_id
        self.match_title.default = current_meta.get("title", "")
        self.kickoff_input.default = current_meta.get("kickoff_raw", "")

    async def on_submit(self, interaction: discord.Interaction):
        parsed_ts = parse_kickoff_input(self.kickoff_input.value)
        if parsed_ts is None:
            await interaction.response.send_message(
                "Could not parse that kickoff time. Try formats like `Dec 29 8:00 PM`, `today 8:00 PM`, `tomorrow 9:30 PM`, or `2026-12-29 20:00`.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)
        meta = get_lineup(self.message_id)
        if not meta:
            await interaction.followup.send("Lineup record not found.", ephemeral=True)
            return

        now_ts = int(datetime.now(timezone.utc).timestamp())
        meta["title"] = self.match_title.value.strip()
        meta["kickoff_raw"] = self.kickoff_input.value.strip()
        meta["kickoff_ts"] = parsed_ts
        meta["reminder_3h_sent"] = (parsed_ts - now_ts) <= int(2.5 * 3600)
        set_lineup(self.message_id, meta)

        await refresh_public_lineup_message(
            interaction.guild, self.channel_id, self.message_id
        )
        await interaction.followup.send(
            f"Updated match details. Kickoff set to <t:{parsed_ts}:F>.", ephemeral=True
        )


class StaffSquadBuilderView(discord.ui.View):
    """Private ephemeral squad builder — never shown to regular members."""

    def __init__(self, channel_id: int, message_id: int, formation: str):
        super().__init__(timeout=900)
        self.channel_id = channel_id
        self.message_id = message_id
        positions = [pos for pos, _, _ in FORMATIONS.get(formation, FORMATIONS["3-5-2"])]
        self.selected_pos: str = positions[0]

        self.pos_select = discord.ui.Select(
            placeholder="1. Select position to assign or clear...",
            options=[
                discord.SelectOption(label=p, value=p, default=(idx == 0))
                for idx, p in enumerate(positions)
            ],
            row=0,
        )
        self.pos_select.callback = self.on_pos_change
        self.add_item(self.pos_select)

        self.user_select = discord.ui.UserSelect(
            placeholder="2. Search & pick a Discord member for that position...",
            min_values=1,
            max_values=1,
            row=1,
        )
        self.user_select.callback = self.on_user_pick
        self.add_item(self.user_select)

        self.form_select = discord.ui.Select(
            placeholder=f"Change Formation (Current: {formation})",
            options=[
                discord.SelectOption(label=f, value=f, default=(f == formation))
                for f in FORMATIONS.keys()
            ],
            row=2,
        )
        self.form_select.callback = self.on_formation_change
        self.add_item(self.form_select)

    async def on_pos_change(self, interaction: discord.Interaction):
        self.selected_pos = self.pos_select.values[0]
        for opt in self.pos_select.options:
            opt.default = opt.value == self.selected_pos
        await interaction.response.edit_message(
            content=(
                f"**Private Squad Builder**\n"
                f"Selected slot: **{self.selected_pos}** — pick a Discord player below, or click **Leave Blank / Remove**."
            ),
            view=self,
        )

    async def on_user_pick(self, interaction: discord.Interaction):
        raw_user = self.user_select.values[0]
        picked = interaction.guild.get_member(raw_user.id) or raw_user

        await interaction.response.defer(ephemeral=True)
        meta = get_lineup(self.message_id)
        if not meta:
            await interaction.followup.send("Lineup not found.", ephemeral=True)
            return

        assigned_pos = self.selected_pos

        # Prevent duplicate placement if player was in another slot or on the bench
        for p_key, slot in list(meta.get("slots", {}).items()):
            if slot and slot.get("user_id") == picked.id:
                meta["slots"][p_key] = None
        if picked.id in meta.get("subs", []):
            meta["subs"].remove(picked.id)

        meta.setdefault("slots", {})[assigned_pos] = {
            "user_id": picked.id,
            "display_name": picked.display_name,
            "avatar_url": picked.display_avatar.with_size(256).with_format("png").url,
            "status": "pending",
        }
        set_lineup(self.message_id, meta)
        await refresh_public_lineup_message(
            interaction.guild, self.channel_id, self.message_id
        )

        # Auto-step to next blank slot for fast squad entry
        coords = FORMATIONS.get(meta.get("formation", "3-5-2"), FORMATIONS["3-5-2"])
        next_open = next(
            (p for p, _, _ in coords if not meta.get("slots", {}).get(p)),
            assigned_pos,
        )
        self.selected_pos = next_open
        for opt in self.pos_select.options:
            opt.default = opt.value == self.selected_pos

        await interaction.edit_original_response(
            content=(
                f"**Private Squad Builder**\n"
                f"Assigned **{picked.display_name}** to **{assigned_pos}**. Next slot ready: **{self.selected_pos}**."
            ),
            view=self,
        )

    async def on_formation_change(self, interaction: discord.Interaction):
        new_form = self.form_select.values[0]
        await interaction.response.defer(ephemeral=True)
        meta = get_lineup(self.message_id)
        if not meta:
            return

        old_slots = meta.get("slots", {})
        old_players = [s for s in old_slots.values() if s]
        new_positions = [p for p, _, _ in FORMATIONS[new_form]]
        new_slots: dict[str, dict | None] = {}

        for p in new_positions:
            if old_slots.get(p):
                new_slots[p] = old_slots[p]
        placed_ids = {s["user_id"] for s in new_slots.values() if s}
        leftover = [s for s in old_players if s["user_id"] not in placed_ids]
        for p in new_positions:
            if p not in new_slots:
                new_slots[p] = leftover.pop(0) if leftover else None

        meta["formation"] = new_form
        meta["slots"] = new_slots
        set_lineup(self.message_id, meta)
        await refresh_public_lineup_message(
            interaction.guild, self.channel_id, self.message_id
        )

        rebuilt = StaffSquadBuilderView(self.channel_id, self.message_id, new_form)
        await interaction.edit_original_response(
            content=(
                f"**Private Squad Builder**\n"
                f"Switched formation to **{new_form}**. Selected slot: **{rebuilt.selected_pos}**."
            ),
            view=rebuilt,
        )

    @discord.ui.button(label="Leave Blank / Remove", style=discord.ButtonStyle.secondary, row=3)
    async def clear_slot_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        meta = get_lineup(self.message_id)
        if not meta:
            return
        meta.setdefault("slots", {})[self.selected_pos] = None
        set_lineup(self.message_id, meta)
        await refresh_public_lineup_message(
            interaction.guild, self.channel_id, self.message_id
        )
        await interaction.edit_original_response(
            content=f"**Private Squad Builder**\nCleared **{self.selected_pos}** back to blank.",
            view=self,
        )

    @discord.ui.button(label="Clear All XI", style=discord.ButtonStyle.danger, row=3)
    async def clear_all_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        meta = get_lineup(self.message_id)
        if not meta:
            return
        formation = meta.get("formation", "3-5-2")
        meta["slots"] = {p: None for p, _, _ in FORMATIONS.get(formation, FORMATIONS["3-5-2"])}
        set_lineup(self.message_id, meta)
        await refresh_public_lineup_message(
            interaction.guild, self.channel_id, self.message_id
        )
        await interaction.edit_original_response(
            content="**Private Squad Builder**\nCleared all 11 starting positions back to blank.",
            view=self,
        )

    @discord.ui.button(label="Edit Title / Time", style=discord.ButtonStyle.primary, row=3)
    async def edit_header_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        meta = get_lineup(self.message_id) or {}
        await interaction.response.send_modal(
            EditHeaderModal(self.channel_id, self.message_id, meta)
        )


# ─────────────────────────── PUBLIC 3-BUTTON PLAYER VIEW ───────────────────────────


class LineupPublicView(discord.ui.View):
    """Public matchday buttons — only Check In, Request Sub Out, and Ready to Sub In."""

    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Check In",
        style=discord.ButtonStyle.success,
        custom_id="nrfc:sheet:checkin",
    )
    async def checkin_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        msg_id = interaction.message.id
        async with get_lock(msg_id):
            meta = get_lineup(msg_id)
            if not meta:
                await interaction.response.send_message("Team sheet record not found.", ephemeral=True)
                return

            user_slot = None
            user_pos = None
            for pos, slot in meta.get("slots", {}).items():
                if slot and slot.get("user_id") == interaction.user.id:
                    user_slot = slot
                    user_pos = pos
                    break

            if not user_slot:
                await interaction.response.send_message(
                    "You are not assigned to the Starting XI yet. Click **Ready to Sub In** if you are available to play.",
                    ephemeral=True,
                )
                return

            if user_slot.get("status") == "checked_in":
                await interaction.response.send_message(
                    f"You are already checked in at **{user_pos}**.", ephemeral=True
                )
                return

            await interaction.response.defer()
            user_slot["status"] = "checked_in"
            user_slot["display_name"] = interaction.user.display_name
            user_slot["avatar_url"] = (
                interaction.user.display_avatar.with_size(256).with_format("png").url
            )
            embed, d_file = await build_lineup_payload(interaction.guild, meta)
            set_lineup(msg_id, meta)
            await interaction.message.edit(embed=embed, attachments=[d_file], view=LineupPublicView())

    @discord.ui.button(
        label="Request Sub Out",
        style=discord.ButtonStyle.danger,
        custom_id="nrfc:sheet:subout",
    )
    async def request_sub_out_btn(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ):
        msg_id = interaction.message.id
        async with get_lock(msg_id):
            meta = get_lineup(msg_id)
            if not meta:
                await interaction.response.send_message("Team sheet record not found.", ephemeral=True)
                return

            user_slot = None
            user_pos = None
            for pos, slot in meta.get("slots", {}).items():
                if slot and slot.get("user_id") == interaction.user.id:
                    user_slot = slot
                    user_pos = pos
                    break

            if not user_slot:
                await interaction.response.send_message(
                    "Only players currently assigned to the Starting XI can request to sub out.",
                    ephemeral=True,
                )
                return

            if user_slot.get("status") == "sub_out":
                await interaction.response.send_message(
                    f"You have already requested a sub out at **{user_pos}**. Click **Check In** if you can play again.",
                    ephemeral=True,
                )
                return

            await interaction.response.defer()
            user_slot["status"] = "sub_out"
            embed, d_file = await build_lineup_payload(interaction.guild, meta)
            set_lineup(msg_id, meta)
            await interaction.message.edit(embed=embed, attachments=[d_file], view=LineupPublicView())
            await interaction.followup.send(
                f"Flagged **{user_pos}** for a sub out so managers can rotate someone in.",
                ephemeral=True,
            )

    @discord.ui.button(
        label="Ready to Sub In",
        style=discord.ButtonStyle.primary,
        custom_id="nrfc:sheet:subin",
    )
    async def ready_sub_in_btn(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ):
        msg_id = interaction.message.id
        async with get_lock(msg_id):
            meta = get_lineup(msg_id)
            if not meta:
                await interaction.response.send_message("Team sheet record not found.", ephemeral=True)
                return

            for pos, slot in meta.get("slots", {}).items():
                if slot and slot.get("user_id") == interaction.user.id:
                    await interaction.response.send_message(
                        f"You are already in the Starting XI at **{pos}**. Use **Check In** or **Request Sub Out**.",
                        ephemeral=True,
                    )
                    return

            await interaction.response.defer()
            subs = meta.setdefault("subs", [])
            if interaction.user.id in subs:
                subs.remove(interaction.user.id)
                note = "Removed you from the Ready to Sub In list."
            else:
                subs.append(interaction.user.id)
                note = "You are now listed as Ready to Sub In."

            embed, d_file = await build_lineup_payload(interaction.guild, meta)
            set_lineup(msg_id, meta)
            await interaction.message.edit(embed=embed, attachments=[d_file], view=LineupPublicView())
            await interaction.followup.send(note, ephemeral=True)


# ─────────────────────────── SLASH COMMAND COG ───────────────────────────


@app_commands.guild_only()
@app_commands.default_permissions(manage_messages=True)
class LineupSlashGroup(app_commands.Group):
    def __init__(self):
        super().__init__(
            name="lineup",
            description="Create and manage Nexus Royals FC matchday team sheets",
        )


class LineupSystem(commands.Cog):
    lineup_group = LineupSlashGroup()

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._synced_once = False
        self.ctx_edit = app_commands.ContextMenu(
            name="Edit Team Sheet",
            callback=self.context_edit_team_sheet,
        )
        self.ctx_edit.default_permissions = discord.Permissions(manage_messages=True)
        self.ctx_edit.guild_only = True

    async def cog_load(self):
        self.bot.add_view(LineupPublicView())
        self.bot.tree.add_command(self.ctx_edit)
        asyncio.create_task(self._startup_init())
        if not self.check_upcoming_reminders.is_running():
            self.check_upcoming_reminders.start()

    async def cog_unload(self):
        self.check_upcoming_reminders.cancel()
        self.bot.tree.remove_command(self.ctx_edit.name, type=self.ctx_edit.type)

    async def _startup_init(self):
        await ensure_clean_fonts()
        await self.bot.wait_until_ready()
        if not self._synced_once:
            self._synced_once = True
            try:
                await self.bot.tree.sync()
            except Exception as exc:
                print(f"Slash command sync error: {exc}")

    def _resolve_target_sheet(
        self, guild_id: int, channel_id: int, sheet_id: str | None
    ) -> tuple[int, dict] | None:
        if sheet_id:
            meta = get_lineup(sheet_id)
            if meta and meta.get("guild_id") == guild_id:
                return int(sheet_id), meta
            return None

        in_channel = list_guild_lineups(guild_id, channel_id=channel_id)
        if in_channel:
            return int(in_channel[0][0]), in_channel[0][1]

        in_guild = list_guild_lineups(guild_id)
        if in_guild:
            return int(in_guild[0][0]), in_guild[0][1]
        return None

    async def sheet_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        if not interaction.guild:
            return []
        entries = list_guild_lineups(interaction.guild.id)[:15]
        choices = []
        for mid, meta in entries:
            label = f"{meta.get('title', 'Matchday')} ({meta.get('formation', '3-5-2')}) — #{mid[-4:]}"
            if not current or current.lower() in label.lower():
                choices.append(app_commands.Choice(name=label[:100], value=mid))
        return choices[:25]

    async def position_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        if not interaction.guild:
            return []
        sheet_arg = getattr(interaction.namespace, "sheet", None)
        resolved = self._resolve_target_sheet(
            interaction.guild.id, interaction.channel_id, sheet_arg
        )
        formation = resolved[1].get("formation", "3-5-2") if resolved else "3-5-2"
        slots = resolved[1].get("slots", {}) if resolved else {}
        positions = [p for p, _, _ in FORMATIONS.get(formation, FORMATIONS["3-5-2"])]

        out = []
        for p in positions:
            occupant = slots.get(p)
            tag = f"{p} ({occupant['display_name']})" if occupant else f"{p} (Blank)"
            if not current or current.lower() in tag.lower():
                out.append(app_commands.Choice(name=tag[:100], value=p))
        return out

    # ─────────────── RIGHT-CLICK MESSAGE APP ───────────────

    async def context_edit_team_sheet(
        self, interaction: discord.Interaction, message: discord.Message
    ):
        if not is_lineup_staff(interaction.user):
            await interaction.response.send_message(
                "Only club managers and staff can edit team sheets.", ephemeral=True
            )
            return

        meta = get_lineup(message.id)
        if not meta:
            await interaction.response.send_message(
                "That message is not an active Nexus Royals FC team sheet.", ephemeral=True
            )
            return

        formation = meta.get("formation", "3-5-2")
        view = StaffSquadBuilderView(message.channel.id, message.id, formation)
        await interaction.response.send_message(
            f"**Private Squad Builder — {meta.get('title', 'Lineup')}**\n"
            f"Selected slot: **{view.selected_pos}** — pick a Discord member below, or leave positions blank.",
            view=view,
            ephemeral=True,
        )

    # ─────────────── /lineup COMMANDS ───────────────

    @lineup_group.command(
        name="create",
        description="Post a live Team Sheet and open the private Squad Builder",
    )
    @app_commands.describe(
        title="Match or session title (e.g. DPL / UFL Night)",
        formation="Select your tactical formation",
        kickoff="Kickoff date & time in EST (e.g. Dec 29 8:00 PM or tomorrow 9:30 PM)",
        ping_role="Optional squad role to mention above the team sheet",
    )
    @app_commands.choices(formation=FORMATION_CHOICES)
    async def slash_create(
        self,
        interaction: discord.Interaction,
        title: str,
        formation: app_commands.Choice[str],
        kickoff: str,
        ping_role: discord.Role | None = None,
    ):
        if not is_lineup_staff(interaction.user):
            await interaction.response.send_message(
                "Only club managers and staff can create team sheets.", ephemeral=True
            )
            return

        kickoff_ts = parse_kickoff_input(kickoff)
        if kickoff_ts is None:
            await interaction.response.send_message(
                "Could not parse that kickoff time. Try formats like `Dec 29 8:00 PM`, `today 8:00 PM`, `tomorrow 9:30 PM`, or `2026-12-29 20:00`.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)
        now_ts = int(datetime.now(timezone.utc).timestamp())
        form_val = formation.value
        slots = {pos: None for pos, _, _ in FORMATIONS[form_val]}

        meta = {
            "guild_id": interaction.guild.id,
            "channel_id": interaction.channel_id,
            "created_by": interaction.user.id,
            "created_ts": now_ts,
            "formation": form_val,
            "title": title.strip(),
            "kickoff_raw": kickoff.strip(),
            "kickoff_ts": kickoff_ts,
            "reminder_3h_sent": (kickoff_ts - now_ts) <= int(2.5 * 3600),
            "slots": slots,
            "subs": [],
            "rev": 0,
        }

        embed, d_file = await build_lineup_payload(interaction.guild, meta)
        content = ping_role.mention if ping_role else None
        msg = await interaction.channel.send(
            content=content,
            embed=embed,
            file=d_file,
            view=LineupPublicView(),
        )
        set_lineup(msg.id, meta)

        builder = StaffSquadBuilderView(interaction.channel_id, msg.id, form_val)
        await interaction.followup.send(
            f"**Team Sheet Published!** (<t:{kickoff_ts}:F>)\n"
            f"Use this private panel to assign players or leave spots blank—regular members cannot see this menu.\n"
            f"Selected slot: **{builder.selected_pos}**",
            view=builder,
            ephemeral=True,
        )

    @lineup_group.command(
        name="edit",
        description="Open the private Squad Builder to add/remove players or change formation",
    )
    @app_commands.describe(sheet="Optional: pick a specific team sheet (defaults to latest in channel)")
    @app_commands.autocomplete(sheet=sheet_autocomplete)
    async def slash_edit(
        self, interaction: discord.Interaction, sheet: str | None = None
    ):
        if not is_lineup_staff(interaction.user):
            await interaction.response.send_message(
                "Only club managers and staff can edit team sheets.", ephemeral=True
            )
            return

        resolved = self._resolve_target_sheet(
            interaction.guild.id, interaction.channel_id, sheet
        )
        if not resolved:
            await interaction.response.send_message(
                "No active team sheet found. Create one first with `/lineup create`.",
                ephemeral=True,
            )
            return

        msg_id, meta = resolved
        formation = meta.get("formation", "3-5-2")
        view = StaffSquadBuilderView(meta["channel_id"], msg_id, formation)
        await interaction.response.send_message(
            f"**Private Squad Builder — {meta.get('title', 'Lineup')}**\n"
            f"Selected slot: **{view.selected_pos}** — pick a Discord member below, or click **Leave Blank / Remove**.",
            view=view,
            ephemeral=True,
        )

    @lineup_group.command(
        name="set",
        description="Assign a Discord member directly to a position on the pitch",
    )
    @app_commands.describe(
        position="Position code (e.g. GK, LCB, CAM, LS)",
        player="Discord member to place at that position",
        sheet="Optional: pick a specific team sheet (defaults to latest in channel)",
    )
    @app_commands.autocomplete(position=position_autocomplete, sheet=sheet_autocomplete)
    async def slash_set_player(
        self,
        interaction: discord.Interaction,
        position: str,
        player: discord.Member,
        sheet: str | None = None,
    ):
        if not is_lineup_staff(interaction.user):
            await interaction.response.send_message(
                "Only club managers and staff can edit team sheets.", ephemeral=True
            )
            return

        resolved = self._resolve_target_sheet(
            interaction.guild.id, interaction.channel_id, sheet
        )
        if not resolved:
            await interaction.response.send_message(
                "No active team sheet found.", ephemeral=True
            )
            return

        msg_id, meta = resolved
        pos_upper = position.strip().upper()
        valid_positions = [p for p, _, _ in FORMATIONS.get(meta.get("formation", "3-5-2"), [])]
        if pos_upper not in valid_positions:
            await interaction.response.send_message(
                f"`{pos_upper}` is not in **{meta.get('formation')}** ({', '.join(valid_positions)}).",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)
        for p_key, slot in list(meta.get("slots", {}).items()):
            if slot and slot.get("user_id") == player.id:
                meta["slots"][p_key] = None
        if player.id in meta.get("subs", []):
            meta["subs"].remove(player.id)

        meta.setdefault("slots", {})[pos_upper] = {
            "user_id": player.id,
            "display_name": player.display_name,
            "avatar_url": player.display_avatar.with_size(256).with_format("png").url,
            "status": "pending",
        }
        set_lineup(msg_id, meta)
        await refresh_public_lineup_message(
            interaction.guild, meta["channel_id"], msg_id
        )
        await interaction.followup.send(
            f"Placed **{player.display_name}** at **{pos_upper}**.", ephemeral=True
        )

    @lineup_group.command(
        name="clear",
        description="Remove a player from a position and leave it blank",
    )
    @app_commands.describe(
        position="Position to clear (or type ALL to clear every position)",
        sheet="Optional: pick a specific team sheet (defaults to latest in channel)",
    )
    @app_commands.autocomplete(position=position_autocomplete, sheet=sheet_autocomplete)
    async def slash_clear_position(
        self,
        interaction: discord.Interaction,
        position: str,
        sheet: str | None = None,
    ):
        if not is_lineup_staff(interaction.user):
            await interaction.response.send_message(
                "Only club managers and staff can edit team sheets.", ephemeral=True
            )
            return

        resolved = self._resolve_target_sheet(
            interaction.guild.id, interaction.channel_id, sheet
        )
        if not resolved:
            await interaction.response.send_message(
                "No active team sheet found.", ephemeral=True
            )
            return

        msg_id, meta = resolved
        pos_upper = position.strip().upper()
        valid_positions = [p for p, _, _ in FORMATIONS.get(meta.get("formation", "3-5-2"), [])]

        await interaction.response.defer(ephemeral=True)
        if pos_upper == "ALL":
            meta["slots"] = {p: None for p in valid_positions}
            msg_note = "Cleared all 11 positions back to blank."
        elif pos_upper in valid_positions:
            meta.setdefault("slots", {})[pos_upper] = None
            msg_note = f"Cleared **{pos_upper}** back to blank."
        else:
            await interaction.followup.send(
                f"`{pos_upper}` is not in **{meta.get('formation')}**.", ephemeral=True
            )
            return

        set_lineup(msg_id, meta)
        await refresh_public_lineup_message(
            interaction.guild, meta["channel_id"], msg_id
        )
        await interaction.followup.send(msg_note, ephemeral=True)

    @lineup_group.command(
        name="remind",
        description="Send an immediate check-in reminder with local kickoff time",
    )
    @app_commands.describe(sheet="Optional: pick a specific team sheet (defaults to latest in channel)")
    @app_commands.autocomplete(sheet=sheet_autocomplete)
    async def slash_remind(
        self, interaction: discord.Interaction, sheet: str | None = None
    ):
        if not is_lineup_staff(interaction.user):
            await interaction.response.send_message(
                "Only club managers and staff can send lineup reminders.", ephemeral=True
            )
            return

        resolved = self._resolve_target_sheet(
            interaction.guild.id, interaction.channel_id, sheet
        )
        if not resolved:
            await interaction.response.send_message(
                "No active team sheet found.", ephemeral=True
            )
            return

        msg_id, meta = resolved
        await interaction.response.defer(ephemeral=True)
        sent = await send_lineup_reminder(
            interaction.guild, msg_id, meta, is_auto=False
        )
        if sent:
            await interaction.followup.send("Sent check-in reminder.", ephemeral=True)
        else:
            await interaction.followup.send(
                "No players are assigned to that team sheet yet.", ephemeral=True
            )

    # ─────────────── 3-HOUR PRIOR AUTO-REMINDER LOOP ───────────────

    @tasks.loop(minutes=1)
    async def check_upcoming_reminders(self):
        now_ts = int(datetime.now(timezone.utc).timestamp())
        data = load_data()
        entries = list(data.get("lineups", {}).items())

        for mid, meta in entries:
            kickoff_ts = meta.get("kickoff_ts")
            if not kickoff_ts:
                continue

            # Prune old lineups > 48h past kickoff so the database stays fast
            if now_ts - kickoff_ts > 48 * 3600:
                delete_lineup(mid)
                continue

            if meta.get("reminder_3h_sent"):
                continue

            seconds_until = kickoff_ts - now_ts
            if 0 < seconds_until <= 3 * 3600:
                guild = self.bot.get_guild(meta.get("guild_id", 0))
                if guild is None:
                    continue
                # Verify message still exists before pinging
                channel = guild.get_channel(meta.get("channel_id", 0))
                if channel is None:
                    continue
                try:
                    await channel.fetch_message(int(mid))
                except discord.NotFound:
                    delete_lineup(mid)
                    continue
                except discord.HTTPException:
                    continue

                await send_lineup_reminder(guild, mid, meta, is_auto=True)
                meta["reminder_3h_sent"] = True
                set_lineup(mid, meta)

    @check_upcoming_reminders.before_loop
    async def before_check_upcoming_reminders(self):
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot):
    await bot.add_cog(LineupSystem(bot))
