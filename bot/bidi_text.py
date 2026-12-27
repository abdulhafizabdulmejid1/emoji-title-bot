"""RTL & complex-script shaping helper for Arabic, Persian (Farsi), and mixed bidi text."""
from __future__ import annotations

try:
    import arabic_reshaper
    from bidi.algorithm import get_display

    BIDI_AVAILABLE = True
except ImportError:
    arabic_reshaper = None  # type: ignore[assignment]
    get_display = None  # type: ignore[assignment]
    BIDI_AVAILABLE = False


def has_rtl_script(text: str) -> bool:
    for ch in text or "":
        cp = ord(ch)
        if (
            (0x0600 <= cp <= 0x06FF)
            or (0x0750 <= cp <= 0x077F)
            or (0x08A0 <= cp <= 0x08FF)
            or (0xFB50 <= cp <= 0xFDFF)
            or (0xFE70 <= cp <= 0xFEFF)
            or (0x0590 <= cp <= 0x05FF)
        ):
            return True
    return False


def shape_for_render(text: str) -> str:
    """Shape connected Arabic/Persian glyphs and apply proper RTL visual ordering."""
    if not text or not has_rtl_script(text):
        return text
    if not BIDI_AVAILABLE or arabic_reshaper is None or get_display is None:
        return text
    try:
        reshaped = arabic_reshaper.reshape(text)
        return str(get_display(reshaped))
    except Exception:
        return text
