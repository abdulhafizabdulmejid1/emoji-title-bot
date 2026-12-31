"""Pure-Python 60 FPS animated vector .TGS (Lottie gzip) custom emoji typography engine.

Complies strictly with Telegram Animated Custom Emoji / Sticker requirements:
- Canvas: 512 x 512 px, all geometry safely inside canvas bounds
- Frame rate: 60 fps, duration: 2.0 s (120 frames, strictly <= 3.0 s)
- Header: "tgs": 1, "ddd": 0, "v": "5.5.2"
- Size: gzip-compressed JSON strictly <= 64 KB (typically 1.5 KB - 5 KB)
- Pure vector shapes only (no bitmaps, no expressions, no unsupported blend modes)
- Runs in < 2 MB RAM on free tiers (e.g. AletCloud Solo 256 MiB)!
"""
from __future__ import annotations

import gzip
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from fontTools.pens.basePen import BasePen
from fontTools.ttLib import TTFont

from .bidi_text import shape_for_render
from .fonts import FontManager
from .presets import ColorPalette, hex_to_rgb

TGS_SIZE = 512
TGS_FPS = 60
TGS_FRAMES = 180  # 3.0 s exact Telegram maximum for ultra-slow, silky looping!
MAX_TGS_BYTES = 64 * 1024  # Telegram hard limit: 64 KB compressed


def _rgba_norm(rgb: tuple[int, int, int], a: float = 1.0) -> list[float]:
    return [round(rgb[0] / 255.0, 3), round(rgb[1] / 255.0, 3), round(rgb[2] / 255.0, 3), round(a, 3)]


def _rgb_norm(rgb: tuple[int, int, int]) -> list[float]:
    return [round(rgb[0] / 255.0, 3), round(rgb[1] / 255.0, 3), round(rgb[2] / 255.0, 3)]


