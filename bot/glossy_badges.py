"""Unified 3D badge templates (40 Free + 35 Luxury Premium = 75 exact transparent PNG templates).

Every badge lives as a spotless, silky-smooth 4x anti-aliased RGBA PNG:
- Free templates: `assets/glossy_badges/<key>.png` (id: `f_<key>`)
- Premium templates: `assets/premium_badges/<key>.png` (id: `p_<key>`)
"""
from __future__ import annotations

import io
import json
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from .bidi_text import shape_for_render
from .fonts import FontManager
from .renderer import RenderedEmoji
from .text_engine import TextStyleSpec, render_styled_text_layer, split_balanced_lines

ASSETS_ROOT = Path(__file__).resolve().parent.parent / "assets"
FREE_DIR = ASSETS_ROOT / "glossy_badges"
PREMIUM_DIR = ASSETS_ROOT / "premium_badges"
FREE_BLANK_DIR = ASSETS_ROOT / "glossy_blank"
PREMIUM_BLANK_DIR = ASSETS_ROOT / "premium_blank"
ZONES_PATH = ASSETS_ROOT / "badge_text_zones.json"
TILE_SIZE = 100
_ZONES_CACHE: dict[str, dict] | None = None


def _get_zones() -> dict[str, dict]:
    global _ZONES_CACHE
    if _ZONES_CACHE is None:
        _ZONES_CACHE = json.loads(ZONES_PATH.read_text(encoding="utf-8")) if ZONES_PATH.exists() else {}
    return _ZONES_CACHE


@dataclass(frozen=True)
class GlossyBadge:
    bid: str         # unique id: "f_<key>" or "p_<key>"
    key: str         # filename stem
    emoji: str
    label_en: str
    label_am: str
    is_premium: bool = False
    featured: bool = False

    @property
    def image_path(self) -> Path:
        return (PREMIUM_DIR if self.is_premium else FREE_DIR) / f"{self.key}.png"

    @property
    def blank_path(self) -> Path:
        return (PREMIUM_BLANK_DIR if self.is_premium else FREE_BLANK_DIR) / f"{self.key}.webp"


