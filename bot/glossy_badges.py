"""Exact 40 glossy 3D badge templates extracted verbatim from the user-supplied design sheet.

Every badge is stored as a spotless, transparent RGBA PNG in `assets/glossy_badges/<key>.png`
so Telegram receives the EXACT original artwork with zero design changes.
"""
from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw

from .renderer import RenderedEmoji

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets" / "glossy_badges"
TILE_SIZE = 100


@dataclass(frozen=True)
class GlossyBadge:
    key: str
    emoji: str
    label_en: str
    label_am: str


GLOSSY_BADGES: tuple[GlossyBadge, ...] = (
    # Row 1
    GlossyBadge("live", "🔴", "LIVE", "ቀጥታ"),
    GlossyBadge("breaking", "📣", "BREAKING", "ሰበር ዜና"),
    GlossyBadge("update", "🔄", "UPDATE", "አፕዴት"),
    GlossyBadge("news", "📰", "NEWS", "ዜና"),
    GlossyBadge("alert", "⚠️", "ALERT", "ማስጠንቀቂያ"),
    GlossyBadge("urgent", "🚨", "URGENT", "አስቸኳይ"),
    # Row 2
    GlossyBadge("announcement", "📢", "ANNOUNCE", "ማስታወቂያ"),
    GlossyBadge("trending", "📈", "TRENDING", "ተወዳጅ"),
    GlossyBadge("sale", "🛒", "SALE", "ቅናሽ"),
    GlossyBadge("new", "⭐", "NEW", "አዲስ"),
    GlossyBadge("price", "🏷️", "PRICE", "ዋጋ"),
    GlossyBadge("discount", "💯", "DISCOUNT %", "ቅናሽ %"),
    # Row 3
    GlossyBadge("offer", "🎁", "OFFER", "ልዩ ቅናሽ"),
    GlossyBadge("sold", "✅", "SOLD", "ተሽጧል"),
    GlossyBadge("available", "☑️", "AVAILABLE", "አለ / ይገኛል"),
    GlossyBadge("out_of_stock", "❌", "OUT OF STOCK", "አልቋል"),
    GlossyBadge("welcome", "👋", "WELCOME", "እንኳን ደህና መጡ"),
    GlossyBadge("join_us", "👥", "JOIN US", "ይቀላቀሉን"),
    # Row 4
    GlossyBadge("follow", "➕", "FOLLOW", "ይከተሉን"),
    GlossyBadge("subscribe", "🔔", "SUBSCRIBE", "ሰብስክራይብ"),
    GlossyBadge("share", "↪️", "SHARE", "አጋራ"),
    GlossyBadge("thank_you", "❤️", "THANK YOU", "አመሰግናለሁ"),
    GlossyBadge("admin", "👑", "ADMIN", "አድሚን"),
    GlossyBadge("official", "✔️", "OFFICIAL", "ኦፊሴላዊ"),
    # Row 5
    GlossyBadge("tech", "💻", "TECH", "ቴክኖሎጂ"),
    GlossyBadge("online", "📶", "ONLINE", "ኦንላይን"),
    GlossyBadge("download", "⬇️", "DOWNLOAD", "አውርድ"),
    GlossyBadge("free", "🎁", "FREE", "ነፃ"),
    GlossyBadge("premium", "👑", "PREMIUM", "ፕሪሚየም"),
    GlossyBadge("new_drop", "🚀", "NEW DROP", "አዲስ የገባ"),
    # Row 6
    GlossyBadge("software", "⚙️", "SOFTWARE", "ሶፍትዌር"),
    GlossyBadge("ai", "🤖", "AI", "AI"),
    GlossyBadge("vip", "👑", "VIP", "VIP"),
    GlossyBadge("dm_us", "✈️", "DM US", "ያናግሩን"),
    GlossyBadge("coming_soon", "🕒", "COMING SOON", "በቅርቡ"),
    GlossyBadge("exclusive", "⭐", "EXCLUSIVE", "ልዩ እትም"),
    # Row 7
    GlossyBadge("limited", "⏳", "LIMITED", "ውስን እትም"),
    GlossyBadge("open", "🟢", "OPEN", "ክፍት ነው"),
    GlossyBadge("closed", "🔒", "CLOSED", "ዝግ ነው"),
    GlossyBadge("success", "✅", "SUCCESS", "ተሳክቷል"),
)

