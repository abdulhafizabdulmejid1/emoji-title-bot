"""Universal adaptive text-layout, fitting, and rendering engine for TEXT 2 EMOJI.

Shared across ALL rendering pipelines (3D glossy badges, Studio animated/static banners,
photo-to-sticker captions, and TGS line fitting) so previews and exported files always
use the exact same bounding-box, font-scaling, casing, spacing, and centering math.
"""
from __future__ import annotations

import math
import unicodedata
from dataclasses import dataclass, field
from typing import Sequence

from PIL import Image, ImageDraw, ImageFilter

from .bidi_text import shape_for_render
from .fonts import FontManager


class TextCannotFitError(ValueError):
    """Raised when replacement text cannot fit cleanly inside a template's safe area at minFontSize."""

    def __init__(self, text: str, suggestion: str) -> None:
        self.text = text
        self.suggestion = suggestion
        super().__init__(
            f"Text '{text}' is too long to fit cleanly inside this template. Try a shorter phrase like '{suggestion}'."
        )


def _suggest_shorter(text: str, max_chars: int = 12) -> str:
    clean = " ".join((text or "").split()).strip()
    if len(clean) <= max_chars:
        return clean
    words = clean.split()
    if len(words) >= 2 and len(words[0]) <= max_chars:
        acc = words[0]
        for w in words[1:]:
            if len(acc) + 1 + len(w) <= max_chars:
                acc = f"{acc} {w}"
            else:
                break
        return acc
    return clean[:max_chars].rstrip()


@dataclass(frozen=True)
class TextStyleSpec:
    """Complete saved typography configuration for a template or overlay."""

    font_key: str = "impact"
    font_weight: str = "bold"
    uppercase: bool = False          # Preserve user casing by default!
    letter_spacing: float = 0.015    # Extra tracking in `em` units (consistent across sizes)
    fill_top: tuple[int, int, int] = (255, 255, 255)
    fill_bot: tuple[int, int, int] = (232, 238, 248)
    stroke_rgb: tuple[int, int, int] = (12, 18, 30)
    stroke_ratio: float = 0.0        # Subtle stroke ratio of font_size (0 = clean no hard border)
    shadow_rgb: tuple[int, int, int] = (10, 14, 24)
    shadow_alpha: int = 135
    shadow_offset: tuple[float, float] = (0.04, 0.06)  # ratio of font_size
    shadow_blur: float = 0.06        # ratio of font_size
    extrude_steps: int = 0           # subtle 3D depth steps (0 for clean glossy badges)
    shear_x: float = 0.0             # horizontal italic lean (disabled for upright scripts)
    angle_deg: float = 0.0           # CCW tilt matching painted badge orientation
    align: str = "center"            # "center" | "left" | "right"
    min_font_size: int = 10
    max_font_size: int = 240
    line_gap_ratio: float = 0.14
    safe_pad_x: float = 0.06         # fraction of safe box width reserved as margin
    safe_pad_y: float = 0.08         # fraction of safe box height reserved as margin
    gloss_highlight: bool = True
    is_dark_text: bool = False       # True for dark letters on bright yellow/gold badges
    max_lines: int = 2


@dataclass(frozen=True)
class LineMetrics:
    width: float
    top: int
    bot: int
    x_min_ink: float
    x_max_ink: float


@dataclass(frozen=True)
class TextLayout:
    raw_lines: tuple[str, ...]
    shaped_lines: tuple[str, ...]
    font_key: str
    font_size: int
    letter_spacing_px: float
    metrics: tuple[LineMetrics, ...]
    total_w: float
    total_h: float
    gap_px: float
    upright: bool
    effective_shear: float
    effective_angle: float


def is_upright_script(text: str) -> bool:
    """Return True for scripts that should stay upright (no synthetic italic shear/tilt)."""
    for ch in text:
        cp = ord(ch)
        if (
            0x1200 <= cp <= 0x137F   # Ethiopic (Amharic, Tigrinya)
            or 0x0600 <= cp <= 0x06FF # Arabic / Persian
            or 0x0750 <= cp <= 0x077F # Arabic Supplement
            or 0x08A0 <= cp <= 0x08FF # Arabic Extended-A
            or 0xFB50 <= cp <= 0xFDFF # Arabic Presentation Forms-A
            or 0xFE70 <= cp <= 0xFEFF # Arabic Presentation Forms-B
            or 0x0900 <= cp <= 0x097F # Devanagari
            or 0x4E00 <= cp <= 0x9FFF # CJK Unified
            or 0x3040 <= cp <= 0x30FF # Japanese Kana
        ):
            return True
    return False


