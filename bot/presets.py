from __future__ import annotations

import re
from dataclasses import dataclass

HEX_RE = re.compile(r"^#?([0-9a-fA-F]{6})$")


@dataclass(frozen=True)
class ColorPalette:
    key: str
    label_en: str
    label_am: str
    emoji: str
    fg_start: str
    fg_end: str
    bg_start: str
    bg_end: str
    outline: str
    glow: str


@dataclass(frozen=True)
class StylePreset:
    key: str
    label_en: str
    label_am: str
    emoji: str
    needs_repainting: bool = False


@dataclass(frozen=True)
class AnimationPreset:
    key: str
    label_en: str
    label_am: str
    emoji: str


@dataclass(frozen=True)
class FontPreset:
    key: str
    label_en: str
    label_am: str
    emoji: str
    script: str = "latin"  # "latin" | "ethiopic"


@dataclass(frozen=True)
class RenderOptions:
    text: str
    mode: str = "banner"          # "banner" | "letters" | "badge"
    style: str = "pill"           # key in STYLES (default: 🟣 Pill Capsule — exact last sticker!)
    color: str = "diamond"        # key in PALETTES (default: 💎 Diamond Blue #4B9DD7!)
    font: str = "bold"            # key in FONTS (default: Arial)
    fmt: str = "tgs"              # "tgs" (60fps vector) | "static" (PNG when anim=none) | "video" (WEBM)
    animation: str = "shimmer"    # key in ANIMATIONS (default: ✨ Shimmer — live animated GIF!)
    lines: int = 1                # 1 or 2
    tiles: int = 0                # 0 = auto, or 1..12
    uppercase: bool = False       # False = preserve exact case
    lowercase: bool = False
    unique_letters: bool = False
    emoji_alt: str = "💎"
    pack_title: str = ""
    append_pack_name: str = ""
    template_fx: str = ""
    vip_nb_key: str = ""          # non-empty when building a text-free Nano Banana VIP 3D badge
    nb_slant: str = ""            # "" (auto) | "upright" | "italic" for Nano Banana 3D badges


