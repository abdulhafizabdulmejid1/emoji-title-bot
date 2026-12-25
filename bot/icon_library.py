"""Built-in custom icon & sticker pack generator (Telegram, Ethiopian Banks/Fintech, Social, JOIN BIRR).

Pure Pillow (zero external downloads, < 10 MB RAM on 256 MiB AletCloud Solo Free!).
Supports outputting:
- 100x100 RGBA PNG custom emojis (sticker_type="custom_emoji")
- 512x512 RGBA PNG regular stickers (sticker_type="regular")
"""
from __future__ import annotations

import io
import math
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from .config import BASE_DIR
from .fonts import FontManager
from .presets import hex_to_rgb
from .renderer import RenderedEmoji, _colorize_mask, _draw_sparkle, _image_to_png_bytes, _linear_gradient

ASSETS_DIR = BASE_DIR / "assets" / "icons"
SIZE = 512


@dataclass(frozen=True)
class IconSpec:
    key: str
    title: str
    category: str          # "featured" | "ethiopia" | "social" | "badges"
    emoji: str
    c1: str
    c2: str
    accent: str
    label: str
    motif: str             # "joinbirr" | "paper_plane" | "bank" | "phone_pay" | "coin" | "play" | "camera" | "chat" | "code" | "crown" | "diamond" | "verified" | "flag_et" | "fire" | "star" | "gift" | "note" | "x"
    aliases: tuple[str, ...] = ()