def _is_connected_script(text: str) -> bool:
    """Scripts where adding inter-character letter spacing breaks cursive ligatures."""
    for ch in text:
        cp = ord(ch)
        if (
            0x0600 <= cp <= 0x06FF
            or 0x0750 <= cp <= 0x077F
            or 0x08A0 <= cp <= 0x08FF
            or 0xFB50 <= cp <= 0xFDFF
            or 0xFE70 <= cp <= 0xFEFF
            or 0x0900 <= cp <= 0x097F
        ):
            return True
    return False


def normalize_case(text: str, uppercase: bool = False, lowercase: bool = False) -> str:
    """Preserve exact user casing unless explicitly requested."""
    if uppercase and not lowercase:
        return text.upper()
    if lowercase and not uppercase:
        return text.lower()
    return text


def _iter_grapheme_clusters(text: str) -> list[str]:
    """Group each base code point with following combining marks so accents stay attached under tracking."""
    clusters: list[str] = []
    for ch in text:
        if clusters and (unicodedata.combining(ch) != 0 or unicodedata.category(ch) in ("Mn", "Mc", "Me")):
            clusters[-1] += ch
        else:
            clusters.append(ch)
    return clusters


def _cluster_runs(fonts: FontManager, text: str, font_key: str, font_size: int) -> list[tuple[str, object]]:
    """Pair each grapheme cluster with the font resolved for its base code point."""
    out: list[tuple[str, object]] = []
    for cl in _iter_grapheme_clusters(text):
        runs = fonts.split_runs(cl[0], font_key, font_size)
        f = runs[0][1] if runs else fonts.split_runs(cl, font_key, font_size)[0][1]
        out.append((cl, f))
    return out


def _glyph_advance(f, ch: str) -> float:
    if hasattr(f, "getlength"):
        try:
            return float(f.getlength(ch))
        except Exception:
            pass
    bb = f.getbbox(ch)
    return float(bb[2] - bb[0])


def measure_line_metrics(
    fonts: FontManager,
    shaped_line: str,
    font_key: str,
    font_size: int,
    letter_spacing_px: float = 0.0,
) -> LineMetrics:
    """Measure exact advance width, ink horizontal bounds, and baseline-relative vertical bounds."""
    if not shaped_line:
        return LineMetrics(0.0, -font_size, 0, 0.0, 0.0)

    # Disable inter-glyph tracking for cursive scripts so Arabic/Indic ligatures stay joined!
    track = 0.0 if _is_connected_script(shaped_line) else float(letter_spacing_px)
    runs = fonts.split_runs(shaped_line, font_key, font_size)
    if track == 0.0:
        cur_x = 0.0
        min_top = 10**9
        max_bot = -10**9
        x_min_ink = 1e9
        x_max_ink = -1e9
        for seg, f in runs:
            try:
                bb = f.getbbox(seg, anchor="ls")
                min_top = min(min_top, bb[1])
                max_bot = max(max_bot, bb[3])
                x_min_ink = min(x_min_ink, cur_x + bb[0])
                x_max_ink = max(x_max_ink, cur_x + bb[2])
            except (TypeError, ValueError):
                bb = f.getbbox(seg)
                min_top = min(min_top, -(bb[3] - bb[1]))
                max_bot = max(max_bot, 0)
                x_min_ink = min(x_min_ink, cur_x + bb[0])
                x_max_ink = max(x_max_ink, cur_x + bb[2])
            cur_x += _glyph_advance(f, seg)
        if min_top > max_bot:
            min_top, max_bot = -font_size, 0
        if x_min_ink > x_max_ink:
            x_min_ink, x_max_ink = 0.0, cur_x
        return LineMetrics(cur_x, int(min_top), int(max_bot), float(x_min_ink), float(x_max_ink))

    # Per-cluster tracking keeps combining marks glued to base letters
    cur_x = 0.0
    min_top = 10**9
    max_bot = -10**9
    x_min_ink = 1e9
    x_max_ink = -1e9
    clusters = _cluster_runs(fonts, shaped_line, font_key, font_size)
    total_clusters = len(clusters)
    for idx, (cl, f) in enumerate(clusters):
        try:
            bb = f.getbbox(cl, anchor="ls")
            min_top = min(min_top, bb[1])
            max_bot = max(max_bot, bb[3])
            x_min_ink = min(x_min_ink, cur_x + bb[0])
            x_max_ink = max(x_max_ink, cur_x + bb[2])
        except (TypeError, ValueError):
            bb = f.getbbox(cl)
            min_top = min(min_top, -(bb[3] - bb[1]))
            max_bot = max(max_bot, 0)
            x_min_ink = min(x_min_ink, cur_x + bb[0])
            x_max_ink = max(x_max_ink, cur_x + bb[2])
        cur_x += _glyph_advance(f, cl)
        if idx + 1 < total_clusters:
            cur_x += track
    if min_top > max_bot:
        min_top, max_bot = -font_size, 0
    if x_min_ink > x_max_ink:
        x_min_ink, x_max_ink = 0.0, cur_x
    return LineMetrics(cur_x, int(min_top), int(max_bot), float(x_min_ink), float(x_max_ink))


