from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from .db import PackRecord
from .i18n import tr
from .presets import (
    ANIMATIONS,
    FONTS,
    PALETTES,
    STYLES,
    RenderOptions,
    palette_label,
)


def main_menu_kb(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=tr(lang, "btn_create"), callback_data="nav:create")],
            [
                InlineKeyboardButton(text=tr(lang, "btn_packs"), callback_data="nav:packs"),
                InlineKeyboardButton(text=tr(lang, "btn_styles"), callback_data="nav:styles"),
            ],
            [
                InlineKeyboardButton(text=tr(lang, "btn_settings"), callback_data="nav:settings"),
                InlineKeyboardButton(text=tr(lang, "btn_help"), callback_data="nav:help"),
            ],
        ]
    )


def cancel_kb(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=tr(lang, "btn_cancel"), callback_data="nav:cancel")]
        ]
    )


def back_menu_kb(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=tr(lang, "btn_create"), callback_data="nav:create"),
                InlineKeyboardButton(text=tr(lang, "btn_menu"), callback_data="nav:menu"),
            ]
        ]
    )


def studio_kb(lang: str, opts: RenderOptions, video_available: bool = True) -> InlineKeyboardMarkup:
    is_anim = video_available and opts.fmt == "video" and opts.style != "adaptive"
    fmt_tag = "🎞 WebM" if is_anim else "🖼 PNG"
    rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton(text=tr(lang, "btn_build"), callback_data="act:build")],
        [
            InlineKeyboardButton(text=tr(lang, "btn_style"), callback_data="pick:style"),
            InlineKeyboardButton(text=tr(lang, "btn_color"), callback_data="pick:color"),
            InlineKeyboardButton(text=tr(lang, "btn_font"), callback_data="pick:font"),
        ],
        [
            InlineKeyboardButton(text=f"{ {'banner': '📐', 'letters': '🔤', 'badge': '1️⃣'}.get(opts.mode, '📐') } {tr(lang, 'btn_mode').split(' ', 1)[-1]}", callback_data="pick:mode"),
            InlineKeyboardButton(text=fmt_tag, callback_data="tog:fmt" if video_available else "act:lite_info"),
        ],
    ]
    if is_anim:
        rows[-1].append(InlineKeyboardButton(text=tr(lang, "btn_anim"), callback_data="pick:anim"))

    row_layout = [
        InlineKeyboardButton(text=f"↩️ {opts.lines}L", callback_data="tog:lines"),
        InlineKeyboardButton(text="AA" if opts.uppercase else "Aa", callback_data="tog:case"),
    ]
    if opts.mode == "banner":
        tiles_lbl = "Auto" if opts.tiles == 0 else str(opts.tiles)
        row_layout.insert(0, InlineKeyboardButton(text=f"🔢 {tiles_lbl}", callback_data="pick:tiles"))
    rows.append(row_layout)

    rows.append(
        [
            InlineKeyboardButton(text=tr(lang, "btn_pack_name"), callback_data="ask:title"),
            InlineKeyboardButton(text=tr(lang, "btn_append_pack"), callback_data="pick:append"),
        ]
    )
    rows.append(
        [
            InlineKeyboardButton(text=tr(lang, "btn_new_one"), callback_data="nav:create"),
            InlineKeyboardButton(text=tr(lang, "btn_menu"), callback_data="nav:menu"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def style_picker_kb(lang: str, current: str) -> InlineKeyboardMarkup:
    items = list(STYLES.values())
    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(items), 2):
        chunk = items[i : i + 2]
        rows.append(
            [
                InlineKeyboardButton(
                    text=("✓ " if st.key == current else "") + f"{st.emoji} {st.label_am if lang == 'am' else st.label_en}",
                    callback_data=f"set:style:{st.key}",
                )
                for st in chunk
            ]
        )
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="act:studio")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def color_picker_kb(lang: str, current: str) -> InlineKeyboardMarkup:
    items = list(PALETTES.values())
    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(items), 2):
        chunk = items[i : i + 2]
        rows.append(
            [
                InlineKeyboardButton(
                    text=("✓ " if p.key == current else "") + f"{p.emoji} {p.label_am if lang == 'am' else p.label_en}",
                    callback_data=f"set:color:{p.key}",
                )
                for p in chunk
            ]
        )
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_custom_hex"), callback_data="ask:hex")])
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="act:studio")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def font_picker_kb(lang: str, current: str) -> InlineKeyboardMarkup:
    items = list(FONTS.values())
    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(items), 2):
        chunk = items[i : i + 2]
        rows.append(
            [
                InlineKeyboardButton(
                    text=("✓ " if f.key == current else "") + f"{f.emoji} {f.label_am if lang == 'am' else f.label_en}",
                    callback_data=f"set:font:{f.key}",
                )
                for f in chunk
            ]
        )
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="act:studio")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def anim_picker_kb(lang: str, current: str) -> InlineKeyboardMarkup:
    items = list(ANIMATIONS.values())
    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(items), 2):
        chunk = items[i : i + 2]
        rows.append(
            [
                InlineKeyboardButton(
                    text=("✓ " if a.key == current else "") + f"{a.emoji} {a.label_am if lang == 'am' else a.label_en}",
                    callback_data=f"set:anim:{a.key}",
                )
                for a in chunk
            ]
        )
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="act:studio")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def mode_picker_kb(lang: str, current: str) -> InlineKeyboardMarkup:
    options = [
        ("banner", f"📐 {tr(lang, 'mode_banner')}"),
        ("letters", f"🔤 {tr(lang, 'mode_letters')}"),
        ("badge", f"1️⃣ {tr(lang, 'mode_badge')}"),
    ]
    rows = [
        [InlineKeyboardButton(text=("✓ " if k == current else "") + lbl, callback_data=f"set:mode:{k}")]
        for k, lbl in options
    ]
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="act:studio")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def tiles_picker_kb(lang: str, current: int, max_tiles: int = 12) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton(text=("✓ " if current == 0 else "") + tr(lang, "opt_auto"), callback_data="set:tiles:0")]
    ]
    nums = list(range(1, min(max_tiles, 12) + 1))
    for i in range(0, len(nums), 4):
        rows.append(
            [
                InlineKeyboardButton(
                    text=("✓ " if current == n else "") + str(n),
                    callback_data=f"set:tiles:{n}",
                )
                for n in nums[i : i + 4]
            ]
        )
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="act:studio")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def append_picker_kb(lang: str, packs: list[PackRecord], current_short: str) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                text=("✓ " if not current_short else "") + tr(lang, "opt_new_pack"),
                callback_data="set:append:",
            )
        ]
    ]
    for p in packs[:10]:
        if p.emoji_count >= 200:
            continue
        mark = "✓ " if p.short_name == current_short else ""
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{mark}📦 {p.title[:28]} ({p.emoji_count}/200)",
                    callback_data=f"set:append:{p.id}",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="act:studio")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def pack_done_kb(lang: str, short_name: str, pack_id: int | None = None) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=tr(lang, "btn_add_emoji"), url=f"https://t.me/addemoji/{short_name}")],
    ]
    action_row = [InlineKeyboardButton(text=tr(lang, "btn_new_one"), callback_data="nav:create")]
    if pack_id is not None:
        action_row.append(InlineKeyboardButton(text=tr(lang, "btn_packs"), callback_data="nav:packs"))
    rows.append(action_row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def packs_list_kb(lang: str, packs: list[PackRecord]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for p in packs[:12]:
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"📦 {p.title[:22]} ({p.emoji_count})",
                    url=f"https://t.me/addemoji/{p.short_name}",
                ),
                InlineKeyboardButton(
                    text="🗑",
                    callback_data=f"pk:delask:{p.id}",
                ),
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(text=tr(lang, "btn_create"), callback_data="nav:create"),
            InlineKeyboardButton(text=tr(lang, "btn_menu"), callback_data="nav:menu"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def confirm_delete_kb(lang: str, pack_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=tr(lang, "btn_yes_delete"), callback_data=f"pk:delok:{pack_id}"),
                InlineKeyboardButton(text=tr(lang, "btn_cancel"), callback_data="nav:packs"),
            ]
        ]
    )


