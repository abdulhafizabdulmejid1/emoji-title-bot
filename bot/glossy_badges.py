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
from .renderer import RenderedEmoji, _draw_runs_mask, _fit_font_size, _measure_line_bounds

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


def _is_upright_script(text: str) -> bool:
    for ch in text:
        cp = ord(ch)
        # Ethiopic, Arabic/Persian, Devanagari, CJK keep upright strokes for crisp legibility
        if (
            0x1200 <= cp <= 0x137F
            or 0x0600 <= cp <= 0x06FF
            or 0x0750 <= cp <= 0x077F
            or 0x0900 <= cp <= 0x097F
            or 0x4E00 <= cp <= 0x9FFF
        ):
            return True
    return False


def _split_badge_lines(text: str, fonts: FontManager, font_key: str, box_w: float, box_h: float) -> list[str]:
    clean = " ".join(text.replace("|", "\n").splitlines()).strip()
    if "|" in text or "\n" in text:
        parts = [p.strip() for p in text.replace("|", "\n").splitlines() if p.strip()]
        if parts:
            if len(parts) > 2:
                return [parts[0], " ".join(parts[1:])]
            return parts
    if not clean:
        return ["TEXT"]
    single = [clean]
    if " " not in clean:
        return single
    words = clean.split()
    if len(words) < 2:
        return single
    # Compare 1-line vs balanced 2-line fit; prefer 2 lines if text fits noticeably larger!
    sz1 = _fit_font_size(fonts, single, font_key, box_w, box_h, line_gap_ratio=0.10)
    best_split = single
    best_sz = sz1
    for cut in range(1, len(words)):
        pair = [" ".join(words[:cut]), " ".join(words[cut:])]
        sz2 = _fit_font_size(fonts, pair, font_key, box_w, box_h, line_gap_ratio=0.10)
        if sz2 > best_sz * 1.18:
            best_sz = sz2
            best_split = pair
    return best_split


def _make_vgrad_rgba(w: int, h: int, top_rgb: tuple[int, int, int], bot_rgb: tuple[int, int, int]) -> Image.Image:
    grad = Image.new("RGBA", (w, h))
    px = []
    for y in range(h):
        t = y / max(1, h - 1)
        # Slight glossy top-heavy curve
        t_s = t * t * (3.0 - 2.0 * t)
        r = int(round(top_rgb[0] + (bot_rgb[0] - top_rgb[0]) * t_s))
        g = int(round(top_rgb[1] + (bot_rgb[1] - top_rgb[1]) * t_s))
        b = int(round(top_rgb[2] + (bot_rgb[2] - top_rgb[2]) * t_s))
        px.append((r, g, b, 255))
    col = Image.new("RGBA", (1, h))
    col.putdata(px)
    return col.resize((w, h), Image.Resampling.NEAREST)