ICON_CATALOG: dict[str, IconSpec] = {
    # Featured user brand
    "joinbirr": IconSpec("joinbirr", "JOIN BIRR", "featured", "💰", "#059669", "#16A34A", "#FBBF24", "JB", "joinbirr", ("join birr", "join_birr", "jb", "joinbirr bot")),

    # Telegram (lots of styles!)
    "telegram": IconSpec("telegram", "Telegram Icons", "social", "✈️", "#2686D0", "#59B0EE", "#FFFFFF", "TG", "paper_plane", ("tg", "tele", "telegram icon", "telegram icons")),

    # Ethiopian Banks, Fintech & Telecom
    "telebirr": IconSpec("telebirr", "Telebirr", "ethiopia", "💚", "#009ADE", "#6DBE45", "#FFFFFF", "TB", "phone_pay", ("tele birr", "telebir", "tb")),
    "cbe": IconSpec("cbe", "CBE (Commercial Bank)", "ethiopia", "🏦", "#6C1D5F", "#9333EA", "#FBBF24", "CBE", "bank", ("cbe birr", "cbebirr", "commercial bank", "commercial bank of ethiopia")),
    "boa": IconSpec("boa", "BOA (Abyssinia)", "ethiopia", "🦁", "#D97706", "#FBBF24", "#18181B", "BOA", "bank", ("abyssinia", "bank of abyssinia", "boamobile")),
    "dashen": IconSpec("dashen", "Dashen / Amole", "ethiopia", "🏛️", "#1E3A8A", "#2563EB", "#FACC15", "DSH", "bank", ("dashen bank", "amole")),
    "awash": IconSpec("awash", "Awash Bank", "ethiopia", "🏦", "#0F4C9A", "#0284C7", "#FDE047", "AWB", "bank", ("awash bank", "awashbirr")),
    "mpesa": IconSpec("mpesa", "M-Pesa / Safaricom", "ethiopia", "📱", "#16A34A", "#4ADE80", "#EF4444", "M-P", "phone_pay", ("m-pesa", "safaricom", "mpesa ethiopia")),
    "chapa": IconSpec("chapa", "Chapa Pay", "ethiopia", "⚡", "#0F172A", "#1E293B", "#84CC16", "CHP", "phone_pay", ("chapa pay",)),
    "arifpay": IconSpec("arifpay", "ArifPay", "ethiopia", "💳", "#0F766E", "#14B8A6", "#FBBF24", "ARF", "phone_pay", ("arif pay",)),
    "ethiotelecom": IconSpec("ethiotelecom", "Ethio Telecom", "ethiopia", "📡", "#0096D6", "#6CB33F", "#FFFFFF", "ET", "phone_pay", ("ethio telecom", "ethio", "ethiotele")),
    "coop": IconSpec("coop", "Coopbank", "ethiopia", "🤝", "#0284C7", "#00AEEF", "#F97316", "COP", "bank", ("coopbank", "cooperative bank")),
    "hibret": IconSpec("hibret", "Hibret Bank", "ethiopia", "🏦", "#006B6B", "#0D9488", "#F59E0B", "HBR", "bank", ("united bank", "hibret bank")),
    "zemen": IconSpec("zemen", "Zemen Bank", "ethiopia", "🏦", "#991B1B", "#DC2626", "#FFFFFF", "ZMN", "bank", ("zemen bank",)),
    "nib": IconSpec("nib", "Nib Bank", "ethiopia", "🐝", "#92400E", "#D97706", "#18181B", "NIB", "bank", ("nib bank",)),
    "bunna": IconSpec("bunna", "Bunna Bank", "ethiopia", "☕", "#451A03", "#78350F", "#FBBF24", "BNA", "bank", ("bunna bank",)),
    "abay": IconSpec("abay", "Abay Bank", "ethiopia", "🌊", "#075985", "#0EA5E9", "#FFFFFF", "ABY", "bank", ("abay bank",)),
    "wegagen": IconSpec("wegagen", "Wegagen Bank", "ethiopia", "🏦", "#C2410C", "#EA580C", "#FFFFFF", "WGN", "bank", ("wegagen bank",)),
    "enat": IconSpec("enat", "Enat Bank", "ethiopia", "🌸", "#9D174D", "#EC4899", "#FDE047", "ENT", "bank", ("enat bank",)),
    "birr": IconSpec("birr", "Ethiopian Birr (ETB)", "ethiopia", "🪙", "#D97706", "#FACC15", "#78350F", "ETB", "coin", ("etb", "money", "coin", "cash")),
    "ethiopia": IconSpec("ethiopia", "Ethiopia", "ethiopia", "🇪🇹", "#15803D", "#EAB308", "#DC2626", "ET", "flag_et", ("eth", "habesha", "ኢትዮጵያ")),

    # Social / Popular
    "youtube": IconSpec("youtube", "YouTube", "social", "▶️", "#B91C1C", "#EF4444", "#FFFFFF", "YT", "play", ("yt",)),
    "tiktok": IconSpec("tiktok", "TikTok", "social", "🎵", "#0F172A", "#1E293B", "#22D3EE", "TT", "note", ("tik tok",)),
    "instagram": IconSpec("instagram", "Instagram", "social", "📸", "#7C3AED", "#EC4899", "#FDE047", "IG", "camera", ("insta", "ig")),
    "whatsapp": IconSpec("whatsapp", "WhatsApp", "social", "💬", "#16A34A", "#22C55E", "#FFFFFF", "WA", "chat", ("wa", "whats app")),
    "x": IconSpec("x", "X / Twitter", "social", "𝕏", "#020617", "#1E293B", "#FFFFFF", "X", "x", ("twitter",)),
    "github": IconSpec("github", "GitHub", "social", "💻", "#0F172A", "#334155", "#FFFFFF", "GH", "code", ("git",)),

    # Badges
    "diamond": IconSpec("diamond", "Diamond", "badges", "💎", "#2C88CF", "#57ABE7", "#FFFFFF", "DIA", "diamond", ("ice", "blue")),
    "crown": IconSpec("crown", "VIP Crown", "badges", "👑", "#B45309", "#FBBF24", "#FFFBEB", "VIP", "crown", ("vip", "king")),
    "verified": IconSpec("verified", "Verified", "badges", "✅", "#0284C7", "#38BDF8", "#FFFFFF", "OK", "verified", ("verify", "check")),
    "fire": IconSpec("fire", "Hot / Fire", "badges", "🔥", "#B91C1C", "#F97316", "#FEF08A", "HOT", "fire", ("hot",)),
    "star": IconSpec("star", "Gold Star", "badges", "⭐", "#CA8A04", "#FACC15", "#FFFBEB", "TOP", "star", ("top",)),
    "gift": IconSpec("gift", "Gift / Bonus", "badges", "🎁", "#059669", "#22C55E", "#FDE047", "GIFT", "gift", ("bonus", "reward")),
}


