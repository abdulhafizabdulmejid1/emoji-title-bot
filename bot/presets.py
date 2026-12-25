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


@dataclass(frozen=True)
class RenderOptions:
    text: str
    mode: str = "letters"         # "banner" | "letters" | "badge"
    style: str = "pill"           # key in STYLES
    color: str = "diamond"        # key in PALETTES or "custom:#RRGGBB" or "custom:#RRGGBB-#RRGGBB"
    font: str = "impact"          # key in FONTS
    fmt: str = "tgs"              # "tgs" (animated vector) | "static" (PNG) | "video" (WEBM)
    animation: str = "shimmer"    # key in ANIMATIONS
    lines: int = 1                # 1 or 2
    tiles: int = 0                # 0 = auto, or 1..12
    uppercase: bool = False       # False = preserve user's exact case (Upper + lower + digits + symbols)
    lowercase: bool = False       # True = force lowercase
    unique_letters: bool = False  # False = one emoji per character in order (or True = deduplicate)
    emoji_alt: str = "💎"
    pack_title: str = ""
    append_pack_name: str = ""    # existing pack short name to append into


PALETTES: dict[str, ColorPalette] = {
    "diamond": ColorPalette(
        "diamond", "Diamond Ice", "ዳይመንድ", "💎",
        "#F0F9FF", "#7DD3FC", "#0284C7", "#38BDF8", "#0C4A6E", "#BAE6FD"
    ),
    "emerald": ColorPalette(
        "emerald", "Emerald", "ኤመራልድ", "💚",
        "#FFFFFF", "#D1FAE5", "#047857", "#10B981", "#022C22", "#34D399"
    ),
    "gold": ColorPalette(
        "gold", "Gold Luxury", "ወርቃማ", "🟡",
        "#FFFBEB", "#FCD34D", "#1F1607", "#451A03", "#78350F", "#FBBF24"
    ),
    "cyan": ColorPalette(
        "cyan", "Cyan Neon", "ሳያን ኒዮን", "🩵",
        "#ECFEFF", "#67E8F9", "#083344", "#0E7490", "#082F49", "#22D3EE"
    ),
    "fire": ColorPalette(
        "fire", "Fire Red", "እሳት ቀይ", "🔥",
        "#FFF7ED", "#FDE047", "#991B1B", "#EA580C", "#450A0A", "#FB923C"
    ),
    "purple": ColorPalette(
        "purple", "Royal Purple", "ወይን ጠጅ", "💜",
        "#FAF5FF", "#E9D5FF", "#4C1D95", "#9333EA", "#2E1065", "#C084FC"
    ),
    "pink": ColorPalette(
        "pink", "Pink Glow", "ሮዝ", "🩷",
        "#FFF1F2", "#FBCFE8", "#9D174D", "#EC4899", "#500724", "#F472B6"
    ),
    "blue": ColorPalette(
        "blue", "Ice Blue", "ሰማያዊ", "🔵",
        "#EFF6FF", "#BFDBFE", "#1E3A8A", "#2563EB", "#172554", "#60A5FA"
    ),
    "sunset": ColorPalette(
        "sunset", "Sunset", "ጀንበር", "🌅",
        "#FEF3C7", "#FECACA", "#BE123C", "#F59E0B", "#4C0519", "#FB7185"
    ),
    "white": ColorPalette(
        "white", "Clean White", "ነጭ", "⚪",
        "#FFFFFF", "#E5E7EB", "#18181B", "#3F3F46", "#09090B", "#FFFFFF"
    ),
    "black": ColorPalette(
        "black", "Obsidian", "ጥቁር", "⚫",
        "#F8FAFC", "#CBD5E1", "#020617", "#1E293B", "#000000", "#94A3B8"
    ),
}