def split_balanced_lines(
    text: str,
    fonts: FontManager,
    font_key: str,
    max_w: float,
    max_h: float,
    *,
    max_lines: int = 2,
    line_gap_ratio: float = 0.14,
    letter_spacing: float = 0.0,
    min_font_size: int = 8,
    stroke_ratio: float = 0.0,
    shear_x: float = 0.0,
    angle_deg: float = 0.0,
    extrude_steps: int = 0,
) -> list[str]:
    """Honor explicit line breaks (never dropping overflow) or choose balanced 2-line split."""
    raw = (text or "").replace("|", "\n")
    if "\n" in raw:
        parts = [" ".join(p.split()) for p in raw.splitlines() if p.strip()]
        if not parts:
            return ["TEXT"]
        if len(parts) <= max_lines:
            return parts
        # Never silently discard text past max_lines: merge overflow cleanly onto last line!
        return parts[: max_lines - 1] + [" ".join(parts[max_lines - 1 :])]

    clean = " ".join(raw.split()).strip()
    if not clean:
        return ["TEXT"]
    single = [clean]
    if max_lines < 2 or " " not in clean:
        return single

    words = clean.split()
    if len(words) < 2:
        return single

    min_sz = max(4, int(min_font_size))
    single_fits_min = _fits_at_size(
        fonts,
        [shape_for_render(clean)],
        font_key,
        min_sz,
        max_w,
        max_h,
        line_gap_ratio,
        letter_spacing,
        stroke_ratio,
        shear_x,
        angle_deg,
        extrude_steps,
    )
    # Compare 1-line vs balanced 2-line fit; if 1-line cannot meet min_sz, accept ANY 2-line split that can!
    sz1 = _fit_size_raw(
        fonts, single, font_key, max_w, max_h, line_gap_ratio, letter_spacing, min_sz, 260,
        stroke_ratio=stroke_ratio, shear_x=shear_x, angle_deg=angle_deg, extrude_steps=extrude_steps,
    )
    best_lines = single
    best_sz = sz1
    best_balance = 1.0
    best_fits_min = single_fits_min
    for cut in range(1, len(words)):
        pair = [" ".join(words[:cut]), " ".join(words[cut:])]
        pair_shaped = [shape_for_render(ln) for ln in pair]
        pair_fits_min = _fits_at_size(
            fonts, pair_shaped, font_key, min_sz, max_w, max_h, line_gap_ratio, letter_spacing,
            stroke_ratio, shear_x, angle_deg, extrude_steps,
        )
        sz2 = _fit_size_raw(
            fonts, pair_shaped, font_key, max_w, max_h, line_gap_ratio, letter_spacing, min_sz, 260,
            stroke_ratio=stroke_ratio, shear_x=shear_x, angle_deg=angle_deg, extrude_steps=extrude_steps,
            already_shaped=True,
        )
        l_short = min(len(pair[0]), len(pair[1]))
        l_long = max(len(pair[0]), len(pair[1]), 1)
        bal = l_short / l_long
        rescues_min = (not best_fits_min) and pair_fits_min
        beats_1line = best_fits_min and pair_fits_min and (
            (best_lines == single and sz2 > best_sz * 1.15)
            or (best_lines != single and (sz2 > best_sz * 1.04 or (sz2 >= best_sz * 0.96 and bal > best_balance)))
        )
        if rescues_min or (not single_fits_min and best_fits_min and pair_fits_min and (sz2 > best_sz * 1.04 or (sz2 >= best_sz * 0.96 and bal > best_balance))) or beats_1line:
            best_sz = sz2
            best_lines = pair
            best_balance = bal
            best_fits_min = pair_fits_min
    return best_lines


