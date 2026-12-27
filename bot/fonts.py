from __future__ import annotations

import logging
import urllib.request
from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

logger = logging.getLogger(__name__)

# Small SIL OFL fonts fetched automatically on minimal Linux containers (e.g. SillyDev)
# if no Ethiopic/Bold system fonts are preinstalled.
AUTO_FONTS: list[tuple[str, str]] = [
    (
        "NotoSans-Bold.ttf",
        "https://github.com/googlefonts/noto-fonts/raw/main/hinted/ttf/NotoSans/NotoSans-Bold.ttf",
    ),
    (
        "NotoSansEthiopic-Bold.ttf",
        "https://github.com/googlefonts/noto-fonts/raw/main/hinted/ttf/NotoSansEthiopic/NotoSansEthiopic-Bold.ttf",
    ),
    (
        "NotoSerifEthiopic-Bold.ttf",
        "https://github.com/googlefonts/noto-fonts/raw/main/hinted/ttf/NotoSerifEthiopic/NotoSerifEthiopic-Bold.ttf",
    ),
    (
        "NotoSansEthiopic-Regular.ttf",
        "https://github.com/googlefonts/noto-fonts/raw/main/hinted/ttf/NotoSansEthiopic/NotoSansEthiopic-Regular.ttf",
    ),
]