def find_icon_key(raw: str) -> str | None:
    q = " ".join((raw or "").strip().lower().split())
    if not q:
        return None
    if q in ICON_CATALOG:
        return q
    for key, spec in ICON_CATALOG.items():
        if q == spec.title.lower() or q in spec.aliases:
            return key
    return None


def _draw_motif(draw: ImageDraw.ImageDraw, motif: str, color: tuple[int, int, int, int], accent: tuple[int, int, int, int], label: str, fonts: FontManager) -> None:
    cx, cy = SIZE // 2, SIZE // 2
    if motif == "paper_plane":
        # Crisp iconic paper-plane vector silhouette
        pts = [(118, 258), (386, 152), (322, 368), (236, 300)]
        draw.polygon(pts, fill=color)
        # Inner wing fold shadow
        fold = [(236, 300), (350, 186), (206, 286)]
        draw.polygon(fold, fill=(210, 232, 248, 255))
        draw.polygon([(206, 286), (236, 300), (222, 354)], fill=(180, 212, 238, 255))
    elif motif == "play":
        draw.polygon([(210, 174), (210, 338), (352, 256)], fill=color)
    elif motif == "diamond":
        draw.polygon([(cx, 128), (382, 216), (cx, 388), (130, 216)], fill=color)
        draw.polygon([(cx, 128), (308, 216), (cx, 388), (204, 216)], fill=(255, 255, 255, 95))
        draw.line([(130, 216), (382, 216)], fill=accent, width=10)
    elif motif == "crown":
        pts = [(126, 340), (144, 198), (214, 260), (256, 158), (298, 260), (368, 198), (386, 340)]
        draw.polygon(pts, fill=color)
        draw.rounded_rectangle((126, 340, 386, 376), radius=14, fill=color)
        for px, py in ((144, 192), (256, 152), (368, 192)):
            draw.ellipse((px - 18, py - 18, px + 18, py + 18), fill=accent)
    elif motif == "verified":
        # Scalloped check badge
        draw.line([(178, 264), (232, 318), (344, 194)], fill=color, width=38, joint="curve")
    elif motif == "camera":
        draw.rounded_rectangle((146, 146, 366, 366), radius=64, outline=color, width=28)
        draw.ellipse((196, 196, 316, 316), outline=color, width=26)
        draw.ellipse((308, 174, 338, 204), fill=accent)
    elif motif == "chat":
        draw.ellipse((142, 138, 370, 354), outline=color, width=28)
        draw.polygon([(176, 318), (150, 382), (222, 346)], fill=color)
        draw.ellipse((212, 232, 238, 258), fill=color)
        draw.ellipse((274, 232, 300, 258), fill=color)
    elif motif == "note":
        draw.line([(290, 146), (290, 326)], fill=color, width=28)
        draw.ellipse((196, 290, 302, 372), fill=color)
        draw.line([(290, 152), (364, 190)], fill=accent, width=28)
    elif motif == "x":
        draw.line([(162, 162), (350, 350)], fill=color, width=38)
        draw.line([(350, 162), (162, 350)], fill=color, width=38)
    elif motif == "code":
        draw.line([(204, 196), (140, 256), (204, 316)], fill=color, width=28, joint="curve")
        draw.line([(308, 196), (372, 256), (308, 316)], fill=color, width=28, joint="curve")
        draw.line([(274, 174), (238, 338)], fill=accent, width=22)
    elif motif == "gift":
        draw.rounded_rectangle((148, 224, 364, 376), radius=24, fill=color)
        draw.rounded_rectangle((132, 184, 380, 232), radius=18, fill=accent)
        draw.rectangle((240, 184, 272, 376), fill=accent)
        draw.ellipse((188, 134, 252, 190), outline=accent, width=18)
        draw.ellipse((260, 134, 324, 190), outline=accent, width=18)
    elif motif == "star":
        pts = []
        for i in range(10):
            ang = math.radians(-90 + i * 36)
            r = 148 if i % 2 == 0 else 64
            pts.append((cx + math.cos(ang) * r, cy + math.sin(ang) * r))
        draw.polygon(pts, fill=color)
    elif motif == "fire":
        draw.polygon([(256, 118), (344, 236), (354, 314), (300, 386), (212, 386), (158, 314), (178, 222), (216, 252)], fill=color)
        draw.polygon([(256, 214), (302, 294), (282, 356), (230, 356), (210, 294)], fill=accent)
    elif motif == "flag_et":
        # Stylized Ethiopian tricolor pill with star emblem
        draw.rounded_rectangle((108, 152, 404, 360), radius=42, fill=(255, 255, 255, 255))
        draw.rectangle((116, 160, 396, 226), fill=(21, 128, 61, 255))
        draw.rectangle((116, 226, 396, 286), fill=(234, 179, 8, 255))
        draw.rectangle((116, 286, 396, 352), fill=(220, 38, 38, 255))
        draw.ellipse((202, 202, 310, 310), fill=(29, 78, 216, 255))
        _draw_sparkle(draw, 256, 256, 36, (250, 204, 21, 255))
    elif motif == "coin":
        draw.ellipse((128, 128, 384, 384), fill=(250, 204, 21, 255), outline=(180, 83, 9, 255), width=20)
        draw.ellipse((160, 160, 352, 352), outline=(254, 243, 199, 220), width=8)
        f = fonts.load_font(fonts.resolve_preset_path("bold"), 102)
        bb = draw.textbbox((0, 0), label, font=f)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        draw.text((cx - tw / 2, cy - th / 2 - bb[1]), label, font=f, fill=(120, 53, 15, 255))
    elif motif in ("bank", "phone_pay"):
        # Clean emblem + bold recognizable brand initials
        if motif == "bank":
            draw.polygon([(140, 186), (256, 118), (372, 186)], fill=accent)
            draw.rectangle((148, 196, 364, 212), fill=accent)
        else:
            # Subtle signal arcs above brand text
            draw.arc((196, 114, 316, 224), 210, 330, fill=accent, width=14)
            draw.arc((166, 94, 346, 254), 210, 330, fill=accent, width=12)
        fsize = 112 if len(label) <= 3 else 84
        f = fonts.load_font(fonts.resolve_preset_path("bold"), fsize)
        bb = draw.textbbox((0, 0), label, font=f)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        ty = 286 if motif == "bank" else 274
        draw.text((cx - tw / 2, ty - th / 2 - bb[1]), label, font=f, fill=color)
        if motif == "bank":
            draw.rounded_rectangle((156, 356, 356, 376), radius=10, fill=accent)


