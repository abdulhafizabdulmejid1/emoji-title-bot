from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

logger = logging.getLogger(__name__)

# Cross-platform font candidates for each preset (checked in order).
FONT_CANDIDATES: dict[str, list[str]] = {
    "impact": [
        "Impact.ttf",
        "impact.ttf",
        "seguibl.ttf",
        "arialbd.ttf",
        "DejaVuSans-Bold.ttf",
        "LiberationSans-Bold.ttf",
        "NotoSans-Black.ttf",
        "NotoSans-Bold.ttf",
    ],
    "bold": [
        "arialbd.ttf",
        "tahomabd.ttf",
        "verdanab.ttf",
        "NotoSans-Bold.ttf",
        "DejaVuSans-Bold.ttf",
        "LiberationSans-Bold.ttf",
    ],
    "geo": [
        "bahnschrift.ttf",
        "trebucbd.ttf",
        "calibrib.ttf",
        "NotoSansDisplay-Bold.ttf",
        "DejaVuSans-Bold.ttf",
    ],
    "serif": [
        "georgiab.ttf",
        "timesbd.ttf",
        "NotoSerif-Bold.ttf",
        "DejaVuSerif-Bold.ttf",
        "LiberationSerif-Bold.ttf",
    ],
    "mono": [
        "consolab.ttf",
        "courbd.ttf",
        "NotoSansMono-Bold.ttf",
        "DejaVuSansMono-Bold.ttf",
        "LiberationMono-Bold.ttf",
    ],
    "rounded": [
        "comicbd.ttf",
        "trebucbd.ttf",
        "NotoSans-Bold.ttf",
        "DejaVuSans-Bold.ttf",
    ],
    "ebrima": [
        "ebrimabd.ttf",
        "ebrima.ttf",
        "NotoSansEthiopic-Bold.ttf",
        "NotoSansEthiopic-Regular.ttf",
        "AbyssinicaSIL-Regular.ttf",
        "nyala.ttf",
    ],
    "nyala": [
        "nyala.ttf",
        "NotoSerifEthiopic-Bold.ttf",
        "NotoSerifEthiopic-Regular.ttf",
        "AbyssinicaSIL-Regular.ttf",
        "ebrimabd.ttf",
    ],
}

ETHIOPIC_FALLBACKS = [
    "ebrimabd.ttf",
    "nyala.ttf",
    "ebrima.ttf",
    "NotoSansEthiopic-Bold.ttf",
    "NotoSansEthiopic-Regular.ttf",
    "NotoSerifEthiopic-Bold.ttf",
    "AbyssinicaSIL-Regular.ttf",
    "ARIALUNI.TTF",
]

SYMBOL_FALLBACKS = [
    "seguisym.ttf",
    "seguiemj.ttf",
    "DejaVuSans-Bold.ttf",
    "DejaVuSans.ttf",
    "NotoSansSymbols2-Regular.ttf",
    "ARIALUNI.TTF",
]

ARABIC_FALLBACKS = [
    "tahomabd.ttf",
    "arialbd.ttf",
    "NotoSansArabic-Bold.ttf",
    "NotoNaskhArabic-Bold.ttf",
    "DejaVuSans-Bold.ttf",
]

SYSTEM_FONT_DIRS = [
    Path("C:/Windows/Fonts"),
    Path("/usr/share/fonts"),
    Path("/usr/local/share/fonts"),
    Path("/System/Library/Fonts"),
    Path("/Library/Fonts"),
]