# Curated order matching the exact stepper sequence (💎 Diamond Blue #1, 🔴 Red #2!)
PALETTES: dict[str, ColorPalette] = {
    "diamond": ColorPalette(
        "diamond", "Diamond", "ሰማያዊ ዳይመንድ", "💎",
        "#FFFFFF", "#FFFFFF", "#2C88CF", "#57ABE7", "#1F6BA8", "#7CC4F5"
    ),
    "red": ColorPalette(
        "red", "Red", "ቀይ", "🔴",
        "#FFFFFF", "#FFFFFF", "#E53935", "#F04747", "#991B1B", "#FF6B6B"
    ),
    "emerald": ColorPalette(
        "emerald", "Emerald", "ኤመራልድ", "🟢",
        "#FFFFFF", "#FFFFFF", "#059669", "#10B981", "#065F46", "#34D399"
    ),
    "gold": ColorPalette(
        "gold", "Gold", "ወርቃማ", "🟡",
        "#FFFFFF", "#FFFBEB", "#D97706", "#F59E0B", "#78350F", "#FBBF24"
    ),
    "purple": ColorPalette(
        "purple", "Purple", "ወይን ጠጅ", "🟣",
        "#FFFFFF", "#FFFFFF", "#6D28D9", "#8B5CF6", "#3B0764", "#A78BFA"
    ),
    "pink": ColorPalette(
        "pink", "Pink", "ሮዝ", "🩷",
        "#FFFFFF", "#FFFFFF", "#DB2777", "#EC4899", "#831843", "#F472B6"
    ),
    "blue": ColorPalette(
        "blue", "Royal Blue", "ሰማያዊ", "🔵",
        "#FFFFFF", "#FFFFFF", "#1D4ED8", "#3B82F6", "#1E3A8A", "#60A5FA"
    ),
    "sunset": ColorPalette(
        "sunset", "Sunset", "ጀንበር", "🌅",
        "#FFFFFF", "#FEF3C7", "#E11D48", "#F59E0B", "#881337", "#FB7185"
    ),
    "black": ColorPalette(
        "black", "Black", "ጥቁር", "⚫",
        "#FFFFFF", "#F8FAFC", "#0F172A", "#1E293B", "#000000", "#64748B"
    ),
    "white": ColorPalette(
        "white", "White", "ነጭ", "⚪",
        "#0F172A", "#1E293B", "#FFFFFF", "#F1F5F9", "#CBD5E1", "#E2E8F0"
    ),
    "cyber": ColorPalette(
        "cyber", "Cyber Cyan", "ሳይበር ሰማያዊ", "💠",
        "#FFFFFF", "#ECFEFF", "#0891B2", "#22D3EE", "#164E63", "#67E8F9"
    ),
    "teal": ColorPalette(
        "teal", "Mint Teal", "ሚንት አረንጓዴ", "🩵",
        "#FFFFFF", "#F0FDFA", "#0D9488", "#2DD4BF", "#115E59", "#5EEAD4"
    ),
    "ocean": ColorPalette(
        "ocean", "Deep Ocean", "ጥልቅ ውቅያኖስ", "🌊",
        "#FFFFFF", "#E0F2FE", "#0369A1", "#38BDF8", "#0C4A6E", "#7DD3FC"
    ),
    "aurora": ColorPalette(
        "aurora", "Aurora", "አውሮራ", "🌌",
        "#FFFFFF", "#EEF2FF", "#059669", "#6366F1", "#064E3B", "#818CF8"
    ),
    "lavender": ColorPalette(
        "lavender", "Lavender", "ላቬንደር", "🪻",
        "#FFFFFF", "#F5F3FF", "#7C3AED", "#C084FC", "#4C1D95", "#DDD6FE"
    ),
    "rose": ColorPalette(
        "rose", "Rose Gold", "ሮዝ ጎልድ", "🌹",
        "#FFFFFF", "#FFF1F2", "#BE185D", "#FB7185", "#831843", "#FECDD3"
    ),
    "coral": ColorPalette(
        "coral", "Coral Reef", "ኮራል", "🪸",
        "#FFFFFF", "#FFF7ED", "#EA580C", "#FB7185", "#7C2D12", "#FDBA74"
    ),
    "orange": ColorPalette(
        "orange", "Solar Orange", "ብርቱካናማ", "🟠",
        "#FFFFFF", "#FFF7ED", "#C2410C", "#F97316", "#7C2D12", "#FDBA74"
    ),
    "lime": ColorPalette(
        "lime", "Electric Lime", "ሎሚ አረንጓዴ", "🍋",
        "#FFFFFF", "#F7FEE7", "#4D7C0F", "#84CC16", "#365314", "#BEF264"
    ),
    "champagne": ColorPalette(
        "champagne", "Champagne", "ሻምፓኝ ወርቅ", "🥂",
        "#FFFFFF", "#FFFBEB", "#B45309", "#FDE68A", "#78350F", "#FEF3C7"
    ),
    "silver": ColorPalette(
        "silver", "Chrome Silver", "ብር ቀለም", "🩶",
        "#FFFFFF", "#F8FAFC", "#475569", "#94A3B8", "#1E293B", "#E2E8F0"
    ),
    "crimson": ColorPalette(
        "crimson", "Crimson Noir", "ጥልቅ ቀይ", "🍷",
        "#FFFFFF", "#FEF2F2", "#7F1D1D", "#DC2626", "#450A0A", "#F87171"
    ),
}

# Shapes ordered to match the exact video stepper!
# 🟣 Pill Capsule (last sticker!) -> 💟 Rounded -> 🟪 Box -> 🎟️ Ticket -> 🚩 Ribbon -> extra pro styles
STYLES: dict[str, StylePreset] = {
    "pill": StylePreset("pill", "Smooth Pill", "ክብ ባነር", "🟣"),
    "rounded": StylePreset("rounded", "Rounded Box", "ለስላሳ ሳጥን", "💟"),
    "square": StylePreset("square", "Square Box", "ካሬ ሳጥን", "🟪"),
    "ticket": StylePreset("ticket", "Ticket", "ቲኬት", "🎟️"),
    "ribbon": StylePreset("ribbon", "Wave Ribbon", "ሪባን", "🚩"),
    "chatbubble": StylePreset("chatbubble", "Chat Bubble", "መልዕክት አረፋ", "💬"),
    "shield": StylePreset("shield", "Shield", "ጋሻ", "🛡️"),
    "banner3d": StylePreset("banner3d", "3D Banner", "3D ባነር", "🏷️"),
    "dashed": StylePreset("dashed", "Stitched Box", "ስፌት ፍሬም", "🧵"),
    "stripe": StylePreset("stripe", "Dark Accent", "ዘመናዊ ካርድ", "⚡"),
    "double": StylePreset("double", "Double Frame", "ድርብ ፍሬም", "🖼️"),
    "outline": StylePreset("outline", "Bold Outline", "ድርብ ጠርዝ", "🔲"),
    "neon": StylePreset("neon", "Neon Glow", "አንጸባራቂ", "💡"),
    "block3d": StylePreset("block3d", "3D Block", "3D ጽሁፍ", "🧊"),
    "luxury": StylePreset("luxury", "Luxury Frame", "ወርቃማ ፍሬም", "👑"),
    "glass": StylePreset("glass", "Glass Card", "መስታወት", "🪟"),
    "text": StylePreset("text", "Text Only", "ጽሁፍ ብቻ", "🔤"),
    "adaptive": StylePreset("adaptive", "Auto Color", "ራስ-ቀለም", "🎭", needs_repainting=True),
}