# Cross-platform font candidates for each preset (checked in order).
FONT_CANDIDATES: dict[str, list[str]] = {
    "impact": [
        "Anton-Regular.ttf",
        "Impact.ttf",
        "impact.ttf",
        "seguibl.ttf",
        "arialbd.ttf",
        "NotoSans-Bold.ttf",
        "DejaVuSans-Bold.ttf",
        "LiberationSans-Bold.ttf",
    ],
    "bold": [
        "NotoSans-Bold.ttf",
        "arialbd.ttf",
        "tahomabd.ttf",
        "verdanab.ttf",
        "DejaVuSans-Bold.ttf",
        "LiberationSans-Bold.ttf",
    ],
    "geo": [
        "bahnschrift.ttf",
        "trebucbd.ttf",
        "calibrib.ttf",
        "NotoSansDisplay-Bold.ttf",
        "NotoSans-Bold.ttf",
        "DejaVuSans-Bold.ttf",
    ],
    "serif": [
        "georgiab.ttf",
        "timesbd.ttf",
        "NotoSerif-Bold.ttf",
        "NotoSerifEthiopic-Bold.ttf",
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
    "akira": [
        "AkiraExpanded.otf",
        "Anton-Regular.ttf",
        "NotoSans-Bold.ttf",
        "DejaVuSans-Bold.ttf",
    ],
    "inkfree": [
        "InkFree.ttf",
        "comicbd.ttf",
        "NotoSans-Bold.ttf",
        "DejaVuSans-Bold.ttf",
    ],
    "geez_futura": [
        "GeezFutura.ttf",
        "NotoSansEthiopic-Bold.ttf",
        "ebrimabd.ttf",
    ],
    "nokia_bold": [
        "NokiaPureBold.ttf",
        "NotoSansEthiopic-Bold.ttf",
        "ebrimabd.ttf",
    ],
    "habesha_stencil": [
        "HabeshaStencil.ttf",
        "NotoSansEthiopic-Bold.ttf",
        "ebrimabd.ttf",
    ],
    "yeshuah": [
        "Yeshuah.otf",
        "NotoSansEthiopic-Bold.ttf",
        "ebrimabd.ttf",
    ],
    "benaiah": [
        "Benaiah.ttf",
        "NotoSerifEthiopic-Bold.ttf",
        "nyala.ttf",
    ],
    "ebrima": [
        "NotoSansEthiopic-Bold.ttf",
        "ebrimabd.ttf",
        "ebrima.ttf",
        "NotoSansEthiopic-Regular.ttf",
        "AbyssinicaSIL-Regular.ttf",
        "nyala.ttf",
    ],
    "nyala": [
        "NotoSerifEthiopic-Bold.ttf",
        "nyala.ttf",
        "NotoSerifEthiopic-Regular.ttf",
        "AbyssinicaSIL-Regular.ttf",
        "ebrimabd.ttf",
    ],
    "abyssinica": [
        "AbyssinicaSIL-Regular.ttf",
        "NotoSerifEthiopic-Bold.ttf",
        "nyala.ttf",
        "NotoSansEthiopic-Bold.ttf",
        "ebrimabd.ttf",
    ],
    "ethiopic_light": [
        "NotoSansEthiopic-Regular.ttf",
        "ebrima.ttf",
        "NotoSansEthiopic-Bold.ttf",
        "AbyssinicaSIL-Regular.ttf",
        "nyala.ttf",
    ],
}

ETHIOPIC_FALLBACKS = [
    "NotoSansEthiopic-Bold.ttf",
    "ebrimabd.ttf",
    "NotoSerifEthiopic-Bold.ttf",
    "nyala.ttf",
    "ebrima.ttf",
    "NotoSansEthiopic-Regular.ttf",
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
    "NotoSansArabic-Bold.ttf",
    "NotoNaskhArabic-Bold.ttf",
    "NotoSansArabic-Regular.ttf",
    "tahomabd.ttf",
    "arialbd.ttf",
    "DejaVuSans-Bold.ttf",
]

DEVANAGARI_FALLBACKS = [
    "NotoSansDevanagari-Bold.ttf",
    "NotoSansDevanagari-Regular.ttf",
    "NirmalaB.ttf",
    "Nirmala.ttf",
    "mangalb.ttf",
    "mangal.ttf",
]

CJK_FALLBACKS = [
    "wqy-zenhei.ttc",
    "NotoSansCJK-Bold.ttc",
    "NotoSansSC-Bold.otf",
    "NotoSansSC-Regular.otf",
    "msyhbd.ttc",
    "msyh.ttc",
    "simhei.ttf",
    "simsun.ttc",
]

CYRILLIC_FALLBACKS = [
    "NotoSans-Bold.ttf",
    "DejaVuSans-Bold.ttf",
    "LiberationSans-Bold.ttf",
    "arialbd.ttf",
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
                    if p.is_file() and p.suffix.lower() in (".ttf", ".otf", ".ttc"):
                        key = p.name.lower()
                        # First match wins so custom fonts/ overrides system fonts
                        index.setdefault(key, p)
            except OSError as exc:
                logger.debug("Skipping font dir %s: %s", root, exc)

        self._index = index

    def has_ethiopic_font(self) -> bool:
        return self.resolve_ethiopic_path("ebrima") is not None

    def ensure_cloud_fonts(self) -> None:
        """Best-effort download of compact OFL Latin + Ethiopic fonts on minimal Linux containers."""
        if not self.custom_dir:
            return
        if self.has_ethiopic_font() and self._find_first(["NotoSans-Bold.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"]):
            return
        self.custom_dir.mkdir(parents=True, exist_ok=True)
        changed = False
        for fname, url in AUTO_FONTS:
            dest = self.custom_dir / fname
            if dest.exists() and dest.stat().st_size > 20_000:
                continue
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "EmojiTitleBot/1.0"})
                with urllib.request.urlopen(req, timeout=20) as resp:
                    data = resp.read()
                if len(data) > 20_000:
                    dest.write_bytes(data)
                    logger.info("Downloaded font %s (%d bytes)", fname, len(data))
                    changed = True
            except Exception as exc:
                logger.warning("Could not fetch optional font %s: %s", fname, exc)
        if changed:
            self.refresh()
            self._load.cache_clear()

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
        custom_eth = {
            "geez_futura": "GeezFutura.ttf",
            "nokia_bold": "NokiaPureBold.ttf",
            "habesha_stencil": "HabeshaStencil.ttf",
            "yeshuah": "Yeshuah.otf",
            "benaiah": "Benaiah.ttf",
        }
        if font_key in custom_eth:
            return self._find_first([custom_eth[font_key], *ETHIOPIC_FALLBACKS])
        if font_key == "nyala":
            return self._find_first(["NotoSerifEthiopic-Bold.ttf", "nyala.ttf", "NotoSerifEthiopic-Regular.ttf", *ETHIOPIC_FALLBACKS])
        if font_key == "abyssinica":
            return self._find_first(["AbyssinicaSIL-Regular.ttf", "NotoSerifEthiopic-Bold.ttf", "nyala.ttf", *ETHIOPIC_FALLBACKS])
        if font_key == "ethiopic_light":
            return self._find_first(["NotoSansEthiopic-Regular.ttf", "ebrima.ttf", *ETHIOPIC_FALLBACKS])
        # Match serif English preset to serif Ethiopic for visual harmony on mixed text!
        if font_key == "serif":
            return self._find_first(["NotoSerifEthiopic-Bold.ttf", "nyala.ttf", *ETHIOPIC_FALLBACKS])
        return self._find_first(ETHIOPIC_FALLBACKS)

    def resolve_latin_path(self, font_key: str) -> Path | None:
        # Never let an Ethiopic-only font render English/Latin characters!
        # Our 5 custom Ethiopian display fonts (GeezFutura, NokiaPureBold, HabeshaStencil, Yeshuah, Benaiah)
        # all include matching display Latin glyphs, so keep them cohesive on mixed text!
        if font_key in ("nyala", "abyssinica"):
            return self.resolve_preset_path("serif")
        if font_key in ("ebrima", "ethiopic_light"):
            return self.resolve_preset_path("bold")
        return self.resolve_preset_path(font_key)

    def resolve_symbol_path(self) -> Path | None:
        return self._find_first(SYMBOL_FALLBACKS + FONT_CANDIDATES["bold"])

    def resolve_arabic_path(self) -> Path | None:
        return self._find_first(ARABIC_FALLBACKS)

    def resolve_devanagari_path(self) -> Path | None:
        return self._find_first(DEVANAGARI_FALLBACKS + FONT_CANDIDATES["bold"])

    def resolve_cjk_path(self) -> Path | None:
        return self._find_first(CJK_FALLBACKS + FONT_CANDIDATES["bold"])

    def resolve_cyrillic_path(self) -> Path | None:
        return self._find_first(CYRILLIC_FALLBACKS + FONT_CANDIDATES["bold"])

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
        # Arabic & Persian (including Presentation Forms A/B produced by arabic_reshaper!)
        if (
            (0x0600 <= cp <= 0x06FF)
            or (0x0750 <= cp <= 0x077F)
            or (0x08A0 <= cp <= 0x08FF)
            or (0xFB50 <= cp <= 0xFDFF)
            or (0xFE70 <= cp <= 0xFEFF)
        ):
            return self.load_font(self.resolve_arabic_path(), size)
        # Devanagari / Hindi
        if 0x0900 <= cp <= 0x097F:
            return self.load_font(self.resolve_devanagari_path(), size)
        # CJK (Chinese / Japanese / Korean)
        if (0x4E00 <= cp <= 0x9FFF) or (0x3400 <= cp <= 0x4DBF) or (0x3000 <= cp <= 0x303F) or (0xFF00 <= cp <= 0xFFEF):
            return self.load_font(self.resolve_cjk_path(), size)
        # Cyrillic (Russian etc.)
        if 0x0400 <= cp <= 0x04FF:
            return self.load_font(self.resolve_cyrillic_path(), size)
        # Symbols / Dingbats / Geometric / Arrows / Misc Emoji
        if cp >= 0x2000 and not (0x2018 <= cp <= 0x201F) and ch not in ("—", "–", "•", "…"):
            # Keep Ethiopic punctuation covered above; try preset first if common symbol
            sym = self.resolve_symbol_path()
            if sym:
                return self.load_font(sym, size)
        return self.load_font(self.resolve_latin_path(font_key), size)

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