FREE_BADGES: tuple[GlossyBadge, ...] = (
    GlossyBadge("f_live", "live", "🔴", "LIVE", "ቀጥታ"),
    GlossyBadge("f_breaking", "breaking", "📣", "BREAKING", "ሰበር ዜና"),
    GlossyBadge("f_update", "update", "🔄", "UPDATE", "አፕዴት"),
    GlossyBadge("f_news", "news", "📰", "NEWS", "ዜና"),
    GlossyBadge("f_alert", "alert", "⚠️", "ALERT", "ማስጠንቀቂያ"),
    GlossyBadge("f_urgent", "urgent", "🚨", "URGENT", "አስቸኳይ"),
    GlossyBadge("f_announcement", "announcement", "📢", "ANNOUNCE", "ማስታወቂያ"),
    GlossyBadge("f_trending", "trending", "📈", "TRENDING", "ተወዳጅ"),
    GlossyBadge("f_sale", "sale", "🛒", "SALE", "ቅናሽ"),
    GlossyBadge("f_new", "new", "⭐", "NEW", "አዲስ"),
    GlossyBadge("f_price", "price", "🏷️", "PRICE", "ዋጋ"),
    GlossyBadge("f_discount", "discount", "💯", "DISCOUNT %", "ቅናሽ %"),
    GlossyBadge("f_offer", "offer", "🎁", "OFFER", "ልዩ ቅናሽ"),
    GlossyBadge("f_sold", "sold", "✅", "SOLD", "ተሽጧል"),
    GlossyBadge("f_available", "available", "☑️", "AVAILABLE", "አለ / ይገኛል"),
    GlossyBadge("f_out_of_stock", "out_of_stock", "❌", "OUT OF STOCK", "አልቋል"),
    GlossyBadge("f_welcome", "welcome", "👋", "WELCOME", "ሰላም"),
    GlossyBadge("f_join_us", "join_us", "👥", "JOIN US", "ይቀላቀሉን"),
    GlossyBadge("f_follow", "follow", "➕", "FOLLOW", "ይከተሉን"),
    GlossyBadge("f_subscribe", "subscribe", "🔔", "SUBSCRIBE", "ሰብስክራይብ"),
    GlossyBadge("f_share", "share", "↪️", "SHARE", "አጋራ"),
    GlossyBadge("f_thank_you", "thank_you", "❤️", "THANK YOU", "አመሰግናለሁ"),
    GlossyBadge("f_admin", "admin", "👑", "ADMIN", "አድሚን"),
    GlossyBadge("f_official", "official", "✔️", "OFFICIAL", "ኦፊሴላዊ"),
    GlossyBadge("f_tech", "tech", "💻", "TECH", "ቴክኖሎጂ"),
    GlossyBadge("f_online", "online", "📶", "ONLINE", "ኦንላይን"),
    GlossyBadge("f_download", "download", "⬇️", "DOWNLOAD", "አውርድ"),
    GlossyBadge("f_free", "free", "🎁", "FREE", "ነፃ"),
    GlossyBadge("f_premium", "premium", "👑", "PREMIUM", "ፕሪሚየም"),
    GlossyBadge("f_new_drop", "new_drop", "🚀", "NEW DROP", "አዲስ የገባ"),
    GlossyBadge("f_software", "software", "⚙️", "SOFTWARE", "ሶፍትዌር"),
    GlossyBadge("f_ai", "ai", "🤖", "AI", "AI"),
    GlossyBadge("f_vip", "vip", "👑", "VIP", "VIP"),
    GlossyBadge("f_dm_us", "dm_us", "✈️", "DM US", "ያናግሩን"),
    GlossyBadge("f_coming_soon", "coming_soon", "🕒", "COMING SOON", "በቅርቡ"),
    GlossyBadge("f_exclusive", "exclusive", "⭐", "EXCLUSIVE", "ልዩ እትም"),
    GlossyBadge("f_limited", "limited", "⏳", "LIMITED", "ውስን እትም"),
    GlossyBadge("f_open", "open", "🟢", "OPEN", "ክፍት ነው"),
    GlossyBadge("f_closed", "closed", "⛔", "CLOSED", "ዝግ ነው"),
    GlossyBadge("f_success", "success", "✅", "SUCCESS", "ተሳክቷል"),
)