GLOSSY_BADGE_MAP: dict[str, GlossyBadge] = {b.key: b for b in GLOSSY_BADGES}


def load_badge_rgba(key: str) -> Image.Image:
    path = ASSETS_DIR / f"{key}.png"
    if not path.exists():
        raise FileNotFoundError(f"Glossy badge asset missing: {key}")
    return Image.open(path).convert("RGBA")


def render_badge_preview(key: str) -> bytes:
    """Render exact glossy 3D badge centered on a clean dark Telegram-style card PNG."""
    badge = load_badge_rgba(key)
    cw, ch = 560, 260
    card = Image.new("RGBA", (cw, ch), (17, 24, 39, 255))
    d = ImageDraw.Draw(card)
    d.rounded_rectangle((6, 6, cw - 7, ch - 7), radius=28, fill=(24, 34, 52, 255), outline=(51, 65, 85, 255), width=2)
    # Scale up crisply preserving aspect ratio
    max_w, max_h = cw - 76, ch - 56
    ratio = min(max_w / badge.width, max_h / badge.height)
    nw = max(1, int(round(badge.width * ratio)))
    nh = max(1, int(round(badge.height * ratio)))
    resized = badge.resize((nw, nh), Image.Resampling.LANCZOS)
    card.alpha_composite(resized, ((cw - nw) // 2, (ch - nh) // 2))
    buf = io.BytesIO()
    card.convert("RGB").save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def slice_badge_tiles(key: str, tiles: int = 2) -> list[RenderedEmoji]:
    """Slice an exact glossy badge into `tiles` seamless 100×100 transparent static custom emoji tiles."""
    badge_meta = GLOSSY_BADGE_MAP[key]
    n_tiles = max(1, min(3, int(tiles)))
    src = load_badge_rgba(key)
    tw, th = n_tiles * TILE_SIZE, TILE_SIZE
    canvas = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    # Keep tiny 2px vertical margin so rounded shadows never clip at Telegram tile borders
    ratio = min((tw - 4) / src.width, (th - 4) / src.height)
    nw = max(1, int(round(src.width * ratio)))
    nh = max(1, int(round(src.height * ratio)))
    resized = src.resize((nw, nh), Image.Resampling.LANCZOS)
    canvas.alpha_composite(resized, ((tw - nw) // 2, (th - nh) // 2))

    out: list[RenderedEmoji] = []
    for i in range(n_tiles):
        crop = canvas.crop((i * TILE_SIZE, 0, (i + 1) * TILE_SIZE, TILE_SIZE))
        buf = io.BytesIO()
        crop.save(buf, format="WEBP", lossless=False, quality=92, method=4)
        data = buf.getvalue()
        if len(data) > 62000:
            buf = io.BytesIO()
            crop.save(buf, format="WEBP", lossless=False, quality=80, method=4)
            data = buf.getvalue()
        out.append(
            RenderedEmoji(
                filename=f"{key}_{i + 1}.webp",
                data=data,
                sticker_format="static",
                alt=badge_meta.emoji,
                label=f"{key}_{i + 1}",
            )
        )
    return out


def render_all_glossy_tiles(tiles_per_badge: int = 2) -> list[RenderedEmoji]:
    """Render all 40 exact glossy badges into one pack (40 × 2 = 80 seamless custom emoji tiles!)."""
    all_tiles: list[RenderedEmoji] = []
    for b in GLOSSY_BADGES:
        all_tiles.extend(slice_badge_tiles(b.key, tiles=tiles_per_badge))
    return all_tiles


# Exact editable Studio presets matching every single glossy badge so tapping "Edit Text"
# keeps the badge's visual style, color, font, animation & vector FX!
# Format: key -> (style, color, font, animation, fx)
GLOSSY_EDIT_PRESETS: dict[str, tuple[str, str, str, str, str]] = {
    "live": ("pill", "red", "impact", "pulse", "live_dot"),
    "breaking": ("stripe", "crimson", "impact", "shimmer", "breaking_bars"),
    "update": ("dashed", "blue", "geo", "sheen", "update_sync"),
    "news": ("double", "black", "impact", "sheen", "breaking_bars"),
    "alert": ("square", "gold", "impact", "pulse", "urgent_alert"),
    "urgent": ("square", "red", "impact", "glitch", "urgent_alert"),
    "announcement": ("pill", "emerald", "bold", "shimmer", "join_arrow"),
    "trending": ("banner3d", "purple", "akira", "pulse", "new_burst"),
    "sale": ("ticket", "red", "impact", "sheen", "sale_slash"),
    "new": ("chatbubble", "emerald", "impact", "drift", "new_burst"),
    "price": ("pill", "blue", "impact", "glow", "sale_slash"),
    "discount": ("ticket", "purple", "impact", "sheen", "sale_slash"),
    "offer": ("banner3d", "sunset", "impact", "pulse", "hot_flame"),
    "sold": ("pill", "emerald", "bold", "glow", "verified_seal"),
    "available": ("pill", "blue", "bold", "glow", "verified_seal"),
    "out_of_stock": ("stripe", "black", "impact", "fade", "urgent_alert"),
    "welcome": ("pill", "emerald", "rounded", "drift", "welcome_sparkles"),
    "join_us": ("chatbubble", "blue", "bold", "sway", "join_arrow"),
    "follow": ("pill", "purple", "bold", "drift", "join_arrow"),
    "subscribe": ("pill", "red", "bold", "pulse", "new_burst"),
    "share": ("pill", "blue", "bold", "sheen", "join_arrow"),
    "thank_you": ("pill", "emerald", "rounded", "glow", "welcome_sparkles"),
    "admin": ("luxury", "black", "akira", "glow", "vip_crown"),
    "official": ("double", "blue", "serif", "glow", "official_crest"),
    "tech": ("stripe", "emerald", "geo", "sheen", "pro_circuit"),
    "online": ("pill", "blue", "bold", "pulse", "live_dot"),
    "download": ("pill", "purple", "impact", "drift", "drop_splash"),
    "free": ("pill", "gold", "impact", "shimmer", "new_burst"),
    "premium": ("luxury", "black", "akira", "glow", "king_tiara"),
    "new_drop": ("shield", "emerald", "impact", "glow", "drop_splash"),
    "software": ("dashed", "blue", "geo", "sheen", "update_sync"),
    "ai": ("stripe", "purple", "akira", "shimmer", "pro_circuit"),
    "vip": ("luxury", "gold", "akira", "glow", "vip_crown"),
    "dm_us": ("chatbubble", "emerald", "bold", "sway", "join_arrow"),
    "coming_soon": ("glass", "purple", "akira", "fade", "soon_clock"),
    "exclusive": ("banner3d", "red", "akira", "shimmer", "diamond_crest"),
    "limited": ("ribbon", "crimson", "impact", "fade", "limited_seal"),
    "open": ("rounded", "emerald", "bold", "breathe", "open_marquee"),
    "closed": ("square", "black", "impact", "fade", "urgent_alert"),
    "success": ("pill", "emerald", "bold", "glow", "verified_seal"),
}


def badge_to_render_options(key: str, lang: str = "en"):
    from .presets import ETHIOPIC_FONT_KEYS, RenderOptions

    meta = GLOSSY_BADGE_MAP[key]
    style, color, font, anim, fx = GLOSSY_EDIT_PRESETS.get(key, ("pill", "diamond", "bold", "shimmer", ""))
    txt = meta.label_am if lang == "am" else meta.label_en
    if lang in ("am", "ti"):
        use_font = font if font in ETHIOPIC_FONT_KEYS else "geez_futura"
    elif lang in ("ar", "fa", "zh", "hi", "ru"):
        use_font = "bold"
    else:
        use_font = font if font not in ETHIOPIC_FONT_KEYS else "impact"
    return RenderOptions(
        text=txt,
        mode="banner",
        style=style,
        color=color,
        font=use_font,
        fmt="tgs",
        animation=anim,
        lines=1,
        template_fx=fx,
    )