def render_custom_badge_rgba(bid_or_key: str, text: str, fonts: FontManager) -> Image.Image:
    """Paint user's custom text directly onto the exact blank 3D glossy badge base."""
    from .presets import default_font_for_text

    meta = resolve_badge(bid_or_key)
    if not meta:
        raise FileNotFoundError(f"Unknown badge: {bid_or_key}")
    base_file = meta.blank_path if meta.blank_path.exists() else meta.image_path
    base = Image.open(base_file).convert("RGBA")
    zone = _get_zones().get(meta.bid) or {
        "box": [0.12, 0.27, 0.65, 0.78],
        "mode": "white",
        "angle": 4.0,
        "shear": 0.16,
        "fill_top": [255, 255, 255],
        "fill_bot": [222, 232, 246],
        "shadow": [10, 14, 24],
    }

    x0f, y0f, x1f, y1f = zone["box"]
    bw, bh = base.size
    bx0, by0 = int(round(bw * x0f)), int(round(bh * y0f))
    bx1, by1 = int(round(bw * x1f)), int(round(bh * y1f))
    zw, zh = max(24, bx1 - bx0), max(18, by1 - by0)

    raw_text = (text or "").strip()[:40] or meta.label_en
    upright = _is_upright_script(raw_text)
    if not upright:
        raw_text = raw_text.upper()
    font_key = default_font_for_text(raw_text, "impact")

    # 3x supersampled text layer so strokes, bevels, and rotated edges are silky smooth
    ss = 3
    pad_ss = 22 * ss
    cw, ch = zw * ss + pad_ss * 2, zh * ss + pad_ss * 2
    inner_w = zw * ss * 0.90
    inner_h = zh * ss * 0.84
    raw_lines = _split_badge_lines(raw_text, fonts, font_key, inner_w, inner_h)
    lines = [shape_for_render(ln) for ln in raw_lines]
    font_size = _fit_font_size(fonts, lines, font_key, inner_w, inner_h, line_gap_ratio=0.10)
    stroke_w = max(2, int(round(font_size * 0.085)))

    face_mask = _draw_runs_mask((cw, ch), fonts, lines, font_key, font_size, stroke_width=0, line_gap_ratio=0.10)
    outline_mask = _draw_runs_mask((cw, ch), fonts, lines, font_key, font_size, stroke_width=stroke_w, line_gap_ratio=0.10)

    # Trim-free 3D shadow + outer dark outline + glossy vertical gradient face
    layer = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    sh_rgb = tuple(int(c) for c in zone.get("shadow", [10, 14, 24]))
    is_dark_text = zone.get("mode") == "dark"

    if is_dark_text:
        # Bright yellow-white outer rim behind black letters on yellow badges (ALERT, FREE)
        rim = Image.new("RGBA", (cw, ch), (255, 232, 110, 200))
        rim_m = outline_mask.filter(ImageFilter.GaussianBlur(radius=1.5))
        layer.paste(rim, (0, 0), rim_m)
    else:
        # Soft drop shadow + thick 3D dark extrusion offset down-right
        drop_blur = outline_mask.filter(ImageFilter.GaussianBlur(radius=5.0))
        drop_layer = Image.new("RGBA", (cw, ch), (0, 0, 0, 165))
        layer.paste(drop_layer, (4 * ss // 2, 7 * ss // 2), drop_blur)
        ext_layer = Image.new("RGBA", (cw, ch), (*sh_rgb, 255))
        for step in range(max(2, ss), 0, -1):
            layer.paste(ext_layer, (step, step + 2), outline_mask)
        # Crisp dark border around letters
        border_layer = Image.new("RGBA", (cw, ch), (*sh_rgb, 245))
        layer.paste(border_layer, (0, 0), outline_mask)

    top_rgb = tuple(int(c) for c in zone.get("fill_top", [255, 255, 255]))
    bot_rgb = tuple(int(c) for c in zone.get("fill_bot", [222, 232, 246]))
    grad = _make_vgrad_rgba(cw, ch, top_rgb, bot_rgb)
    # Add subtle crisp specular shine band along top 42% of the glyph height for white/gold text
    if not is_dark_text:
        gloss = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        gd = ImageDraw.Draw(gloss)
        gd.rectangle((0, 0, cw, int(ch * 0.48)), fill=(255, 255, 255, 48))
        grad = Image.alpha_composite(grad, gloss)
    layer.paste(grad, (0, 0), face_mask)

    # Apply italic shear (skipped for Amharic/Arabic/CJK) + subtle badge tilt angle
    shear_x = 0.0 if upright else float(zone.get("shear", 0.16))
    if abs(shear_x) > 0.01:
        xshift = int(abs(shear_x) * ch * 0.5)
        layer = layer.transform(
            (cw, ch),
            Image.Transform.AFFINE,
            (1.0, shear_x, -shear_x * (ch / 2.0), 0.0, 1.0, 0.0),
            resample=Image.Resampling.BICUBIC,
        )
        _ = xshift

    angle = 0.0 if upright else float(zone.get("angle", 4.0))
    if abs(angle) > 0.2:
        layer = layer.rotate(angle, resample=Image.Resampling.BICUBIC, expand=False)

    # Downsample to exact badge ROI size with padding so rotated corners never clip
    dw = max(1, cw // ss)
    dh = max(1, ch // ss)
    small = layer.resize((dw, dh), Image.Resampling.LANCZOS)
    pad_px = pad_ss // ss
    cx = bx0 - pad_px
    cy = by0 - pad_px
    base.alpha_composite(small, (cx, cy))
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