PREMIUM_BADGES: tuple[GlossyBadge, ...] = (
    GlossyBadge("p_vip", "vip", "👑", "VIP", "VIP", is_premium=True, featured=True),
    GlossyBadge("p_premium", "premium", "💎", "PREMIUM", "ፕሪሚየም", is_premium=True),
    GlossyBadge("p_exclusive", "exclusive", "💜", "EXCLUSIVE", "ልዩ እትም", is_premium=True),
    GlossyBadge("p_special_offer", "special_offer", "🎁", "SPECIAL OFFER", "ልዩ ቅናሽ", is_premium=True),
    GlossyBadge("p_limited_time", "limited_time", "⏱️", "LIMITED TIME", "ውስን ጊዜ", is_premium=True),
    GlossyBadge("p_top_quality", "top_quality", "⭐", "TOP QUALITY", "ከፍተኛ ጥራት", is_premium=True),
    GlossyBadge("p_pro", "pro", "💠", "PRO", "PRO", is_premium=True),
    GlossyBadge("p_best_choice", "best_choice", "👍", "BEST CHOICE", "ምርጥ ምርጫ", is_premium=True),
    GlossyBadge("p_trending", "trending", "🔥", "TRENDING", "ተወዳጅ", is_premium=True),
    GlossyBadge("p_featured", "featured", "🌟", "FEATURED", "የተመረጠ", is_premium=True),
    GlossyBadge("p_new_update", "new_update", "🚀", "NEW UPDATE", "አዲስ አፕዴት", is_premium=True),
    GlossyBadge("p_super_deal", "super_deal", "💯", "SUPER DEAL", "ምርጥ ዋጋ", is_premium=True),
    GlossyBadge("p_subscribe", "subscribe", "🔔", "SUBSCRIBE", "ሰብስክራይብ", is_premium=True),
    GlossyBadge("p_follow", "follow", "➕", "FOLLOW", "ይከተሉን", is_premium=True),
    GlossyBadge("p_join_now", "join_now", "👥", "JOIN NOW", "አሁን ይቀላቀሉ", is_premium=True),
    GlossyBadge("p_thank_you", "thank_you", "❤️", "THANK YOU", "አመሰግናለሁ", is_premium=True),
    GlossyBadge("p_channel", "channel", "📢", "CHANNEL", "ቻናል", is_premium=True),
    GlossyBadge("p_official", "official", "✔️", "OFFICIAL", "ኦፊሴላዊ", is_premium=True),
    GlossyBadge("p_shop_now", "shop_now", "🛒", "SHOP NOW", "አሁን ይግዙ", is_premium=True),
    GlossyBadge("p_discount", "discount", "🏷️", "DISCOUNT", "ቅናሽ", is_premium=True),
    GlossyBadge("p_sale", "sale", "🔥", "SALE", "ቅናሽ", is_premium=True),
    GlossyBadge("p_free", "free", "🎁", "FREE", "ነፃ", is_premium=True),
    GlossyBadge("p_giveaway", "giveaway", "🎉", "GIVEAWAY", "ስጦታ", is_premium=True),
    GlossyBadge("p_dont_miss", "dont_miss", "⚠️", "DON'T MISS", "አያምልጥዎ", is_premium=True),
    GlossyBadge("p_welcome", "welcome", "👋", "WELCOME", "ሰላም", is_premium=True),
    GlossyBadge("p_good_news", "good_news", "📣", "GOOD NEWS", "መልካም ዜና", is_premium=True),
    GlossyBadge("p_update", "update", "🔄", "UPDATE", "አፕዴት", is_premium=True),
    GlossyBadge("p_notice", "notice", "📌", "NOTICE", "ማሳሰቢያ", is_premium=True),
    GlossyBadge("p_alert", "alert", "🚨", "ALERT", "ማስጠንቀቂያ", is_premium=True),
    GlossyBadge("p_important", "important", "❗", "IMPORTANT", "አስፈላጊ", is_premium=True),
    GlossyBadge("p_coming_soon", "coming_soon", "🚀", "COMING SOON", "በቅርቡ", is_premium=True),
    GlossyBadge("p_join_us", "join_us", "✈️", "JOIN US", "ይቀላቀሉን", is_premium=True),
    GlossyBadge("p_dm_us", "dm_us", "💬", "DM US", "ያናግሩን", is_premium=True),
    GlossyBadge("p_stay_tuned", "stay_tuned", "🕒", "STAY TUNED", "ይጠብቁን", is_premium=True),
    GlossyBadge("p_thanks", "thanks", "❤️", "THANKS", "እናመሰግናለን", is_premium=True),
)

GLOSSY_BADGES: tuple[GlossyBadge, ...] = FREE_BADGES + PREMIUM_BADGES
GLOSSY_BADGE_MAP: dict[str, GlossyBadge] = {b.bid: b for b in GLOSSY_BADGES}
# Keep raw key lookups as fallback for old messages created before unification
_KEY_FALLBACK: dict[str, GlossyBadge] = {b.key: b for b in FREE_BADGES}


def resolve_badge(bid_or_key: str) -> GlossyBadge | None:
    return GLOSSY_BADGE_MAP.get(bid_or_key) or _KEY_FALLBACK.get(bid_or_key)


def load_badge_rgba(bid_or_key: str) -> Image.Image:
    meta = resolve_badge(bid_or_key)
    if not meta or not meta.image_path.exists():
        raise FileNotFoundError(f"Badge asset missing: {bid_or_key}")
    return Image.open(meta.image_path).convert("RGBA")