STYLES: dict[str, StylePreset] = {
    "pill": StylePreset("pill", "Pill Banner", "ባነር (Pill)", "💊"),
    "text": StylePreset("text", "Clean Text", "ንጹህ ጽሁፍ", "🔤"),
    "neon": StylePreset("neon", "Neon Glow", "ኒዮን ብርሃን", "💡"),
    "block3d": StylePreset("block3d", "3D Block", "3D ብሎክ", "🧊"),
    "outline": StylePreset("outline", "Bold Outline", "ቦልድ መስመር", "🖍"),
    "luxury": StylePreset("luxury", "Gold Frame", "ወርቅ ፍሬም", "👑"),
    "glass": StylePreset("glass", "Glass Badge", "መስታወት", "🪟"),
    "adaptive": StylePreset("adaptive", "Adaptive Color", "ራስ-ቀለም", "🎭", needs_repainting=True),
}

ANIMATIONS: dict[str, AnimationPreset] = {
    "shimmer": AnimationPreset("shimmer", "Shimmer", "ብልጭታ", "✨"),
    "pulse": AnimationPreset("pulse", "Glow Pulse", "ትንፋሽ/ግሎው", "💓"),
    "wave": AnimationPreset("wave", "Wave", "ሞገድ", "🌊"),
    "rgb": AnimationPreset("rgb", "RGB Cycle", "RGB ቀለም", "🌈"),
    "reveal": AnimationPreset("reveal", "Pop Reveal", "መገለጥ", "🎬"),
    "glitch": AnimationPreset("glitch", "Glitch", "ግሊች", "⚡"),
}

FONTS: dict[str, FontPreset] = {
    "impact": FontPreset("impact", "Impact Heavy", "ኢምፓክት ወፍራም", "💥"),
    "bold": FontPreset("bold", "Bold Sans", "ቦልድ ሳንስ", "🅰"),
    "geo": FontPreset("geo", "Geometric", "ጂኦሜትሪክ", "📐"),
    "serif": FontPreset("serif", "Classic Serif", "ክላሲክ", "📜"),
    "mono": FontPreset("mono", "Tech Mono", "ኮድ/ሞኖ", "💻"),
    "rounded": FontPreset("rounded", "Fun Rounded", "ክብ/ፈን", "🎈"),
    "ebrima": FontPreset("ebrima", "Amharic Modern", "አማርኛ ዘመናዊ", "🇪🇹"),
    "nyala": FontPreset("nyala", "Amharic Classic", "አማርኛ ክላሲክ", "✍️"),
}

DEFAULT_ALTS = ["✨", "🔥", "💎", "⭐", "🚀", "👑", "🎯", "💥", "🌟", "💫"]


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
    """Parse '#RRGGBB' or '#RRGGBB-#RRGGBB' into a ColorPalette."""
    cleaned = spec.strip()
    if cleaned.startswith("custom:"):
        cleaned = cleaned[7:]
    parts = [p.strip() for p in cleaned.split("-") if p.strip()]
    if len(parts) not in (1, 2):
        return None
    if not all(HEX_RE.match(p) for p in parts):
        return None

    c1 = hex_to_rgb(parts[0])
    c2 = hex_to_rgb(parts[1]) if len(parts) == 2 else _mix_rgb(c1, (255, 255, 255), 0.25)
    dark = _mix_rgb(c1, (0, 0, 0), 0.65)
    mid_bg = _mix_rgb(c1, (0, 0, 0), 0.35)
    bright_fg = _mix_rgb(c1, (255, 255, 255), 0.85)
    return ColorPalette(
        key=f"custom:{_rgb_to_hex(c1)}-{_rgb_to_hex(c2)}",
        label_en=f"Custom {_rgb_to_hex(c1)}",
        label_am=f"ብጁ {_rgb_to_hex(c1)}",
        emoji="🎨",
        fg_start="#FFFFFF",
        fg_end=_rgb_to_hex(bright_fg),
        bg_start=_rgb_to_hex(mid_bg),
        bg_end=_rgb_to_hex(c2),
        outline=_rgb_to_hex(dark),
        glow=_rgb_to_hex(c1),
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