def settings_kb(lang: str, default_fmt: str, default_style: str, default_color: str, default_font: str) -> InlineKeyboardMarkup:
    st_lbl = STYLES.get(default_style, STYLES["pill"])
    f_lbl = FONTS.get(default_font, FONTS["impact"])
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=tr(lang, "btn_toggle_lang"), callback_data="cfg:lang")],
            [
                InlineKeyboardButton(
                    text=f"🎞 {'Animated WebM' if default_fmt == 'video' else 'Static PNG'}",
                    callback_data="cfg:fmt",
                ),
                InlineKeyboardButton(
                    text=f"{st_lbl.emoji} {st_lbl.label_am if lang == 'am' else st_lbl.label_en}",
                    callback_data="cfg:style",
                ),
            ],
            [
                InlineKeyboardButton(
                    text=palette_label(default_color, lang),
                    callback_data="cfg:color",
                ),
                InlineKeyboardButton(
                    text=f"{f_lbl.emoji} {f_lbl.label_am if lang == 'am' else f_lbl.label_en}",
                    callback_data="cfg:font",
                ),
            ],
            [InlineKeyboardButton(text=tr(lang, "btn_menu"), callback_data="nav:menu")],
        ]
    )


def photo_grid_kb(lang: str) -> InlineKeyboardMarkup:
    grids = [(2, 1), (3, 1), (4, 1), (5, 1), (2, 2), (3, 2), (4, 2), (3, 3)]
    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(grids), 4):
        rows.append(
            [
                InlineKeyboardButton(text=f"{c}×{r}", callback_data=f"img:{c}:{r}")
                for c, r in grids[i : i + 4]
            ]
        )
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_cancel"), callback_data="nav:cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