def _render_variant(spec: IconSpec, variant: str, fonts: FontManager) -> Image.Image:
    """Render one 512x512 RGBA icon variation."""
    c1 = hex_to_rgb(spec.c1)
    c2 = hex_to_rgb(spec.c2)
    acc = hex_to_rgb(spec.accent)
    canvas = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))

    if spec.motif == "joinbirr":
        jb_path = ASSETS_DIR / "joinbirr.png"
        if jb_path.exists():
            logo = Image.open(jb_path).convert("RGBA").resize((468, 468), Image.Resampling.LANCZOS)
            if variant == "clean":
                canvas.alpha_composite(logo, (22, 22))
                return canvas
            if variant == "glow":
                g = Image.new("L", (SIZE, SIZE), 0)
                ImageDraw.Draw(g).ellipse((28, 28, 484, 484), fill=220)
                g_img = Image.new("RGBA", (SIZE, SIZE), (34, 197, 94, 255))
                g_img.putalpha(g.filter(ImageFilter.GaussianBlur(18)))
                canvas.alpha_composite(g_img)
                canvas.alpha_composite(logo.resize((440, 440), Image.Resampling.LANCZOS), (36, 36))
                return canvas
            if variant == "gold":
                d = ImageDraw.Draw(canvas)
                d.ellipse((14, 14, 498, 498), fill=(15, 23, 42, 255), outline=(250, 204, 21, 255), width=20)
                canvas.alpha_composite(logo.resize((436, 436), Image.Resampling.LANCZOS), (38, 38))
                return canvas
            if variant == "white":
                d = ImageDraw.Draw(canvas)
                d.rounded_rectangle((20, 20, 492, 492), radius=100, fill=(255, 255, 255, 255), outline=(22, 163, 74, 255), width=14)
                canvas.alpha_composite(logo.resize((420, 420), Image.Resampling.LANCZOS), (46, 46))
                return canvas
            if variant == "dark":
                d = ImageDraw.Draw(canvas)
                d.rounded_rectangle((20, 20, 492, 492), radius=100, fill=(11, 18, 32, 255), outline=(34, 197, 94, 255), width=14)
                canvas.alpha_composite(logo.resize((420, 420), Image.Resampling.LANCZOS), (46, 46))
                return canvas
            if variant == "badge":
                d = ImageDraw.Draw(canvas)
                d.ellipse((16, 16, 496, 496), fill=(22, 163, 74, 255))
                canvas.alpha_composite(logo.resize((444, 444), Image.Resampling.LANCZOS), (34, 34))
                return canvas

    # Standard multi-style vector emblem variations
    mask = Image.new("L", (SIZE, SIZE), 0)
    md = ImageDraw.Draw(mask)
    if variant == "circle":
        md.ellipse((24, 24, 488, 488), fill=255)
        canvas.alpha_composite(_colorize_mask(mask, _linear_gradient(SIZE, SIZE, c1, c2, horizontal=True)))
        fg, ac = (255, 255, 255, 255), (*acc, 255)
    elif variant == "rounded":
        md.rounded_rectangle((28, 28, 484, 484), radius=112, fill=255)
        canvas.alpha_composite(_colorize_mask(mask, _linear_gradient(SIZE, SIZE, c1, c2, horizontal=True)))
        fg, ac = (255, 255, 255, 255), (*acc, 255)
    elif variant == "white":
        d = ImageDraw.Draw(canvas)
        d.ellipse((24, 24, 488, 488), fill=(255, 255, 255, 255), outline=c1, width=18)
        fg, ac = (*c1, 255), (*c2, 255)
    elif variant == "dark":
        d = ImageDraw.Draw(canvas)
        d.rounded_rectangle((28, 28, 484, 484), radius=112, fill=(11, 18, 32, 255), outline=c2, width=18)
        fg, ac = (*c2, 255), (*acc, 255)
    elif variant == "gold":
        md.ellipse((24, 24, 488, 488), fill=255)
        canvas.alpha_composite(_colorize_mask(mask, _linear_gradient(SIZE, SIZE, c1, c2, horizontal=False)))
        ImageDraw.Draw(canvas).ellipse((24, 24, 488, 488), outline=(250, 204, 21, 255), width=20)
        fg, ac = (255, 255, 255, 255), (250, 204, 21, 255)
    elif variant == "outline":
        ImageDraw.Draw(canvas).ellipse((36, 36, 476, 476), outline=c2, width=26)
        fg, ac = (*c2, 255), (*c1, 255)
    elif variant == "diamond":
        md.ellipse((24, 24, 488, 488), fill=255)
        canvas.alpha_composite(_colorize_mask(mask, _linear_gradient(SIZE, SIZE, (44, 136, 207), (87, 171, 231), horizontal=True)))
        _draw_sparkle(ImageDraw.Draw(canvas), 118, 128, 30, (240, 249, 255, 240))
        _draw_sparkle(ImageDraw.Draw(canvas), 392, 392, 22, (224, 242, 254, 225))
        fg, ac = (255, 255, 255, 255), (240, 249, 255, 255)
    else:  # "emerald"
        md.rounded_rectangle((28, 28, 484, 484), radius=112, fill=255)
        canvas.alpha_composite(_colorize_mask(mask, _linear_gradient(SIZE, SIZE, (5, 150, 105), (16, 185, 129), horizontal=True)))
        fg, ac = (255, 255, 255, 255), (250, 204, 21, 255)

    draw = ImageDraw.Draw(canvas)
    if spec.motif == "flag_et":
        _draw_motif(draw, spec.motif, fg, ac, spec.label, fonts)
    elif spec.motif == "paper_plane" and variant in ("white", "dark", "outline"):
        # Clean solid plane on white/dark/outline
        draw.polygon([(118, 258), (386, 152), (322, 368), (236, 300)], fill=fg)
        draw.polygon([(236, 300), (350, 186), (206, 286)], fill=ac if variant != "white" else (180, 220, 248, 255))
    elif spec.motif == "phone_pay" and variant in ("white", "dark", "outline"):
        _draw_motif(draw, spec.motif, fg, (*c1, 255) if variant == "outline" else ac, spec.label, fonts)
    else:
        _draw_motif(draw, spec.motif, fg, ac, spec.label, fonts)
    return canvas