def _fits_at_size(
    fonts: FontManager,
    shaped: Sequence[str],
    font_key: str,
    sz: int,
    max_w: float,
    max_h: float,
    line_gap_ratio: float,
    letter_spacing: float,
    stroke_ratio: float,
    shear_x: float,
    angle_deg: float,
    extrude_steps: int,
) -> bool:
    rad = abs(math.radians(angle_deg))
    cos_a = abs(math.cos(rad))
    sin_a = abs(math.sin(rad))
    track_px = sz * letter_spacing
    stroke_px = sz * stroke_ratio
    metrics = [measure_line_metrics(fonts, ln, font_key, sz, track_px) for ln in shaped]
    gap = sz * line_gap_ratio
    raw_h = sum(m.bot - m.top for m in metrics) + gap * max(0, len(metrics) - 1)
    raw_w = max((max(m.width, m.x_max_ink - m.x_min_ink) for m in metrics), default=0.0)
    ink_w = raw_w + stroke_px * 2.0 + extrude_steps + abs(shear_x) * raw_h
    ink_h = raw_h + stroke_px * 2.0 + extrude_steps
    if rad > 0.003:
        proj_w = ink_w * cos_a + ink_h * sin_a
        proj_h = ink_w * sin_a + ink_h * cos_a
    else:
        proj_w, proj_h = ink_w, ink_h
    return proj_w <= max_w and proj_h <= max_h