def _split_badge_lines(text: str, fonts: FontManager, font_key: str, box_w: float, box_h: float) -> list[str]:
    return split_balanced_lines(text, fonts, font_key, box_w, box_h, max_lines=2, line_gap_ratio=0.10)


def render_custom_badge_rgba(bid_or_key: str, text: str, fonts: FontManager) -> Image.Image:
    """Paint user's custom text directly onto the exact blank 3D glossy badge base using the shared text_engine."""
    meta = resolve_badge(bid_or_key)
    if not meta:
        raise FileNotFoundError(f"Unknown badge: {bid_or_key}")
    base_file = meta.blank_path if meta.blank_path.exists() else meta.image_path
    base = Image.open(base_file).convert("RGBA")
    zone = _get_zones().get(meta.bid) or {
        "box": [0.12, 0.27, 0.65, 0.78],
        "mode": "white",
        "font_key": "impact",
        "font_weight": "bold",
        "angle": 4.0,
        "shear": 0.14,
        "letter_spacing": 0.015,
        "stroke_ratio": 0.032,
        "shadow_alpha": 140,
        "extrude_steps": 0,
        "min_font_size": 10,
        "max_font_size": 220,
        "align": "center",
        "safe_pad_x": 0.04,
        "safe_pad_y": 0.06,
        "fill_top": [255, 255, 255],
        "fill_bot": [232, 238, 248],
        "shadow": [10, 14, 24],
    }

    x0f, y0f, x1f, y1f = zone["box"]
    bw, bh = base.size
    bx0, by0 = int(round(bw * x0f)), int(round(bh * y0f))
    bx1, by1 = int(round(bw * x1f)), int(round(bh * y1f))
    zw, zh = max(24, bx1 - bx0), max(18, by1 - by0)

    raw_text = (text or "").strip()[:40] or meta.label_en
    is_dark = zone.get("mode") == "dark"
    spec = TextStyleSpec(
        font_key=str(zone.get("font_key", "impact")),
        font_weight=str(zone.get("font_weight", "bold")),
        uppercase=False,  # Always preserve user's uppercase, lowercase & mixed-case text!
        letter_spacing=float(zone.get("letter_spacing", 0.015)),
        fill_top=tuple(int(c) for c in zone.get("fill_top", [255, 255, 255])),
        fill_bot=tuple(int(c) for c in zone.get("fill_bot", [232, 238, 248])),
        stroke_rgb=tuple(int(c) for c in zone.get("shadow", [10, 14, 24])),
        stroke_ratio=float(zone.get("stroke_ratio", 0.0 if is_dark else 0.032)),
        shadow_rgb=tuple(int(c) for c in zone.get("shadow", [10, 14, 24])),
        shadow_alpha=int(zone.get("shadow_alpha", 0 if is_dark else 140)),
        shadow_offset=(0.03, 0.055),
        shadow_blur=0.05,
        extrude_steps=int(zone.get("extrude_steps", 0)),
        shear_x=float(zone.get("shear", 0.14)),
        angle_deg=float(zone.get("angle", 4.0)),
        align=str(zone.get("align", "center")),
        min_font_size=int(zone.get("min_font_size", 10)),
        max_font_size=int(zone.get("max_font_size", 220)),
        line_gap_ratio=0.10,
        safe_pad_x=float(zone.get("safe_pad_x", 0.04)),
        safe_pad_y=float(zone.get("safe_pad_y", 0.06)),
        gloss_highlight=not is_dark,
        is_dark_text=is_dark,
        max_lines=2,
    )

    small, _ = render_styled_text_layer(fonts, raw_text, zw, zh, spec, ss=3)
    # Mathematically center tight ink layer inside the exact text-safe zone!
    px = max(0, min(bw - small.width, (bx0 + bx1 - small.width) // 2))
    py = max(0, min(bh - small.height, (by0 + by1 - small.height) // 2))
    base.alpha_composite(small, (px, py))
    return base


def _rgba_to_card_png(badge: Image.Image) -> bytes:
    cw, ch = 560, 260
    card = Image.new("RGBA", (cw, ch), (17, 24, 39, 255))
    d = ImageDraw.Draw(card)
    d.rounded_rectangle((6, 6, cw - 7, ch - 7), radius=28, fill=(24, 34, 52, 255), outline=(51, 65, 85, 255), width=2)
    max_w, max_h = cw - 76, ch - 56
    ratio = min(max_w / badge.width, max_h / badge.height)
    nw = max(1, int(round(badge.width * ratio)))
    nh = max(1, int(round(badge.height * ratio)))
    resized = badge.resize((nw, nh), Image.Resampling.LANCZOS)
    card.alpha_composite(resized, ((cw - nw) // 2, (ch - nh) // 2))
    buf = io.BytesIO()
    card.convert("RGB").save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _slice_rgba_to_tiles(src: Image.Image, prefix: str, alt_emoji: str, tiles: int = 2) -> list[RenderedEmoji]:
    n_tiles = max(1, min(3, int(tiles)))
    tw, th = n_tiles * TILE_SIZE, TILE_SIZE
    canvas = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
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
                filename=f"{prefix}_{i + 1}.webp",
                data=data,
                sticker_format="static",
                alt=alt_emoji,
                label=f"{prefix}_{i + 1}",
            )
        )
    return out


def render_custom_badge_preview(bid_or_key: str, text: str, fonts: FontManager) -> bytes:
    """Render exact 3D badge with user's custom text onto a sleek dark Telegram preview card."""
    return _rgba_to_card_png(render_custom_badge_rgba(bid_or_key, text, fonts))


def slice_custom_badge_tiles(bid_or_key: str, text: str, fonts: FontManager, tiles: int = 2) -> list[RenderedEmoji]:
    """Slice a custom-text exact 3D badge into `tiles` seamless 100×100 transparent static emoji tiles."""
    badge_meta = resolve_badge(bid_or_key)
    if not badge_meta:
        raise FileNotFoundError(f"Unknown badge: {bid_or_key}")
    rgba = render_custom_badge_rgba(badge_meta.bid, text, fonts)
    return _slice_rgba_to_tiles(rgba, f"{badge_meta.bid}_c", badge_meta.emoji, tiles=tiles)


def render_badge_preview(bid_or_key: str) -> bytes:
    """Render exact 3D badge centered on a sleek dark Telegram-style card PNG."""
    return _rgba_to_card_png(load_badge_rgba(bid_or_key))


def slice_badge_tiles(bid_or_key: str, tiles: int = 2) -> list[RenderedEmoji]:
    """Slice an exact 3D badge into `tiles` seamless 100×100 transparent static custom emoji tiles."""
    badge_meta = resolve_badge(bid_or_key)
    if not badge_meta:
        raise FileNotFoundError(f"Unknown badge: {bid_or_key}")
    src = Image.open(badge_meta.image_path).convert("RGBA")
    return _slice_rgba_to_tiles(src, badge_meta.bid, badge_meta.emoji, tiles=tiles)


# Editable Studio presets matching every Free & Premium badge so "Edit Text" preserves the vibe!
GLOSSY_EDIT_PRESETS: dict[str, tuple[str, str, str, str, str]] = {
    "live": ("pill", "red", "impact", "pulse", "live_dot"),
    "breaking": ("stripe", "crimson", "impact", "shimmer", "breaking_bars"),
    "update": ("dashed", "blue", "geo", "sheen", "update_sync"),
    "news": ("double", "black", "impact", "sheen", "breaking_bars"),
    "alert": ("square", "gold", "impact", "pulse", "urgent_alert"),
    "urgent": ("square", "red", "impact", "glitch", "urgent_alert"),
    "announcement": ("pill", "emerald", "bold", "shimmer", "join_arrow"),
    "trending": ("banner3d", "purple", "akira", "pulse", "hot_flame"),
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
    "join_now": ("chatbubble", "blue", "bold", "sway", "join_arrow"),
    "follow": ("pill", "purple", "bold", "drift", "join_arrow"),
    "subscribe": ("pill", "red", "bold", "pulse", "new_burst"),
    "share": ("pill", "blue", "bold", "sheen", "join_arrow"),
    "thank_you": ("pill", "emerald", "rounded", "glow", "welcome_sparkles"),
    "thanks": ("luxury", "black", "rounded", "glow", "welcome_sparkles"),
    "admin": ("luxury", "black", "akira", "glow", "vip_crown"),
    "official": ("double", "blue", "serif", "glow", "official_crest"),
    "tech": ("stripe", "emerald", "geo", "sheen", "pro_circuit"),
    "online": ("pill", "blue", "bold", "pulse", "live_dot"),
    "download": ("pill", "purple", "impact", "drift", "drop_splash"),
    "free": ("pill", "gold", "impact", "shimmer", "new_burst"),
    "premium": ("luxury", "black", "akira", "glow", "king_tiara"),
    "new_drop": ("shield", "emerald", "impact", "glow", "drop_splash"),
    "new_update": ("shield", "blue", "impact", "glow", "drop_splash"),
    "software": ("dashed", "blue", "geo", "sheen", "update_sync"),
    "ai": ("stripe", "purple", "akira", "shimmer", "pro_circuit"),
    "vip": ("luxury", "gold", "akira", "glow", "vip_crown"),
    "dm_us": ("chatbubble", "emerald", "bold", "sway", "join_arrow"),
    "coming_soon": ("glass", "purple", "akira", "fade", "soon_clock"),
    "exclusive": ("banner3d", "purple", "akira", "shimmer", "diamond_crest"),
    "limited": ("ribbon", "crimson", "impact", "fade", "limited_seal"),
    "limited_time": ("luxury", "black", "akira", "pulse", "soon_clock"),
    "special_offer": ("luxury", "gold", "impact", "pulse", "hot_flame"),
    "top_quality": ("luxury", "black", "akira", "glow", "best_trophy"),
    "pro": ("stripe", "blue", "akira", "sheen", "pro_circuit"),
    "best_choice": ("luxury", "gold", "impact", "pulse", "best_trophy"),
    "featured": ("pill", "emerald", "akira", "glow", "best_trophy"),
    "super_deal": ("banner3d", "crimson", "impact", "pulse", "hot_flame"),
    "channel": ("pill", "emerald", "impact", "shimmer", "join_arrow"),
    "shop_now": ("luxury", "gold", "impact", "sheen", "sale_slash"),
    "giveaway": ("banner3d", "purple", "impact", "shimmer", "new_burst"),
    "dont_miss": ("square", "gold", "impact", "pulse", "urgent_alert"),
    "good_news": ("luxury", "blue", "impact", "shimmer", "breaking_bars"),
    "notice": ("luxury", "emerald", "impact", "fade", "official_crest"),
    "important": ("ribbon", "crimson", "impact", "pulse", "urgent_alert"),
    "stay_tuned": ("luxury", "gold", "impact", "fade", "soon_clock"),
    "open": ("rounded", "emerald", "bold", "breathe", "open_marquee"),
    "closed": ("square", "black", "impact", "fade", "urgent_alert"),
    "success": ("pill", "emerald", "bold", "glow", "verified_seal"),
}


def badge_to_render_options(bid_or_key: str, lang: str = "en"):
    from .presets import ETHIOPIC_FONT_KEYS, RenderOptions

    meta = resolve_badge(bid_or_key)
    if not meta:
        raise FileNotFoundError(f"Unknown badge: {bid_or_key}")
    style, color, font, anim, fx = GLOSSY_EDIT_PRESETS.get(meta.key, ("pill", "diamond", "bold", "shimmer", ""))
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