class FontManager:
    def __init__(self, custom_dir: Path | None = None) -> None:
        self.custom_dir = custom_dir
        self._index: dict[str, Path] = {}
        self.refresh()

    def refresh(self) -> None:
        index: dict[str, Path] = {}
        dirs: list[Path] = []
        if self.custom_dir and self.custom_dir.exists():
            dirs.append(self.custom_dir)
        dirs.extend(SYSTEM_FONT_DIRS)

        for root in dirs:
            if not root.exists():
                continue
            try:
                for p in root.rglob("*"):
                    if p.is_file() and p.suffix.lower() in (".ttf", ".otf"):
                        key = p.name.lower()
                        # First match wins so custom fonts/ overrides system fonts
                        index.setdefault(key, p)
            except OSError as exc:
                logger.debug("Skipping font dir %s: %s", root, exc)

        self._index = index

    def _find_first(self, candidates: list[str]) -> Path | None:
        for name in candidates:
            found = self._index.get(name.lower())
            if found:
                return found
        return None

    def resolve_preset_path(self, font_key: str) -> Path | None:
        cands = FONT_CANDIDATES.get(font_key, FONT_CANDIDATES["bold"])
        found = self._find_first(cands)
        if found:
            return found
        # Generic fallback to any bold/regular font available
        return self._find_first(FONT_CANDIDATES["bold"] + ETHIOPIC_FALLBACKS)

    def resolve_ethiopic_path(self, font_key: str) -> Path | None:
        if font_key == "nyala":
            return self._find_first(["nyala.ttf", *ETHIOPIC_FALLBACKS])
        return self._find_first(ETHIOPIC_FALLBACKS)

    def resolve_symbol_path(self) -> Path | None:
        return self._find_first(SYMBOL_FALLBACKS + FONT_CANDIDATES["bold"])

    def resolve_arabic_path(self) -> Path | None:
        return self._find_first(ARABIC_FALLBACKS)

    @lru_cache(maxsize=256)
    def _load(self, path_str: str, size: int) -> ImageFont.FreeTypeFont:
        return ImageFont.truetype(path_str, size=size)

    def load_font(self, path: Path | None, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
        if path is None:
            return ImageFont.load_default()
        try:
            return self._load(str(path), max(8, int(size)))
        except OSError:
            return ImageFont.load_default()

    def font_for_char(self, ch: str, font_key: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
        cp = ord(ch)
        # Ethiopic (Ge'ez) & Ethiopic Supplement/Extended blocks
        if (0x1200 <= cp <= 0x137F) or (0x1380 <= cp <= 0x139F) or (0x2D80 <= cp <= 0x2DDF) or (0xAB00 <= cp <= 0xAB2F):
            return self.load_font(self.resolve_ethiopic_path(font_key), size)
        # Arabic blocks
        if (0x0600 <= cp <= 0x06FF) or (0x0750 <= cp <= 0x077F) or (0x08A0 <= cp <= 0x08FF):
            return self.load_font(self.resolve_arabic_path(), size)
        # Symbols / Dingbats / Geometric / Arrows / Misc Emoji
        if cp >= 0x2000 and not (0x2018 <= cp <= 0x201F) and ch not in ("—", "–", "•", "…"):
            # Keep Ethiopic punctuation covered above; try preset first if common symbol
            sym = self.resolve_symbol_path()
            if sym:
                return self.load_font(sym, size)
        return self.load_font(self.resolve_preset_path(font_key), size)

    def split_runs(self, text: str, font_key: str, size: int) -> list[tuple[str, ImageFont.FreeTypeFont | ImageFont.ImageFont]]:
        """Group consecutive characters that map to the same font file."""
        runs: list[tuple[str, ImageFont.FreeTypeFont | ImageFont.ImageFont]] = []
        cur_chars: list[str] = []
        cur_font: ImageFont.FreeTypeFont | ImageFont.ImageFont | None = None
        cur_key: str | None = None

        for ch in text:
            f = self.font_for_char(ch, font_key, size)
            f_key = getattr(f, "path", "__default__")
            if f_key == cur_key:
                cur_chars.append(ch)
            else:
                if cur_chars and cur_font is not None:
                    runs.append(("".join(cur_chars), cur_font))
                cur_chars = [ch]
                cur_font = f
                cur_key = f_key

        if cur_chars and cur_font is not None:
            runs.append(("".join(cur_chars), cur_font))
        return runs