def _fit_size_raw(
    fonts: FontManager,
    raw_lines: Sequence[str],
    font_key: str,
    max_w: float,
    max_h: float,
    line_gap_ratio: float,
    letter_spacing: float,
    min_sz: int,
    max_sz: int,
    stroke_ratio: float = 0.0,
    shear_x: float = 0.0,
    angle_deg: float = 0.0,
    extrude_steps: int = 0,
    ss: int = 1,
    raise_on_overflow: bool = False,
    already_shaped: bool = False,
) -> int:
    shaped = list(raw_lines) if already_shaped else [shape_for_render(ln) for ln in raw_lines]
    lo = max(4, int(min_sz))
    hi = max(lo, int(max_sz))
    if not _fits_at_size(fonts, shaped, font_key, lo, max_w, max_h, line_gap_ratio, letter_spacing, stroke_ratio, shear_x, angle_deg, extrude_steps):
        if raise_on_overflow:
            joined = " ".join(raw_lines)
            raise TextCannotFitError(joined, _suggest_shorter(joined, max_chars=max(4, min(14, len(joined) // 2))))
        return lo

    best = lo
    lo_b, hi_b = lo, hi
    while lo_b <= hi_b:
        mid = (lo_b + hi_b) // 2
        if _fits_at_size(fonts, shaped, font_key, mid, max_w, max_h, line_gap_ratio, letter_spacing, stroke_ratio, shear_x, angle_deg, extrude_steps):
            best = mid
            lo_b = mid + 1
        else:
            hi_b = mid - 1
    _ = ss
    return best


def fit_text_layout(
    fonts: FontManager,
    text: str,
    box_w: float,
    box_h: float,
    spec: TextStyleSpec,
    *,
    ss: int = 1,
    already_split: Sequence[str] | None = None,
    raise_on_overflow: bool = False,
) -> TextLayout:
    """Compute the single source-of-truth layout used by BOTH preview & exported output."""
    from .presets import default_font_for_text

    clean_text = normalize_case((text or "").strip(), uppercase=spec.uppercase)
    if not clean_text:
        clean_text = "TEXT"
    upright = is_upright_script(clean_text)
    font_key = default_font_for_text(clean_text, spec.font_key)
    eff_shear = 0.0 if upright else float(spec.shear_x)
    eff_angle = 0.0 if upright else float(spec.angle_deg)
    eff_track = 0.0 if _is_connected_script(clean_text) else float(spec.letter_spacing)

    safe_w = max(12.0, box_w * (1.0 - 2.0 * spec.safe_pad_x))
    safe_h = max(10.0, box_h * (1.0 - 2.0 * spec.safe_pad_y))

    if already_split is not None and len(already_split) > 0:
        raw_lines = [normalize_case(ln.strip(), uppercase=spec.uppercase) for ln in already_split if ln.strip()]
        if not raw_lines:
            raw_lines = [clean_text]
    else:
        raw_lines = split_balanced_lines(
            clean_text,
            fonts,
            font_key,
            safe_w,
            safe_h,
            max_lines=spec.max_lines,
            line_gap_ratio=spec.line_gap_ratio,
            letter_spacing=eff_track,
            min_font_size=spec.min_font_size * ss,
            stroke_ratio=spec.stroke_ratio,
            shear_x=eff_shear,
            angle_deg=eff_angle,
            extrude_steps=spec.extrude_steps * ss,
        )

    shaped_lines = tuple(shape_for_render(ln) for ln in raw_lines)
    font_size = _fit_size_raw(
        fonts,
        shaped_lines,
        font_key,
        safe_w,
        safe_h,
        spec.line_gap_ratio,
        eff_track,
        spec.min_font_size * ss,
        spec.max_font_size * ss,
        stroke_ratio=spec.stroke_ratio,
        shear_x=eff_shear,
        angle_deg=eff_angle,
        extrude_steps=spec.extrude_steps * ss,
        ss=ss,
        raise_on_overflow=raise_on_overflow,
        already_shaped=True,
    )
    track_px = font_size * eff_track
    metrics = tuple(measure_line_metrics(fonts, ln, font_key, font_size, track_px) for ln in shaped_lines)
    gap_px = font_size * spec.line_gap_ratio
    total_w = max((max(m.width, m.x_max_ink - m.x_min_ink) for m in metrics), default=0.0)
    total_h = sum(m.bot - m.top for m in metrics) + gap_px * max(0, len(metrics) - 1)
    return TextLayout(
        raw_lines=tuple(raw_lines),
        shaped_lines=shaped_lines,
        font_key=font_key,
        font_size=font_size,
        letter_spacing_px=track_px,
        metrics=metrics,
        total_w=total_w,
        total_h=total_h,
        gap_px=gap_px,
        upright=upright,
        effective_shear=eff_shear,
        effective_angle=eff_angle,
    )


def _draw_tracked_mask(
    canvas_size: tuple[int, int],
    fonts: FontManager,
    layout: TextLayout,
    *,
    stroke_width: int = 0,
    align: str = "center",
) -> Image.Image:
    w, h = canvas_size
    mask = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(mask)
    cur_y = (h - layout.total_h) / 2.0
    block_left = (w - layout.total_w) / 2.0

    for line, m in zip(layout.shaped_lines, layout.metrics):
        baseline_y = cur_y - m.top
        # Exact optical horizontal alignment using ink width vs advance width
        eff_w = max(m.width, m.x_max_ink - m.x_min_ink)
        if align == "left":
            cur_x = block_left
        elif align == "right":
            cur_x = block_left + (layout.total_w - m.width)
        else:
            # Center by ink bounds so leading/trailing bearings never push text off-center!
            ink_center = (m.x_min_ink + m.x_max_ink) * 0.5
            cur_x = (w * 0.5) - ink_center
        _ = eff_w

        track = 0.0 if _is_connected_script(line) else layout.letter_spacing_px
        runs = fonts.split_runs(line, layout.font_key, layout.font_size)
        if track == 0.0:
            for seg, f in runs:
                try:
                    draw.text(
                        (cur_x, baseline_y),
                        seg,
                        font=f,
                        fill=255,
                        anchor="ls",
                        stroke_width=stroke_width,
                        stroke_fill=255,
                    )
                except (TypeError, ValueError):
                    draw.text(
                        (cur_x, cur_y),
                        seg,
                        font=f,
                        fill=255,
                        stroke_width=stroke_width,
                        stroke_fill=255,
                    )
                cur_x += _glyph_advance(f, seg)
        else:
            clusters = _cluster_runs(fonts, line, layout.font_key, layout.font_size)
            total_clusters = len(clusters)
            for idx, (cl, f) in enumerate(clusters):
                try:
                    draw.text(
                        (cur_x, baseline_y),
                        cl,
                        font=f,
                        fill=255,
                        anchor="ls",
                        stroke_width=stroke_width,
                        stroke_fill=255,
                    )
                except (TypeError, ValueError):
                    draw.text(
                        (cur_x, cur_y),
                        cl,
                        font=f,
                        fill=255,
                        stroke_width=stroke_width,
                        stroke_fill=255,
                    )
                cur_x += _glyph_advance(f, cl)
                if idx + 1 < total_clusters:
                    cur_x += track
        cur_y += (m.bot - m.top) + layout.gap_px
    return mask


def _vgrad_rgba(w: int, h: int, top_rgb: tuple[int, int, int], bot_rgb: tuple[int, int, int]) -> Image.Image:
    col = Image.new("RGBA", (1, max(1, h)))
    px = []
    denom = max(1, h - 1)
    for y in range(max(1, h)):
        t = y / denom
        ts = t * t * (3.0 - 2.0 * t)
        px.append((
            int(round(top_rgb[0] + (bot_rgb[0] - top_rgb[0]) * ts)),
            int(round(top_rgb[1] + (bot_rgb[1] - top_rgb[1]) * ts)),
            int(round(top_rgb[2] + (bot_rgb[2] - top_rgb[2]) * ts)),
            255,
        ))
    col.putdata(px)
    return col.resize((max(1, w), max(1, h)), Image.Resampling.NEAREST)


def render_styled_text_layer(
    fonts: FontManager,
    text: str,
    target_w: int,
    target_h: int,
    spec: TextStyleSpec,
    *,
    ss: int = 3,
    already_split: Sequence[str] | None = None,
    raise_on_overflow: bool = False,
) -> tuple[Image.Image, TextLayout]:
    """Render perfectly fitted, crisp, centered text RGBA cropped & guaranteed inside (target_w, target_h).

    NEVER distorts aspect ratio. NEVER clips borders. Re-centers on ACTUAL tight ink bbox after
    italic shear and rotation so the visual center matches the template's exact safe-zone center.
    """
    tw_ss = max(16, int(round(target_w * ss)))
    th_ss = max(14, int(round(target_h * ss)))
    layout = fit_text_layout(
        fonts, text, float(tw_ss), float(th_ss), spec,
        ss=ss, already_split=already_split, raise_on_overflow=raise_on_overflow,
    )

    stroke_w = int(round(layout.font_size * spec.stroke_ratio)) if spec.stroke_ratio > 0 else 0
    # Size canvas to fit measured text when raise_on_overflow=False fell back to minFontSize!
    # Preserves exact existing canvas dimensions when text already fits inside (tw_ss, th_ss).
    pad_ss = max(24 * ss, int(layout.font_size * 0.65))
    ext_px = spec.extrude_steps * ss
    eff_draw_w = int(math.ceil(layout.total_w + stroke_w * 2 + ext_px))
    eff_draw_h = int(math.ceil(layout.total_h + stroke_w * 2 + ext_px))
    cw = max(tw_ss, eff_draw_w) + pad_ss * 2
    ch = max(th_ss, eff_draw_h) + pad_ss * 2
    face_mask = _draw_tracked_mask((cw, ch), fonts, layout, stroke_width=0, align=spec.align)
    base_mask = (
        _draw_tracked_mask((cw, ch), fonts, layout, stroke_width=stroke_w, align=spec.align)
        if stroke_w > 0
        else face_mask
    )

    layer = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    # 1. Soft drop shadow (subtle & crisp, matching real glossy 3D badge lighting)
    if spec.shadow_alpha > 0:
        blur_r = max(1.0, layout.font_size * spec.shadow_blur)
        sx = int(round(layout.font_size * spec.shadow_offset[0]))
        sy = int(round(layout.font_size * spec.shadow_offset[1]))
        sh_mask = base_mask.filter(ImageFilter.GaussianBlur(radius=blur_r))
        sh_col = Image.new("RGBA", (cw, ch), (*spec.shadow_rgb, min(255, int(spec.shadow_alpha))))
        layer.paste(sh_col, (sx, sy), sh_mask)

    # 2. Optional subtle 3D depth extrusion (strictly opt-in per template)
    if spec.extrude_steps > 0 and not spec.is_dark_text:
        ext_col = Image.new("RGBA", (cw, ch), (*spec.stroke_rgb, 240))
        for step in range(spec.extrude_steps * ss, 0, -1):
            layer.paste(ext_col, (step // 2, step), base_mask)

    # 3. Clean thin outline stroke (only if template specifies stroke_ratio > 0)
    if stroke_w > 0:
        st_col = Image.new("RGBA", (cw, ch), (*spec.stroke_rgb, 245))
        layer.paste(st_col, (0, 0), base_mask)

    # 4. Vertical glossy gradient fill anchored strictly to the actual face ink height!
    f_bbox = face_mask.getbbox()
    if f_bbox:
        fy0, fy1 = f_bbox[1], f_bbox[3]
        grad_strip = _vgrad_rgba(cw, max(1, fy1 - fy0), spec.fill_top, spec.fill_bot)
        if spec.gloss_highlight and not spec.is_dark_text:
            gloss = Image.new("RGBA", grad_strip.size, (0, 0, 0, 0))
            gd = ImageDraw.Draw(gloss)
            gd.rectangle((0, 0, cw, max(1, int(grad_strip.height * 0.44))), fill=(255, 255, 255, 42))
            grad_strip = Image.alpha_composite(grad_strip, gloss)
        full_fill = Image.new("RGBA", (cw, ch), (*spec.fill_bot, 255))
        full_fill.paste(grad_strip, (0, fy0))
    else:
        full_fill = _vgrad_rgba(cw, ch, spec.fill_top, spec.fill_bot)
    layer.paste(full_fill, (0, 0), face_mask)

    # 5. Shear & rotate around exact image center (expand=True prevents ANY corner clipping!)
    if abs(layout.effective_shear) > 0.005:
        sh = layout.effective_shear
        extra_x = int(math.ceil(abs(sh) * ch * 0.5)) + 8
        scw = cw + extra_x * 2
        padded = Image.new("RGBA", (scw, ch), (0, 0, 0, 0))
        padded.paste(layer, (extra_x, 0))
        layer = padded.transform(
            (scw, ch),
            Image.Transform.AFFINE,
            (1.0, sh, -sh * (ch * 0.5), 0.0, 1.0, 0.0),
            resample=Image.Resampling.BICUBIC,
        )

    if abs(layout.effective_angle) > 0.2:
        layer = layer.rotate(layout.effective_angle, resample=Image.Resampling.BICUBIC, expand=True)

    # 6. Crop strictly to ACTUAL ink bounding box — guarantees exact optical centering!
    bbox = layer.getbbox()
    if bbox:
        layer = layer.crop(bbox)

    # 7. Downsample cleanly to target pixel resolution (preserving exact aspect ratio — NEVER distort!)
    lw = max(1, int(round(layer.width / ss)))
    lh = max(1, int(round(layer.height / ss)))
    small = layer.resize((lw, lh), Image.Resampling.LANCZOS)

    # Final mathematical safety guard: uniformly shrink if even 1px exceeds target box
    max_fit_w = max(8, int(round(target_w * (1.0 - spec.safe_pad_x * 0.5))))
    max_fit_h = max(8, int(round(target_h * (1.0 - spec.safe_pad_y * 0.5))))
    if small.width > max_fit_w or small.height > max_fit_h:
        rat = min(max_fit_w / small.width, max_fit_h / small.height)
        nw = max(1, int(round(small.width * rat)))
        nh = max(1, int(round(small.height * rat)))
        small = small.resize((nw, nh), Image.Resampling.LANCZOS)

    return small, layout