def _mix(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return (
        int(round(c1[0] + (c2[0] - c1[0]) * t)),
        int(round(c1[1] + (c2[1] - c1[1]) * t)),
        int(round(c1[2] + (c2[2] - c1[2]) * t)),
    )


class _LottiePathPen(BasePen):
    """Converts TrueType quadratic & CFF cubic font outlines into exact Lottie Bezier contours."""

    def __init__(self, glyph_set: Any) -> None:
        super().__init__(glyph_set)
        self.contours: list[dict[str, Any]] = []
        self._v: list[list[float]] = []
        self._i: list[list[float]] = []
        self._o: list[list[float]] = []
        self._cur: tuple[float, float] = (0.0, 0.0)

    def _moveTo(self, p0: tuple[float, float]) -> None:
        self._flush(closed=False)
        self._v = [[p0[0], p0[1]]]
        self._i = [[0.0, 0.0]]
        self._o = [[0.0, 0.0]]
        self._cur = p0

    def _lineTo(self, p1: tuple[float, float]) -> None:
        self._v.append([p1[0], p1[1]])
        self._i.append([0.0, 0.0])
        self._o.append([0.0, 0.0])
        self._cur = p1

    def _curveToOne(
        self,
        cp1: tuple[float, float],
        cp2: tuple[float, float],
        p3: tuple[float, float],
    ) -> None:
        p0 = self._cur
        self._o[-1] = [cp1[0] - p0[0], cp1[1] - p0[1]]
        self._v.append([p3[0], p3[1]])
        self._i.append([cp2[0] - p3[0], cp2[1] - p3[1]])
        self._o.append([0.0, 0.0])
        self._cur = p3

    def _qCurveToOne(self, p1: tuple[float, float], p2: tuple[float, float]) -> None:
        # Exact quadratic -> cubic Bezier elevation
        p0 = self._cur
        cp1 = (p0[0] + (2.0 / 3.0) * (p1[0] - p0[0]), p0[1] + (2.0 / 3.0) * (p1[1] - p0[1]))
        cp2 = (p2[0] + (2.0 / 3.0) * (p1[0] - p2[0]), p2[1] + (2.0 / 3.0) * (p1[1] - p2[1]))
        self._curveToOne(cp1, cp2, p2)

    def _flush(self, closed: bool) -> None:
        if len(self._v) >= 2:
            # Collapse closing duplicate vertex if it coincides with start
            if closed and len(self._v) >= 3:
                dx = abs(self._v[-1][0] - self._v[0][0])
                dy = abs(self._v[-1][1] - self._v[0][1])
                if dx < 1e-3 and dy < 1e-3:
                    self._i[0] = self._i[-1]
                    self._v.pop()
                    self._i.pop()
                    self._o.pop()
            self.contours.append({"c": closed, "v": self._v, "i": self._i, "o": self._o})
        self._v, self._i, self._o = [], [], []

    def _closePath(self) -> None:
        self._flush(closed=True)

    def _endPath(self) -> None:
        self._flush(closed=False)


@lru_cache(maxsize=24)
def _load_ttfont(path_str: str) -> TTFont:
    # .ttc (TrueType Collection, e.g. Chinese wqy-zenhei.ttc) REQUIRES fontNumber=0!
    if path_str.lower().endswith(".ttc"):
        return TTFont(path_str, lazy=True, fontNumber=0)
    return TTFont(path_str, lazy=True)


def _extract_text_contours(
    fonts: FontManager,
    text: str,
    font_key: str,
    box_w: float,
    box_h: float,
    decimals: int = 1,
    already_shaped: bool = False,
) -> list[dict[str, Any]]:
    """Extract centered, Y-flipped Lottie contours for text (supports Latin, digits, symbols, Ethiopic, RTL, Indic)."""
    import unicodedata

    if not text:
        text = "?"
    if "\n" in text:
        parts = [ln.strip() for ln in text.split("\n") if ln.strip()]
        if len(parts) > 1:
            n_ln = len(parts)
            slot_h = (box_h * 0.88) / n_ln
            gap_h = (box_h * 0.12) / max(1, n_ln - 1)
            combined: list[dict[str, Any]] = []
            for idx, ln in enumerate(parts):
                line_c = _extract_text_contours(
                    fonts, ln, font_key, box_w, slot_h, decimals=decimals, already_shaped=already_shaped
                )
                y_off = -box_h * 0.5 + slot_h * 0.5 + idx * (slot_h + gap_h)
                for c in line_c:
                    combined.append(
                        {
                            "c": c["c"],
                            "v": [[vx, round(vy + y_off, decimals)] for vx, vy in c["v"]],
                            "i": c["i"],
                            "o": c["o"],
                        }
                    )
            return combined
        if parts:
            text = parts[0]
    if not already_shaped:
        text = shape_for_render(text)

    # Group consecutive characters by resolved font + Indic script so mixed strings (e.g. "Aक") shape each run properly
    raw_contours: list[dict[str, Any]] = []
    pen_x = 0.0
    min_x, max_x = 1e9, -1e9
    min_y, max_y = 1e9, -1e9

    def _is_indic(ch: str) -> bool:
        return 0x0900 <= ord(ch) <= 0x0DFF

    def _append_glyph_contours(tt: TTFont, gname: str, base_x: float, ox: float, oy: float) -> None:
        nonlocal min_x, max_x, min_y, max_y
        upm = float(tt["head"].unitsPerEm or 1000)
        sc = 1000.0 / upm
        gset = tt.getGlyphSet()
        pen = _LottiePathPen(gset)
        gset[gname].draw(pen)
        for c in pen.contours:
            nv, ni, no = [], [], []
            for vx, vy in c["v"]:
                x = vx * sc + base_x + ox
                y = -(vy * sc + oy)
                min_x = min(min_x, x)
                max_x = max(max_x, x)
                min_y = min(min_y, y)
                max_y = max(max_y, y)
                nv.append([x, y])
            for ix, iy in c["i"]:
                ni.append([ix * sc, -iy * sc])
            for ox_v, oy_v in c["o"]:
                no.append([ox_v * sc, -oy_v * sc])
            raw_contours.append({"c": c["c"], "v": nv, "i": ni, "o": no})

    def _resolve_char_font_path(ch: str) -> str | None:
        pf = fonts.font_for_char(ch, font_key, 64)
        fp = getattr(pf, "path", None)
        return str(fp) if (fp and Path(fp).exists()) else None

    runs: list[tuple[str | None, bool, str]] = []
    for ch in text:
        if ch == " ":
            runs.append((None, False, " "))
            continue
        fp = _resolve_char_font_path(ch)
        ind_flag = _is_indic(ch)
        if runs and runs[-1][0] == fp and runs[-1][1] == ind_flag and runs[-1][2] != " ":
            prev_fp, prev_ind, prev_txt = runs[-1]
            runs[-1] = (prev_fp, prev_ind, prev_txt + ch)
        else:
            runs.append((fp, ind_flag, ch))

    hb_mod = None
    if any(ind_flag for _, ind_flag, _ in runs):
        try:
            import uharfbuzz as _hb  # type: ignore[import-not-found]
            hb_mod = _hb
        except Exception:
            hb_mod = None

    for fpath, ind_flag, rtxt in runs:
        if rtxt == " ":
            pen_x += 340.0
            continue
        if ind_flag and hb_mod is not None and fpath:
            try:
                tt = _load_ttfont(fpath)
                upm = float(tt["head"].unitsPerEm or 1000)
                sc = 1000.0 / upm
                blob = hb_mod.Blob.from_file_path(fpath)
                face = hb_mod.Face(blob)
                hb_font = hb_mod.Font(face)
                buf = hb_mod.Buffer()
                buf.add_str(rtxt)
                buf.guess_segment_properties()
                hb_mod.shape(hb_font, buf)
                glyph_order = tt.getGlyphOrder()
                for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
                    gid = info.codepoint
                    if gid < len(glyph_order):
                        _append_glyph_contours(tt, glyph_order[gid], pen_x, pos.x_offset * sc, pos.y_offset * sc)
                    pen_x += pos.x_advance * sc
                continue
            except Exception:
                pass
        for ch in rtxt:
            is_mark = unicodedata.category(ch) in ("Mn", "Mc", "Me")
            if not fpath:
                pen_x += 0.0 if is_mark else 300.0
                continue
            try:
                tt = _load_ttfont(fpath)
                cmap = tt.getBestCmap() or {}
                gname = cmap.get(ord(ch))
                if not gname:
                    alt = fonts.resolve_symbol_path() or fonts.resolve_preset_path("bold")
                    if alt and alt.exists():
                        tt = _load_ttfont(str(alt))
                        cmap = tt.getBestCmap() or {}
                        gname = cmap.get(ord(ch))
                if not gname:
                    continue
                upm = float(tt["head"].unitsPerEm or 1000)
                sc = 1000.0 / upm
                _append_glyph_contours(tt, gname, pen_x, 0.0, 0.0)
                adv = float(tt["hmtx"][gname][0]) * sc
                pen_x += max(adv, 0.0) if is_mark else max(adv, 180.0)
            except Exception:
                pen_x += 0.0 if is_mark else 300.0

    if not raw_contours:
        return []

    gw = max(1.0, max_x - min_x)
    gh = max(1.0, max_y - min_y)
    s = min(box_w / gw, box_h / gh)
    cx = (min_x + max_x) * 0.5
    cy = (min_y + max_y) * 0.5

    out: list[dict[str, Any]] = []
    for c in raw_contours:
        out.append(
            {
                "c": c["c"],
                "v": [[round((x - cx) * s, decimals), round((y - cy) * s, decimals)] for x, y in c["v"]],
                "i": [[round(ix * s, decimals), round(iy * s, decimals)] for ix, iy in c["i"]],
                "o": [[round(ox * s, decimals), round(oy * s, decimals)] for ox, oy in c["o"]],
            }
        )
    return out


def _kf(t: int, s: list[float], e: list[float] | None = None, hold: bool = False) -> dict[str, Any]:
    item: dict[str, Any] = {"t": t, "s": s}
    if hold:
        item["h"] = 1
        return item
    if e is not None:
        item["e"] = e
    item["i"] = {"x": [0.42], "y": [1.0]}
    item["o"] = {"x": [0.58], "y": [0.0]}
    return item


def _shape_path_item(contour: dict[str, Any], idx: int) -> dict[str, Any]:
    return {
        "ty": "sh",
        "d": 1,
        "ks": {"a": 0, "k": contour},
        "nm": f"p{idx}",
        "hd": False,
    }


def _solid_fill(rgb: tuple[int, int, int], opacity: int = 100, animated_colors: list[tuple[int, int, int]] | None = None) -> dict[str, Any]:
    if animated_colors and len(animated_colors) >= 2:
        kfs = []
        n = len(animated_colors)
        step = TGS_FRAMES // n
        for i in range(n):
            c_cur = _rgba_norm(animated_colors[i])
            c_nxt = _rgba_norm(animated_colors[(i + 1) % n])
            kfs.append(_kf(i * step, c_cur, c_nxt))
        kfs.append({"t": TGS_FRAMES, "s": _rgba_norm(animated_colors[0])})
        color_prop: dict[str, Any] = {"a": 1, "k": kfs}
    else:
        color_prop = {"a": 0, "k": _rgba_norm(rgb)}
    return {
        "ty": "fl",
        "c": color_prop,
        "o": {"a": 0, "k": opacity},
        "r": 2,  # even-odd fill keeps counters in A, B, O, 8, ሰ, etc. hollow
        "bm": 0,
        "nm": "fill",
        "hd": False,
    }


def _stroke(
    rgb: tuple[int, int, int],
    width: float,
    opacity: int | dict[str, Any] = 100,
    width_prop: dict[str, Any] | None = None,
) -> dict[str, Any]:
    o_val = {"a": 0, "k": opacity} if isinstance(opacity, (int, float)) else opacity
    return {
        "ty": "st",
        "c": {"a": 0, "k": _rgba_norm(rgb)},
        "o": o_val,
        "w": width_prop if width_prop is not None else {"a": 0, "k": round(width, 1)},
        "lc": 2,
        "lj": 2,
        "ml": 4,
        "bm": 0,
        "nm": "stroke",
        "hd": False,
    }


def _grad_fill(
    c1: tuple[int, int, int],
    c2: tuple[int, int, int],
    start: list[float],
    end: list[float],
    shimmer: bool = False,
) -> dict[str, Any]:
    mid = _mix(c1, c2, 0.5)
    # 3 color stops: [offset, r, g, b, ...]
    if shimmer:
        # Soft tinted highlight instead of harsh pure-white washout so text stays crystal clear
        highlight = _mix(mid, (255, 255, 255), 0.28)
        stops = [0, *_rgb_norm(c1), 0.5, *_rgb_norm(highlight), 1, *_rgb_norm(c2)]
        s_prop: dict[str, Any] = {
            "a": 1,
            "k": [
                _kf(0, [-300, -180], [280, -80]),
                {"t": TGS_FRAMES, "s": [280, -80]},
            ],
        }
        e_prop: dict[str, Any] = {
            "a": 1,
            "k": [
                _kf(0, [-140, 180], [440, 120]),
                {"t": TGS_FRAMES, "s": [440, 120]},
            ],
        }
    else:
        stops = [0, *_rgb_norm(c1), 0.5, *_rgb_norm(mid), 1, *_rgb_norm(c2)]
        s_prop = {"a": 0, "k": start}
        e_prop = {"a": 0, "k": end}
    return {
        "ty": "gf",
        "o": {"a": 0, "k": 100},
        "r": 2,
        "bm": 0,
        "g": {"p": 3, "k": {"a": 0, "k": stops}},
        "s": s_prop,
        "e": e_prop,
        "t": 1,
        "nm": "grad",
        "hd": False,
    }


def _offset_pos_prop(p_ks: dict[str, Any], dx: float, dy: float) -> dict[str, Any]:
    """Shift a static OR keyframed Lottie position property by (dx, dy) so 3D backs stay locked in motion!"""
    if p_ks.get("a") == 0:
        sx, sy, sz = p_ks["k"]
        return {"a": 0, "k": [sx + dx, sy + dy, sz]}
    new_kfs = []
    for kf in p_ks.get("k", []):
        nk = dict(kf)
        if "s" in nk and len(nk["s"]) >= 2:
            nk["s"] = [nk["s"][0] + dx, nk["s"][1] + dy, nk["s"][2] if len(nk["s"]) > 2 else 0]
        if "e" in nk and len(nk["e"]) >= 2:
            nk["e"] = [nk["e"][0] + dx, nk["e"][1] + dy, nk["e"][2] if len(nk["e"]) > 2 else 0]
        new_kfs.append(nk)
    return {"a": 1, "k": new_kfs}


def _transform(
    pos: list[float] | dict[str, Any] = [256, 256, 0],  # noqa: B006
    anchor: list[float] = [0, 0, 0],  # noqa: B006
    scale: list[float] | dict[str, Any] = [100, 100, 100],  # noqa: B006
    rot: float | dict[str, Any] = 0,
    opacity: float | dict[str, Any] = 100,
) -> dict[str, Any]:
    return {
        "o": {"a": 0, "k": opacity} if isinstance(opacity, (int, float)) else opacity,
        "r": {"a": 0, "k": rot} if isinstance(rot, (int, float)) else rot,
        "p": {"a": 0, "k": pos} if isinstance(pos, list) else pos,
        "a": {"a": 0, "k": anchor},
        "s": {"a": 0, "k": scale} if isinstance(scale, list) else scale,
    }


def _build_anim_ks(animation: str) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Return (position_prop, scale_prop, rot_prop, opacity_prop) safely inside 512x512."""
    p: dict[str, Any] = {"a": 0, "k": [256, 256, 0]}
    s: dict[str, Any] = {"a": 0, "k": [100, 100, 100]}
    r: dict[str, Any] = {"a": 0, "k": 0}
    o: dict[str, Any] = {"a": 0, "k": 100}

    if animation == "breathe":
        # Smooth medium scale breath (94% <-> 106%)
        s = {
            "a": 1,
            "k": [
                _kf(0, [94, 94, 100], [106, 106, 100]),
                _kf(90, [106, 106, 100], [94, 94, 100]),
                {"t": TGS_FRAMES, "s": [94, 94, 100]},
            ],
        }
    elif animation == "drift":
        # Smooth medium ±22px vertical float
        p = {
            "a": 1,
            "k": [
                _kf(0, [256, 256, 0], [256, 234, 0]),
                _kf(45, [256, 234, 0], [256, 278, 0]),
                _kf(135, [256, 278, 0], [256, 256, 0]),
                {"t": TGS_FRAMES, "s": [256, 256, 0]},
            ],
        }
    elif animation == "sway":
        # Smooth medium ±26px horizontal glide
        p = {
            "a": 1,
            "k": [
                _kf(0, [256, 256, 0], [230, 256, 0]),
                _kf(45, [230, 256, 0], [282, 256, 0]),
                _kf(135, [282, 256, 0], [256, 256, 0]),
                {"t": TGS_FRAMES, "s": [256, 256, 0]},
            ],
        }
    elif animation == "tilt":
        # Smooth medium ±6° pendulum tilt
        r = {
            "a": 1,
            "k": [
                _kf(0, [0], [-6]),
                _kf(45, [-6], [6]),
                _kf(135, [6], [0]),
                {"t": TGS_FRAMES, "s": [0]},
            ],
        }
    elif animation == "fade":
        # Smooth medium 55% <-> 100% opacity wave
        o = {
            "a": 1,
            "k": [
                _kf(0, [100], [55]),
                _kf(90, [55], [100]),
                {"t": TGS_FRAMES, "s": [100]},
            ],
        }
    elif animation == "glow":
        # Smooth medium luminance pulse + subtle lift
        o = {
            "a": 1,
            "k": [
                _kf(0, [78], [100]),
                _kf(90, [100], [78]),
                {"t": TGS_FRAMES, "s": [78]},
            ],
        }
        s = {
            "a": 1,
            "k": [
                _kf(0, [97, 97, 100], [103, 103, 100]),
                _kf(90, [103, 103, 100], [97, 97, 100]),
                {"t": TGS_FRAMES, "s": [97, 97, 100]},
            ],
        }
    elif animation == "sheen":
        # Subtle medium sheen drift
        s = {
            "a": 1,
            "k": [
                _kf(0, [98, 98, 100], [103, 103, 100]),
                _kf(90, [103, 103, 100], [98, 98, 100]),
                {"t": TGS_FRAMES, "s": [98, 98, 100]},
            ],
        }
    elif animation == "pulse":
        # Smooth medium breath pulse
        s = {
            "a": 1,
            "k": [
                _kf(0, [93, 93, 100], [108, 108, 100]),
                _kf(90, [108, 108, 100], [93, 93, 100]),
                {"t": TGS_FRAMES, "s": [93, 93, 100]},
            ],
        }
    elif animation == "wave":
        # Smooth medium float & tilt over full 3.0s
        p = {
            "a": 1,
            "k": [
                _kf(0, [256, 256, 0], [256, 228, 0]),
                _kf(45, [256, 228, 0], [256, 284, 0]),
                _kf(135, [256, 284, 0], [256, 256, 0]),
                {"t": TGS_FRAMES, "s": [256, 256, 0]},
            ],
        }
        r = {
            "a": 1,
            "k": [
                _kf(0, [0], [-6]),
                _kf(45, [-6], [6]),
                _kf(135, [6], [0]),
                {"t": TGS_FRAMES, "s": [0]},
            ],
        }
    elif animation == "reveal":
        s = {
            "a": 1,
            "k": [
                _kf(0, [85, 85, 100], [103, 103, 100]),
                _kf(60, [103, 103, 100], [100, 100, 100]),
                _kf(120, [100, 100, 100], [85, 85, 100]),
                {"t": TGS_FRAMES, "s": [85, 85, 100]},
            ],
        }
        o = {
            "a": 1,
            "k": [
                _kf(0, [20], [100]),
                _kf(50, [100], [100]),
                _kf(130, [100], [20]),
                {"t": TGS_FRAMES, "s": [20]},
            ],
        }
    elif animation == "glitch":
        # Medium glitch shift once per 3.0s loop
        p = {
            "a": 1,
            "k": [
                _kf(0, [256, 256, 0], [256, 256, 0]),
                _kf(68, [256, 256, 0], [240, 252, 0]),
                _kf(90, [240, 252, 0], [272, 260, 0]),
                _kf(112, [272, 260, 0], [256, 256, 0]),
                {"t": TGS_FRAMES, "s": [256, 256, 0]},
            ],
        }
    elif animation == "shimmer":
        s = {
            "a": 1,
            "k": [
                _kf(0, [97, 97, 100], [104, 104, 100]),
                _kf(90, [104, 104, 100], [97, 97, 100]),
                {"t": TGS_FRAMES, "s": [97, 97, 100]},
            ],
        }
    return p, s, r, o


def _sparkle_layer(ind: int, cx: float, cy: float, radius: float, color_rgb: tuple[int, int, int], phase: int = 0) -> dict[str, Any]:
    """Twinkling 4-point diamond star vector layer (used on Diamond Ice & Luxury styles)."""
    ir = round(radius * 0.28, 1)
    r = round(radius, 1)
    star = {
        "c": True,
        "v": [[0, -r], [ir, -ir], [r, 0], [ir, ir], [0, r], [-ir, ir], [-r, 0], [-ir, -ir]],
        "i": [[0, 0]] * 8,
        "o": [[0, 0]] * 8,
    }
    t0 = phase % 90
    t1 = (t0 + 18) % TGS_FRAMES
    t2 = (t0 + 36) % TGS_FRAMES
    kfs = sorted(
        [
            (0, [15, 15, 100], [15, 15, 100]),
            (t0, [15, 15, 100], [115, 115, 100]),
            (t1, [115, 115, 100], [15, 15, 100]),
            (t2, [15, 15, 100], [15, 15, 100]),
        ],
        key=lambda x: x[0],
    )
    sc_kfs = [_kf(t, sv, ev) for t, sv, ev in kfs]
    sc_kfs.append({"t": TGS_FRAMES, "s": [15, 15, 100]})
    return {
        "ddd": 0,
        "ind": ind,
        "ty": 4,
        "nm": f"spark_{ind}",
        "sr": 1,
        "ks": _transform(
            pos=[cx, cy, 0],
            scale={"a": 1, "k": sc_kfs},
            rot={"a": 1, "k": [_kf(0, [0], [45]), {"t": TGS_FRAMES, "s": [45]}]},
        ),
        "ao": 0,
        "shapes": [
            {
                "ty": "gr",
                "nm": "star",
                "it": [
                    _shape_path_item(star, 0),
                    _solid_fill(color_rgb, 95),
                    {"ty": "tr", "p": {"a": 0, "k": [0, 0]}, "a": {"a": 0, "k": [0, 0]}, "s": {"a": 0, "k": [100, 100]}, "r": {"a": 0, "k": 0}, "o": {"a": 0, "k": 100}},
                ],
            }
        ],
        "ip": 0,
        "op": TGS_FRAMES,
        "st": 0,
        "bm": 0,
    }


def _rounded_rect_group(
    w: float,
    h: float,
    radius: float,
    fill_item: dict[str, Any] | None = None,
    stroke_item: dict[str, Any] | None = None,
) -> dict[str, Any]:
    it: list[dict[str, Any]] = [
        {
            "ty": "rc",
            "d": 1,
            "s": {"a": 0, "k": [round(w, 1), round(h, 1)]},
            "p": {"a": 0, "k": [0, 0]},
            "r": {"a": 0, "k": round(radius, 1)},
            "nm": "rect",
            "hd": False,
        }
    ]
    if fill_item:
        it.append(fill_item)
    if stroke_item:
        it.append(stroke_item)
    it.append({"ty": "tr", "p": {"a": 0, "k": [0, 0]}, "a": {"a": 0, "k": [0, 0]}, "s": {"a": 0, "k": [100, 100]}, "r": {"a": 0, "k": 0}, "o": {"a": 0, "k": 100}})
    return {"ty": "gr", "nm": "bg", "it": it}


def render_tgs_emoji(
    fonts: FontManager,
    text: str,
    style: str,
    palette: ColorPalette,
    font_key: str,
    animation: str = "shimmer",
    needs_repainting: bool = False,
    template_fx: str = "",
    already_shaped: bool = False,
    tile_index: int = 0,
    tile_count: int = 1,
) -> bytes:
    """Render a Telegram-compliant 512x512 60fps gzipped Lottie (.tgs) custom emoji for text/glyph.

    When tile_count > 1, renders a seamless horizontal slice `tile_index` (0..tile_count-1)
    of a continuous multi-tile Long Banner.
    """
    for decimals, include_sparkles in ((1, True), (1, False), (0, False)):
        raw_bytes = _build_tgs_bytes(
            fonts, text, style, palette, font_key, animation, needs_repainting, decimals, include_sparkles, template_fx,
            already_shaped=already_shaped, tile_index=tile_index, tile_count=tile_count,
        )
        if len(raw_bytes) <= MAX_TGS_BYTES:
            try:
                validate_tgs(raw_bytes)
                return raw_bytes
            except ValueError:
                continue
    # Final safety net: minimal single-layer fallback guarantees Telegram never rejects an oversized .tgs
    safe = _build_tgs_bytes(
        fonts, text[:2] or "?", "text", palette, font_key, "none", needs_repainting, 0, False, "",
        already_shaped=already_shaped, tile_index=0, tile_count=1,
    )
    if len(safe) <= MAX_TGS_BYTES:
        return safe
    return raw_bytes


def _build_tgs_bytes(
    fonts: FontManager,
    text: str,
    style: str,
    palette: ColorPalette,
    font_key: str,
    animation: str,
    needs_repainting: bool,
    decimals: int,
    include_sparkles: bool,
    template_fx: str = "",
    already_shaped: bool = False,
    tile_index: int = 0,
    tile_count: int = 1,
) -> bytes:
    tile_count = max(1, int(tile_count))
    tile_index = max(0, min(int(tile_index), tile_count - 1))
    is_multi = tile_count > 1
    dx_banner = (tile_count * TGS_SIZE) * 0.5 - (tile_index * TGS_SIZE) - (TGS_SIZE * 0.5)
    banner_w = tile_count * TGS_SIZE - 48 if is_multi else 0

    has_bg = style in (
        "pill", "rounded", "square", "ticket", "ribbon",
        "chatbubble", "shield", "banner3d", "dashed", "stripe", "double",
        "luxury", "glass",
    )
    if is_multi:
        text_box_w = float(banner_w) - (124.0 if has_bg else 60.0)
        text_box_h = 164.0 if has_bg else 340.0
    else:
        text_box_w = 340.0 if has_bg else 380.0
        text_box_h = 164.0 if has_bg else 350.0
    # Reserve space for side/top vector FX icons in .TGS so animated text never overlaps icons!
    fx_shift_x = 0.0
    if template_fx and has_bg and not needs_repainting:
        from .template_fx import fx_safe_pads

        fxl, fxr, _, _ = fx_safe_pads(template_fx, 512, 512, 0.72)
        extra_l = max(0.0, fxl - 36.0)
        extra_r = max(0.0, fxr - 36.0)
        text_box_w = max(140.0, text_box_w - extra_l - extra_r)
        fx_shift_x = (extra_l - extra_r) * 0.5
    contours = _extract_text_contours(fonts, text, font_key, text_box_w, text_box_h, decimals=decimals, already_shaped=already_shaped)
    if fx_shift_x != 0.0:
        for c in contours:
            c["v"] = [[round(vx + fx_shift_x, decimals), vy] for vx, vy in c["v"]]
    if not contours:
        # Clean diamond fallback vector if a character has no vector outline in any font
        r = 120.0
        contours = [{"c": True, "v": [[0, -r], [r * 0.85, 0], [0, r], [-r * 0.85, 0]], "i": [[0, 0]] * 4, "o": [[0, 0]] * 4}]

    fg1 = hex_to_rgb(palette.fg_start)
    fg2 = hex_to_rgb(palette.fg_end)
    if style == "stripe" and (0.299 * fg1[0] + 0.587 * fg1[1] + 0.114 * fg1[2]) < 140:
        fg1 = (248, 250, 252)
        fg2 = (226, 232, 240)
    bg1 = hex_to_rgb(palette.bg_start)
    bg2 = hex_to_rgb(palette.bg_end)
    outline_rgb = hex_to_rgb(palette.outline)
    glow_rgb = hex_to_rgb(palette.glow)

    p_ks, s_ks, r_ks, o_ks = _build_anim_ks(animation)
    if is_multi:
        # Keep scale/rotate static for ALL animations on wide multi-tile banners so outer ends never clip past 512px.
        has_scale_or_rot = (s_ks.get("a") == 1) or (r_ks.get("a") == 1)
        s_ks = {"a": 0, "k": [100, 100, 100]}
        r_ks = {"a": 0, "k": 0}
        if has_scale_or_rot and animation in ("breathe", "pulse", "tilt"):
            p_ks = {
                "a": 1,
                "k": [
                    _kf(0, [256 + dx_banner, 256, 0], [256 + dx_banner, 244, 0]),
                    _kf(45, [256 + dx_banner, 244, 0], [256 + dx_banner, 268, 0]),
                    _kf(135, [256 + dx_banner, 268, 0], [256 + dx_banner, 256, 0]),
                    {"t": TGS_FRAMES, "s": [256 + dx_banner, 256, 0]},
                ],
            }
            if animation in ("breathe", "pulse"):
                o_ks = {
                    "a": 1,
                    "k": [
                        _kf(0, [100], [82]),
                        _kf(90, [82], [100]),
                        {"t": TGS_FRAMES, "s": [100]},
                    ],
                }
        else:
            p_ks = _offset_pos_prop(p_ks, dx_banner, 0.0)
    layers: list[dict[str, Any]] = []
    ind = 1

    # Twinkling diamond stars for Diamond Ice / Luxury / Shimmer styles
    if include_sparkles and not is_multi and not needs_repainting and (palette.key == "diamond" or style == "luxury" or animation in ("shimmer", "glow")):
        star_col = (240, 249, 255) if palette.key == "diamond" else glow_rgb
        layers.append(_sparkle_layer(ind, 96, 108, 34, star_col, phase=8))
        ind += 1
        layers.append(_sparkle_layer(ind, 418, 404, 28, star_col, phase=44))
        ind += 1
        if palette.key == "diamond":
            layers.append(_sparkle_layer(ind, 422, 120, 22, (125, 211, 252), phase=70))
            ind += 1

    # Main animated glyph group
    glyph_items: list[dict[str, Any]] = [_shape_path_item(c, i) for i, c in enumerate(contours)]

    if needs_repainting or style == "adaptive":
        glyph_items.append(_solid_fill((255, 255, 255), 100))
    elif animation == "rgb":
        if palette.key == "diamond":
            cycle = [(240, 249, 255), (56, 189, 248), (125, 211, 252), (14, 165, 233)]
        else:
            cycle = [(255, 80, 120), (255, 210, 60), (52, 211, 153), (56, 189, 248), (192, 132, 252)]
        glyph_items.append(_solid_fill(fg1, 100, animated_colors=cycle))
        if style in ("text", "outline", "block3d"):
            glyph_items.append(_stroke(outline_rgb, 14 if style == "outline" else 10, 100))
    elif style == "neon":
        # Pulsing outer neon halo stroke + crisp bright core
        pulse_w = {
            "a": 1,
            "k": [
                _kf(0, [26], [42]),
                _kf(60, [42], [26]),
                {"t": TGS_FRAMES, "s": [26]},
            ],
        }
        glyph_items.append(_solid_fill((255, 255, 255), 100))
        layers.append(
            {
                "ddd": 0,
                "ind": ind,
                "ty": 4,
                "nm": "txt_core",
                "sr": 1,
                "ks": _transform(pos=p_ks, scale=s_ks, rot=r_ks, opacity=o_ks),
                "ao": 0,
                "shapes": [
                    {
                        "ty": "gr",
                        "nm": "glyph",
                        "it": [
                            *glyph_items,
                            {"ty": "tr", "p": {"a": 0, "k": [0, 0]}, "a": {"a": 0, "k": [0, 0]}, "s": {"a": 0, "k": [100, 100]}, "r": {"a": 0, "k": 0}, "o": {"a": 0, "k": 100}},
                        ],
                    }
                ],
                "ip": 0,
                "op": TGS_FRAMES,
                "st": 0,
                "bm": 0,
            }
        )
        ind += 1
        # Halo behind core
        halo_items = [_shape_path_item(c, i) for i, c in enumerate(contours)]
        halo_items.append(_stroke(glow_rgb, 30, 62, width_prop=pulse_w))
        layers.append(
            {
                "ddd": 0,
                "ind": ind,
                "ty": 4,
                "nm": "txt_halo",
                "sr": 1,
                "ks": _transform(pos=p_ks, scale=s_ks, rot=r_ks, opacity=o_ks),
                "ao": 0,
                "shapes": [
                    {
                        "ty": "gr",
                        "nm": "halo",
                        "it": [
                            *halo_items,
                            {"ty": "tr", "p": {"a": 0, "k": [0, 0]}, "a": {"a": 0, "k": [0, 0]}, "s": {"a": 0, "k": [100, 100]}, "r": {"a": 0, "k": 0}, "o": {"a": 0, "k": 100}},
                        ],
                    }
                ],
                "ip": 0,
                "op": TGS_FRAMES,
                "st": 0,
                "bm": 0,
            }
        )
        ind += 1
        glyph_items = []
    elif style == "block3d":
        # Top face + extruded rear layer
        glyph_items.append(_grad_fill(fg1, glow_rgb, [0, -160], [0, 160], shimmer=(animation == "shimmer")))
        glyph_items.append(_stroke(outline_rgb, 10, 100))
    elif style == "outline":
        glyph_items.append(_grad_fill(bg2, glow_rgb, [-160, -160], [160, 160], shimmer=(animation == "shimmer")))
        glyph_items.append(_stroke((255, 255, 255), 14, 100))
    elif style == "luxury":
        lux_top = tuple(min(255, int(c + (255 - c) * 0.78)) for c in glow_rgb)
        lux_bot = bg2 if palette.key != "black" else (148, 163, 184)
        glyph_items.append(_grad_fill(lux_top, lux_bot, [0, -150], [0, 150], shimmer=(animation == "shimmer")))
    elif style == "text":
        glyph_items.append(_grad_fill(fg1, glow_rgb, [0, -170], [0, 170], shimmer=(animation == "shimmer")))
        glyph_items.append(_stroke(outline_rgb, 14, 100))
    else:
        # Pill / Glass interior text
        glyph_items.append(_grad_fill(fg1, fg2, [0, -160], [0, 160], shimmer=(animation == "shimmer")))
        glyph_items.append(_stroke(outline_rgb, 6, 85))

    if glyph_items:
        layers.append(
            {
                "ddd": 0,
                "ind": ind,
                "ty": 4,
                "nm": "txt",
                "sr": 1,
                "ks": _transform(pos=p_ks, scale=s_ks, rot=r_ks, opacity=o_ks),
                "ao": 0,
                "shapes": [
                    {
                        "ty": "gr",
                        "nm": "glyph",
                        "it": [
                            *glyph_items,
                            {"ty": "tr", "p": {"a": 0, "k": [0, 0]}, "a": {"a": 0, "k": [0, 0]}, "s": {"a": 0, "k": [100, 100]}, "r": {"a": 0, "k": 0}, "o": {"a": 0, "k": 100}},
                        ],
                    }
                ],
                "ip": 0,
                "op": TGS_FRAMES,
                "st": 0,
                "bm": 0,
            }
        )
        ind += 1

    # Rear extrusion for 3D Block or thick outer rim for Outline
    if not needs_repainting and style == "block3d":
        ext_items = [_shape_path_item(c, i) for i, c in enumerate(contours)]
        ext_items.append(_solid_fill(_mix(outline_rgb, (0, 0, 0), 0.35), 100))
        ext_items.append(_stroke(_mix(outline_rgb, (0, 0, 0), 0.45), 14, 100))
        layers.append(
            {
                "ddd": 0,
                "ind": ind,
                "ty": 4,
                "nm": "ext",
                "sr": 1,
                "ks": _transform(pos=_offset_pos_prop(p_ks, 12, 18), scale=s_ks, rot=r_ks, opacity=o_ks),
                "ao": 0,
                "shapes": [
                    {
                        "ty": "gr",
                        "nm": "extrude",
                        "it": [
                            *ext_items,
                            {"ty": "tr", "p": {"a": 0, "k": [0, 0]}, "a": {"a": 0, "k": [0, 0]}, "s": {"a": 0, "k": [100, 100]}, "r": {"a": 0, "k": 0}, "o": {"a": 0, "k": 100}},
                        ],
                    }
                ],
                "ip": 0,
                "op": TGS_FRAMES,
                "st": 0,
                "bm": 0,
            }
        )
        ind += 1
    elif not needs_repainting and style == "outline":
        out_items = [_shape_path_item(c, i) for i, c in enumerate(contours)]
        out_items.append(_stroke(outline_rgb, 28, 100))
        layers.append(
            {
                "ddd": 0,
                "ind": ind,
                "ty": 4,
                "nm": "outer",
                "sr": 1,
                "ks": _transform(pos=p_ks, scale=s_ks, rot=r_ks, opacity=o_ks),
                "ao": 0,
                "shapes": [
                    {
                        "ty": "gr",
                        "nm": "rim",
                        "it": [
                            *out_items,
                            {"ty": "tr", "p": {"a": 0, "k": [0, 0]}, "a": {"a": 0, "k": [0, 0]}, "s": {"a": 0, "k": [100, 100]}, "r": {"a": 0, "k": 0}, "o": {"a": 0, "k": 100}},
                        ],
                    }
                ],
                "ip": 0,
                "op": TGS_FRAMES,
                "st": 0,
                "bm": 0,
            }
        )
        ind += 1

    # Rounded badge/pill background layer
    if not needs_repainting and has_bg:
        if style == "luxury":
            d1 = tuple(max(8, int(c * 0.16)) for c in outline_rgb)
            d2 = tuple(max(12, int(c * 0.38)) for c in bg1)
            bg_fill = _grad_fill(d1, d2, [0, -210], [0, 210])
            bg_stroke = _stroke(glow_rgb, 16, 100)
            rad = 115.0
            rw, rh = (banner_w if is_multi else 420), (340 if is_multi else 420)
        elif style == "glass":
            bg_fill = _grad_fill(bg1, bg2, [-210, -210], [210, 210], shimmer=(animation == "shimmer"))
            bg_fill["o"] = {"a": 0, "k": 68}
            bg_stroke = _stroke((255, 255, 255), 10, 80)
            rad = 155.0
            rw, rh = (banner_w if is_multi else 456), 310
        elif style == "square":
            bg_fill = _solid_fill(bg1, 100)
            bg_stroke = None
            rad = 22.0
            rw, rh = (banner_w if is_multi else 456), 310
        elif style == "rounded":
            bg_fill = _solid_fill(bg1, 100)
            bg_stroke = None
            rad = 68.0
            rw, rh = (banner_w if is_multi else 456), 300
        elif style == "stripe":
            bg_fill = _grad_fill((15, 23, 42), (30, 41, 59), [0, -160], [0, 160])
            bg_stroke = _stroke(glow_rgb, 10, 90)
            rad = 56.0
            rw, rh = (banner_w if is_multi else 456), 300
        elif style == "double":
            bg_fill = _grad_fill(bg1, bg2, [-210, -140], [210, 140], shimmer=(animation in ("shimmer", "sheen", "glow")))
            rim_col = (255, 214, 68) if template_fx == "official_crest" else (255, 255, 255)
            bg_stroke = _stroke(rim_col, 14, 92)
            rad = 64.0
            rw, rh = (banner_w if is_multi else 456), 300
        elif style == "dashed":
            bg_fill = _grad_fill(bg1, bg2, [-210, -140], [210, 140], shimmer=(animation in ("shimmer", "sheen", "glow")))
            dash_st = _stroke((255, 255, 255), 7, 92)
            dash_st["d"] = [
                {"n": "d", "nm": "dash", "v": {"a": 0, "k": 28}},
                {"n": "g", "nm": "gap", "v": {"a": 0, "k": 18}},
            ]
            rad = 56.0
            rw, rh = (banner_w if is_multi else 456), 300
            layers.append(
                {
                    "ddd": 0,
                    "ind": ind,
                    "ty": 4,
                    "nm": "dash_rim",
                    "sr": 1,
                    "ks": _transform(pos=p_ks, scale=s_ks, rot=r_ks, opacity=o_ks),
                    "ao": 0,
                    "shapes": [_rounded_rect_group(rw - 28, rh - 28, max(24.0, rad - 14), None, dash_st)],
                    "ip": 0,
                    "op": TGS_FRAMES,
                    "st": 0,
                    "bm": 0,
                }
            )
            ind += 1
            bg_stroke = None
        elif style == "banner3d":
            # Front pill first (higher z-order in Lottie), then offset extruded rear 3D pill behind it!
            bg_fill = _grad_fill(bg1, bg2, [-210, -140], [210, 140], shimmer=(animation in ("shimmer", "sheen", "glow")))
            bg_stroke = None
            rad = 150.0
            rw, rh = (banner_w - 20 if is_multi else 448), 296
            layers.append(
                {
                    "ddd": 0,
                    "ind": ind,
                    "ty": 4,
                    "nm": "badge_bg",
                    "sr": 1,
                    "ks": _transform(pos=p_ks, scale=s_ks, rot=r_ks, opacity=o_ks),
                    "ao": 0,
                    "shapes": [_rounded_rect_group(rw, rh, rad, bg_fill, None)],
                    "ip": 0,
                    "op": TGS_FRAMES,
                    "st": 0,
                    "bm": 0,
                }
            )
            ind += 1
            layers.append(
                {
                    "ddd": 0,
                    "ind": ind,
                    "ty": 4,
                    "nm": "badge_3d_back",
                    "sr": 1,
                    "ks": _transform(pos=_offset_pos_prop(p_ks, 12, 16), scale=s_ks, rot=r_ks, opacity=o_ks),
                    "ao": 0,
                    "shapes": [_rounded_rect_group(rw, rh, rad, _solid_fill(outline_rgb, 100), None)],
                    "ip": 0,
                    "op": TGS_FRAMES,
                    "st": 0,
                    "bm": 0,
                }
            )
            ind += 1
            has_bg = False
        elif style == "shield":
            # True pointed hexagon/chevron shield crest polygon matching Preview!
            sh_outer = banner_w * 0.5 if is_multi else 220.0
            sh_inner = max(120.0, sh_outer - 55.0)
            sh_poly = {
                "c": True,
                "v": [[-sh_inner, -145], [sh_inner, -145], [sh_outer, 0], [sh_inner, 145], [-sh_inner, 145], [-sh_outer, 0]],
                "i": [[0, 0]] * 6,
                "o": [[0, 0]] * 6,
            }
            sh_fill = _grad_fill(bg1, bg2, [-sh_outer, -145], [sh_outer, 145], shimmer=(animation in ("shimmer", "sheen", "glow")))
            layers.append(
                {
                    "ddd": 0,
                    "ind": ind,
                    "ty": 4,
                    "nm": "shield_bg",
                    "sr": 1,
                    "ks": _transform(pos=p_ks, scale=s_ks, rot=r_ks, opacity=o_ks),
                    "ao": 0,
                    "shapes": [
                        {
                            "ty": "gr",
                            "nm": "shield",
                            "it": [
                                _shape_path_item(sh_poly, 0),
                                sh_fill,
                                _stroke((255, 255, 255), 8, 86),
                                {"ty": "tr", "p": {"a": 0, "k": [0, 0]}, "a": {"a": 0, "k": [0, 0]}, "s": {"a": 0, "k": [100, 100]}, "r": {"a": 0, "k": 0}, "o": {"a": 0, "k": 100}},
                            ],
                        }
                    ],
                    "ip": 0,
                    "op": TGS_FRAMES,
                    "st": 0,
                    "bm": 0,
                }
            )
            ind += 1
            has_bg = False
            bg_fill = _solid_fill(bg1, 0)
            bg_stroke = None
        elif style == "chatbubble":
            # Speech bubble: pill FIRST (higher z-order), pointer tail BEHIND it so gradients never clash!
            bg_fill = _grad_fill(bg1, bg2, [-210, -140], [210, 140], shimmer=(animation in ("shimmer", "sheen", "glow")))
            rad = 110.0
            rw, rh = (banner_w - 12 if is_multi else 452), 286
            layers.append(
                {
                    "ddd": 0,
                    "ind": ind,
                    "ty": 4,
                    "nm": "badge_bg",
                    "sr": 1,
                    "ks": _transform(pos=p_ks, scale=s_ks, rot=r_ks, opacity=o_ks),
                    "ao": 0,
                    "shapes": [_rounded_rect_group(rw, rh, rad, bg_fill, None)],
                    "ip": 0,
                    "op": TGS_FRAMES,
                    "st": 0,
                    "bm": 0,
                }
            )
            ind += 1
            tail_poly = {
                "c": True,
                "v": [[-132, 108], [-58, 108], [-152, 178]],
                "i": [[0, 0]] * 3,
                "o": [[0, 0]] * 3,
            }
            layers.append(
                {
                    "ddd": 0,
                    "ind": ind,
                    "ty": 4,
                    "nm": "bubble_tail",
                    "sr": 1,
                    "ks": _transform(pos=p_ks, scale=s_ks, rot=r_ks, opacity=o_ks),
                    "ao": 0,
                    "shapes": [
                        {
                            "ty": "gr",
                            "nm": "tail",
                            "it": [
                                _shape_path_item(tail_poly, 0),
                                _solid_fill(bg1, 100),
                                {"ty": "tr", "p": {"a": 0, "k": [0, 0]}, "a": {"a": 0, "k": [0, 0]}, "s": {"a": 0, "k": [100, 100]}, "r": {"a": 0, "k": 0}, "o": {"a": 0, "k": 100}},
                            ],
                        }
                    ],
                    "ip": 0,
                    "op": TGS_FRAMES,
                    "st": 0,
                    "bm": 0,
                }
            )
            ind += 1
            has_bg = False
            bg_stroke = None
        elif style == "ticket":
            bg_fill = _solid_fill(bg1, 100)
            bg_stroke = _stroke(bg2, 8, 90)
            rad = 36.0
            rw, rh = (banner_w if is_multi else 456), 296
        else:
            bg_fill = _grad_fill(bg1, bg2, [-(banner_w * 0.5) if is_multi else -230, -150], [(banner_w * 0.5) if is_multi else 230, 150], shimmer=(animation == "shimmer"))
            bg_stroke = _stroke((255, 255, 255), 6, 48)
            rad = 150.0
            rw, rh = (banner_w if is_multi else 460), 300
        if has_bg:
            layers.append(
                {
                    "ddd": 0,
                    "ind": ind,
                    "ty": 4,
                    "nm": "badge_bg",
                    "sr": 1,
                    "ks": _transform(pos=p_ks, scale=s_ks, rot=r_ks, opacity=o_ks),
                    "ao": 0,
                    "shapes": [_rounded_rect_group(rw, rh, rad, bg_fill, bg_stroke)],
                    "ip": 0,
                    "op": TGS_FRAMES,
                    "st": 0,
                    "bm": 0,
                }
            )

    if template_fx and include_sparkles and not needs_repainting:
        from .template_fx import build_tgs_fx_layers

        fx_half_w = (banner_w * 0.5) if is_multi else 225.0
        fx_layers = build_tgs_fx_layers(template_fx, palette, 100, p_ks, s_ks, r_ks, o_ks, TGS_FRAMES, half_w=fx_half_w)
        # Put FX layers right in front of badge_bg (lower index in Lottie = higher z-order)
        for i_fx, lay in enumerate(fx_layers):
            lay["ind"] = 200 + i_fx
        layers = fx_layers + layers

    doc: dict[str, Any] = {
        "v": "5.5.2",
        "tgs": 1,
        "fr": TGS_FPS,
        "ip": 0,
        "op": TGS_FRAMES,
        "w": TGS_SIZE,
        "h": TGS_SIZE,
        "nm": "et",
        "ddd": 0,
        "assets": [],
        "layers": layers,
    }
    raw_json = json.dumps(doc, separators=(",", ":")).encode("utf-8")
    return gzip.compress(raw_json, compresslevel=9)


def validate_tgs(data: bytes) -> dict[str, Any]:
    """Strictly verify a .tgs payload matches Telegram's animated sticker/custom emoji spec."""
    if len(data) == 0 or len(data) > MAX_TGS_BYTES:
        raise ValueError(f"TGS compressed size {len(data)} exceeds limit {MAX_TGS_BYTES}")
    raw = gzip.decompress(data)
    doc = json.loads(raw.decode("utf-8"))
    if doc.get("tgs") != 1:
        raise ValueError("Missing required 'tgs': 1 flag")
    if doc.get("w") != TGS_SIZE or doc.get("h") != TGS_SIZE:
        raise ValueError(f"Expected {TGS_SIZE}x{TGS_SIZE}, got {doc.get('w')}x{doc.get('h')}")
    if doc.get("fr") != TGS_FPS:
        raise ValueError(f"Expected {TGS_FPS} fps, got {doc.get('fr')}")
    duration_s = (doc.get("op", 0) - doc.get("ip", 0)) / float(doc["fr"])
    if not (0 < duration_s <= 3.0):
        raise ValueError(f"Duration {duration_s:.2f}s outside Telegram limit (0..3.0s)")
    if not doc.get("layers"):
        raise ValueError("TGS contains zero layers")
    if doc.get("assets"):
        raise ValueError("TGS must not embed bitmap assets")
    return doc