def build_icon_pack_assets(
    icon_key: str,
    fonts: FontManager,
    as_sticker: bool = False,
) -> tuple[IconSpec, list[RenderedEmoji], bytes]:
    """Generate a ready-to-upload pack of stylized icons (100x100 custom_emoji OR 512x512 regular sticker)."""
    spec = ICON_CATALOG[icon_key]
    if spec.motif == "joinbirr":
        variants = ["clean", "glow", "gold", "white", "dark", "badge"]
    elif spec.key == "telegram":
        variants = ["diamond", "circle", "rounded", "white", "dark", "gold", "outline", "emerald"]
    else:
        variants = ["circle", "rounded", "white", "dark", "gold", "outline"]

    target = 512 if as_sticker else 100
    ext = "png"
    tiles: list[RenderedEmoji] = []
    thumbs: list[Image.Image] = []
    for idx, v in enumerate(variants):
        hi = _render_variant(spec, v, fonts)
        final = hi if target == SIZE else hi.resize((target, target), Image.Resampling.LANCZOS)
        tiles.append(
            RenderedEmoji(
                filename=f"{spec.key}_{v}.{ext}",
                data=_image_to_png_bytes(final),
                sticker_format="static",
                alt=spec.emoji,
                label=f"{spec.title} ({v})",
            )
        )
        thumbs.append(hi.resize((160, 160), Image.Resampling.LANCZOS))

    # Clean white preview sheet showing every icon variation in the pack
    cols = min(4, len(thumbs))
    rows = math.ceil(len(thumbs) / cols)
    pad = 24
    sheet = Image.new("RGBA", (cols * 160 + (cols + 1) * pad, rows * 160 + (rows + 1) * pad), (241, 245, 249, 255))
    for i, th in enumerate(thumbs):
        r, c = divmod(i, cols)
        sheet.alpha_composite(th, (pad + c * (160 + pad), pad + r * (160 + pad)))
    buf = io.BytesIO()
    sheet.convert("RGB").save(buf, format="PNG", optimize=True)
    return spec, tiles, buf.getvalue()