# Animations: 🚫 None first, smooth calm presets, then energetic motion!
ANIMATIONS: dict[str, AnimationPreset] = {
    "none": AnimationPreset("none", "No Motion", "የለም", "🚫"),
    "breathe": AnimationPreset("breathe", "Breathe", "ትንፋሽ", "🫁"),
    "glow": AnimationPreset("glow", "Glow", "ብርሃን", "🌟"),
    "drift": AnimationPreset("drift", "Float", "ተንሳፋፊ", "🍃"),
    "sheen": AnimationPreset("sheen", "Light Sweep", "ብልጭታ መስመር", "🪞"),
    "fade": AnimationPreset("fade", "Fade", "መደብዘዝ", "🌫️"),
    "tilt": AnimationPreset("tilt", "Gentle Tilt", "ማዘንበል", "🪶"),
    "sway": AnimationPreset("sway", "Side Sway", "መወዛወዝ", "🌊"),
    "shimmer": AnimationPreset("shimmer", "Shine", "ብልጭታ", "✨"),
    "wave": AnimationPreset("wave", "Wave", "ሞገድ", "🚩"),
    "pulse": AnimationPreset("pulse", "Heartbeat", "ልብ ምት", "💓"),
    "rgb": AnimationPreset("rgb", "Rainbow", "ቀለም ቅየራ", "🌈"),
    "reveal": AnimationPreset("reveal", "Pop In", "መገለጥ", "🎬"),
    "glitch": AnimationPreset("glitch", "Glitch", "ግሊች", "⚡"),
}

# Fonts separated cleanly: English (Latin) fonts for English text, Amharic (Ethiopic) fonts for Amharic text!
FONTS: dict[str, FontPreset] = {
    # English / Latin fonts
    "bold": FontPreset("bold", "Arial", "Arial", "🅰", "latin"),
    "akira": FontPreset("akira", "Akira", "Akira", "🔥", "latin"),
    "impact": FontPreset("impact", "Impact", "Impact", "💥", "latin"),
    "inkfree": FontPreset("inkfree", "Ink Free", "Ink Free", "✍️", "latin"),
    "rounded": FontPreset("rounded", "Comic Sans", "Comic Sans", "🎈", "latin"),
    "geo": FontPreset("geo", "Geometric", "Geometric", "📐", "latin"),
    "serif": FontPreset("serif", "Georgia", "Georgia", "📜", "latin"),
    "mono": FontPreset("mono", "Mono", "Mono", "💻", "latin"),
    # Amharic / Ethiopic fonts (featured custom Ethiopian display fonts first!)
    "geez_futura": FontPreset("geez_futura", "Geez Futura", "ግዕዝ ፉቱራ", "🇪🇹", "ethiopic"),
    "nokia_bold": FontPreset("nokia_bold", "Nokia Bold", "ኖኪያ ቦልድ", "💎", "ethiopic"),
    "habesha_stencil": FontPreset("habesha_stencil", "Habesha Stencil", "ሀበሻ ስቴንስል", "⚡", "ethiopic"),
    "yeshuah": FontPreset("yeshuah", "Yeshuah", "የሹዋ", "🔥", "ethiopic"),
    "benaiah": FontPreset("benaiah", "Benaiah", "ቤናያህ", "👑", "ethiopic"),
    "ebrima": FontPreset("ebrima", "Amharic Sans", "አማርኛ Sans", "🅰", "ethiopic"),
    "nyala": FontPreset("nyala", "Amharic Nyala", "አማርኛ Nyala", "✍️", "ethiopic"),
    "abyssinica": FontPreset("abyssinica", "Abyssinica", "አቢሲኒካ", "📜", "ethiopic"),
    "ethiopic_light": FontPreset("ethiopic_light", "Amharic Clean", "አማርኛ ቀላል", "✨", "ethiopic"),
}

LATIN_FONT_KEYS: tuple[str, ...] = tuple(k for k, v in FONTS.items() if v.script == "latin")
ETHIOPIC_FONT_KEYS: tuple[str, ...] = tuple(k for k, v in FONTS.items() if v.script == "ethiopic")


def is_ethiopic_char(ch: str) -> bool:
    cp = ord(ch)
    return (
        (0x1200 <= cp <= 0x137F)
        or (0x1380 <= cp <= 0x139F)
        or (0x2D80 <= cp <= 0x2DDF)
        or (0xAB00 <= cp <= 0xAB2F)
    )


def has_ethiopic(text: str) -> bool:
    return any(is_ethiopic_char(ch) for ch in (text or ""))


def has_latin(text: str) -> bool:
    return any(ch.isascii() and ch.isalpha() for ch in (text or ""))


def font_keys_for_text(text: str) -> list[str]:
    """Return Amharic fonts for Amharic text, English fonts for English text, or both for mixed text."""
    eth = has_ethiopic(text)
    lat = has_latin(text)
    if eth and not lat:
        return list(ETHIOPIC_FONT_KEYS)
    if lat and not eth:
        return list(LATIN_FONT_KEYS)
    if eth and lat:
        return list(ETHIOPIC_FONT_KEYS) + list(LATIN_FONT_KEYS)
    return list(LATIN_FONT_KEYS)


def default_font_for_text(text: str, user_default: str = "bold") -> str:
    """Auto-pick an Amharic font for Amharic-only text and an English font for English-only text."""
    eth = has_ethiopic(text)
    lat = has_latin(text)
    if eth and not lat:
        return user_default if user_default in ETHIOPIC_FONT_KEYS else "geez_futura"
    if lat and not eth:
        return user_default if user_default in LATIN_FONT_KEYS else "bold"
    return user_default if user_default in FONTS else "bold"

DEFAULT_ALTS = ["💎", "✨", "🔥", "⭐", "🚀", "👑", "🎯", "💥", "🌟", "💫"]


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    m = HEX_RE.match(value.strip())
    if not m:
        raise ValueError(f"Invalid hex color: {value}")
    raw = m.group(1)
    return (int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16))


def _mix_rgb(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return (
        int(round(c1[0] + (c2[0] - c1[0]) * t)),
        int(round(c1[1] + (c2[1] - c1[1]) * t)),
        int(round(c1[2] + (c2[2] - c1[2]) * t)),
    )


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(
        max(0, min(255, rgb[0])),
        max(0, min(255, rgb[1])),
        max(0, min(255, rgb[2])),
    )


def parse_custom_color(spec: str) -> ColorPalette | None:
    cleaned = spec.strip()
    if cleaned.startswith("custom:"):
        cleaned = cleaned[7:]
    parts = [p.strip() for p in cleaned.split("-") if p.strip()]
    if len(parts) not in (1, 2):
        return None
    if not all(HEX_RE.match(p) for p in parts):
        return None
    c1 = hex_to_rgb(parts[0])
    c2 = hex_to_rgb(parts[1]) if len(parts) == 2 else c1
    avg_bg = _mix_rgb(c1, c2, 0.5)
    luma = 0.299 * avg_bg[0] + 0.587 * avg_bg[1] + 0.114 * avg_bg[2]
    if luma > 180:
        fg_s, fg_e = "#0F172A", "#1E293B"
        dark = _mix_rgb(c1, (0, 0, 0), 0.22)
    else:
        fg_s, fg_e = "#FFFFFF", "#FFFFFF"
        dark = _mix_rgb(c1, (0, 0, 0), 0.45)
    glow = _mix_rgb(c1, (255, 255, 255), 0.35)
    return ColorPalette(
        key=f"custom:{_rgb_to_hex(c1)}-{_rgb_to_hex(c2)}",
        label_en=f"Custom {_rgb_to_hex(c1)}",
        label_am=f"ብጁ {_rgb_to_hex(c1)}",
        emoji="🎨",
        fg_start=fg_s,
        fg_end=fg_e,
        bg_start=_rgb_to_hex(c1),
        bg_end=_rgb_to_hex(c2),
        outline=_rgb_to_hex(dark),
        glow=_rgb_to_hex(glow),
    )


def resolve_palette(color_key: str) -> ColorPalette:
    if color_key in PALETTES:
        return PALETTES[color_key]
    if color_key.startswith("custom:"):
        parsed = parse_custom_color(color_key)
        if parsed:
            return parsed
    return PALETTES["diamond"]


def palette_label(color_key: str, lang: str) -> str:
    p = resolve_palette(color_key)
    return f"{p.emoji} {p.label_am if lang == 'am' else p.label_en}"
