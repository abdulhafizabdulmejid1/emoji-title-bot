from __future__ import annotations

from urllib.parse import quote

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
                InlineKeyboardButton(text=tr(lang, "btn_import"), callback_data="nav:import"),
                InlineKeyboardButton(text=tr(lang, "btn_merge"), callback_data="nav:merge"),
            ],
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
        inline_keyboard=[[InlineKeyboardButton(text=tr(lang, "btn_cancel"), callback_data="nav:cancel")]]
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
    fmt_tag = {"tgs": "⚡ TGS", "video": "🎞 WEBM", "static": "🖼 PNG"}.get(opts.fmt, "⚡ TGS")
    case_tag = "AA" if opts.uppercase else ("aa" if opts.lowercase else "Ab")
    mode_icon = {"banner": "📐", "letters": "🔤", "badge": "1️⃣"}.get(opts.mode, "🔤")
    rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton(text=tr(lang, "btn_build"), callback_data="act:build")],
        [
            InlineKeyboardButton(text=tr(lang, "btn_style"), callback_data="pick:style"),
            InlineKeyboardButton(text=tr(lang, "btn_color"), callback_data="pick:color"),
            InlineKeyboardButton(text=tr(lang, "btn_font"), callback_data="pick:font"),
        ],
        [
            InlineKeyboardButton(text=f"{mode_icon} {tr(lang, 'btn_mode').split(' ', 1)[-1]}", callback_data="pick:mode"),
            InlineKeyboardButton(text=fmt_tag, callback_data="pick:fmt"),
        ],
    ]
    if opts.fmt in ("tgs", "video") and opts.style != "adaptive":
        rows[-1].append(InlineKeyboardButton(text=tr(lang, "btn_anim"), callback_data="pick:anim"))

    row_layout = [
        InlineKeyboardButton(text=f"↩️ {opts.lines}L", callback_data="tog:lines"),
        InlineKeyboardButton(text=case_tag, callback_data="tog:case"),
    ]
    if opts.mode == "banner" and opts.fmt != "tgs":
        tiles_lbl = "Auto" if opts.tiles == 0 else str(opts.tiles)
        row_layout.insert(0, InlineKeyboardButton(text=f"🔢 {tiles_lbl}", callback_data="pick:tiles"))
    elif opts.mode == "letters":
        row_layout.insert(0, InlineKeyboardButton(text="Unique" if opts.unique_letters else "All Chars", callback_data="tog:unique"))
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


def fmt_picker_kb(lang: str, current: str, video_available: bool = True) -> InlineKeyboardMarkup:
    webm_lbl = "🎞 Video WEBM (VP9 Alpha)" if video_available else "🎞 Video WEBM (PyAV N/A)"
    options = [
        ("tgs", "⚡ Animated TGS (60fps Vector)"),
        ("static", "🖼 Static PNG (100×100)"),
        ("video", webm_lbl),
    ]
    rows = [
        [InlineKeyboardButton(text=("✓ " if k == current else "") + lbl, callback_data=f"set:fmt:{k}")]
        for k, lbl in options
    ]
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="act:studio")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def style_picker_kb(lang: str, current: str) -> InlineKeyboardMarkup:
    items = list(STYLES.values())
    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(items), 2):
        rows.append(
            [
                InlineKeyboardButton(
                    text=("✓ " if st.key == current else "") + f"{st.emoji} {st.label_am if lang == 'am' else st.label_en}",
                    callback_data=f"set:style:{st.key}",
                )
                for st in items[i : i + 2]
            ]
        )
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="act:studio")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def color_picker_kb(lang: str, current: str) -> InlineKeyboardMarkup:
    items = list(PALETTES.values())
    rows: list[list[InlineKeyboardButton]] = []
    # Highlight Diamond Ice full-width on top!
    diamond = items[0]
    rows.append(
        [
            InlineKeyboardButton(
                text=("✓ " if diamond.key == current else "") + f"{diamond.emoji} {diamond.label_am if lang == 'am' else diamond.label_en} ★",
                callback_data=f"set:color:{diamond.key}",
            )
        ]
    )
    rest = items[1:]
    for i in range(0, len(rest), 2):
        rows.append(
            [
                InlineKeyboardButton(
                    text=("✓ " if p.key == current else "") + f"{p.emoji} {p.label_am if lang == 'am' else p.label_en}",
                    callback_data=f"set:color:{p.key}",
                )
                for p in rest[i : i + 2]
            ]
        )
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_custom_hex"), callback_data="ask:hex")])
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="act:studio")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def font_picker_kb(lang: str, current: str) -> InlineKeyboardMarkup:
    items = list(FONTS.values())
    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(items), 2):
        rows.append(
            [
                InlineKeyboardButton(
                    text=("✓ " if f.key == current else "") + f"{f.emoji} {f.label_am if lang == 'am' else f.label_en}",
                    callback_data=f"set:font:{f.key}",
                )
                for f in items[i : i + 2]
            ]
        )
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="act:studio")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def anim_picker_kb(lang: str, current: str) -> InlineKeyboardMarkup:
    items = list(ANIMATIONS.values())
    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(items), 2):
        rows.append(
            [
                InlineKeyboardButton(
                    text=("✓ " if a.key == current else "") + f"{a.emoji} {a.label_am if lang == 'am' else a.label_en}",
                    callback_data=f"set:anim:{a.key}",
                )
                for a in items[i : i + 2]
            ]
        )
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="act:studio")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def mode_picker_kb(lang: str, current: str) -> InlineKeyboardMarkup:
    options = [
        ("letters", f"🔤 {tr(lang, 'mode_letters')}"),
        ("banner", f"📐 {tr(lang, 'mode_banner')}"),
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
            [InlineKeyboardButton(text=("✓ " if current == n else "") + str(n), callback_data=f"set:tiles:{n}") for n in nums[i : i + 4]]
        )
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="act:studio")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def append_picker_kb(lang: str, packs: list[PackRecord], current_short: str) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton(text=("✓ " if not current_short else "") + tr(lang, "opt_new_pack"), callback_data="set:append:")]
    ]
    for p in packs[:12]:
        if p.emoji_count >= 200 or p.source == "imported":
            continue
        mark = "✓ " if p.short_name == current_short else ""
        rows.append(
            [InlineKeyboardButton(text=f"{mark}📦 {p.title[:26]} ({p.emoji_count}/200)", callback_data=f"set:append:{p.id}")]
        )
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="act:studio")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def pack_done_kb(lang: str, short_name: str, title: str = "", pack_id: int | None = None) -> InlineKeyboardMarkup:
    url = f"https://t.me/addemoji/{short_name}"
    share_url = f"https://t.me/share/url?url={quote(url, safe='')}&text={quote(f'💎 {title or short_name} Custom Emoji Pack', safe='')}"
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(text=tr(lang, "btn_add_emoji"), url=url),
            InlineKeyboardButton(text=tr(lang, "btn_share"), url=share_url),
        ],
    ]
    if pack_id is not None:
        rows.append(
            [
                InlineKeyboardButton(text=tr(lang, "btn_ids"), callback_data=f"pk:ids:{pack_id}"),
                InlineKeyboardButton(text=tr(lang, "btn_preview_ent"), callback_data=f"pk:ent:{pack_id}"),
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(text=tr(lang, "btn_new_one"), callback_data="nav:create"),
            InlineKeyboardButton(text=tr(lang, "btn_packs"), callback_data="nav:packs"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def packs_list_kb(lang: str, packs: list[PackRecord]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for p in packs[:15]:
        badge = {"imported": "📥", "merged": "🔀"}.get(p.source, "📦")
        rows.append(
            [
                InlineKeyboardButton(text=f"{badge} {p.title[:22]} ({p.emoji_count})", callback_data=f"pk:view:{p.id}"),
                InlineKeyboardButton(text="➕", url=f"https://t.me/addemoji/{p.short_name}"),
                InlineKeyboardButton(text="🗑", callback_data=f"pk:delask:{p.id}"),
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(text=tr(lang, "btn_import"), callback_data="nav:import"),
            InlineKeyboardButton(text=tr(lang, "btn_merge"), callback_data="nav:merge"),
        ]
    )
    rows.append(
        [
            InlineKeyboardButton(text=tr(lang, "btn_create"), callback_data="nav:create"),
            InlineKeyboardButton(text=tr(lang, "btn_menu"), callback_data="nav:menu"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def pack_detail_kb(lang: str, pack: PackRecord) -> InlineKeyboardMarkup:
    url = f"https://t.me/addemoji/{pack.short_name}"
    share_url = f"https://t.me/share/url?url={quote(url, safe='')}&text={quote(f'💎 {pack.title}', safe='')}"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=tr(lang, "btn_add_emoji"), url=url),
                InlineKeyboardButton(text=tr(lang, "btn_share"), url=share_url),
            ],
            [
                InlineKeyboardButton(text=tr(lang, "btn_ids"), callback_data=f"pk:ids:{pack.id}"),
                InlineKeyboardButton(text=tr(lang, "btn_preview_ent"), callback_data=f"pk:ent:{pack.id}"),
            ],
            [
                InlineKeyboardButton(text=tr(lang, "btn_delete_pack"), callback_data=f"pk:delask:{pack.id}"),
                InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="nav:packs"),
            ],
        ]
    )


def merge_picker_kb(lang: str, packs: list[PackRecord], selected_ids: set[int]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for p in packs[:15]:
        mark = "✅ " if p.id in selected_ids else "☐ "
        rows.append(
            [InlineKeyboardButton(text=f"{mark}{p.title[:26]} ({p.emoji_count})", callback_data=f"mg:tog:{p.id}")]
        )
    if len(selected_ids) >= 2:
        rows.append([InlineKeyboardButton(text=tr(lang, "btn_do_merge", n=len(selected_ids)), callback_data="mg:run")])
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_merge_links"), callback_data="mg:links")])
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_menu"), callback_data="nav:menu")])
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


def settings_kb(lang: str, default_fmt: str, default_style: str, default_color: str, default_font: str, default_anim: str) -> InlineKeyboardMarkup:
    st_lbl = STYLES.get(default_style, STYLES["pill"])
    f_lbl = FONTS.get(default_font, FONTS["impact"])
    a_lbl = ANIMATIONS.get(default_anim, ANIMATIONS["shimmer"])
    fmt_lbl = {"tgs": "⚡ TGS", "video": "🎞 WEBM", "static": "🖼 PNG"}.get(default_fmt, "⚡ TGS")
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=tr(lang, "btn_toggle_lang"), callback_data="cfg:lang")],
            [
                InlineKeyboardButton(text=fmt_lbl, callback_data="cfg:fmt"),
                InlineKeyboardButton(text=f"{st_lbl.emoji} {st_lbl.label_am if lang == 'am' else st_lbl.label_en}", callback_data="cfg:style"),
            ],
            [
                InlineKeyboardButton(text=palette_label(default_color, lang), callback_data="cfg:color"),
                InlineKeyboardButton(text=f"{f_lbl.emoji} {f_lbl.label_am if lang == 'am' else f_lbl.label_en}", callback_data="cfg:font"),
            ],
            [InlineKeyboardButton(text=f"{a_lbl.emoji} {a_lbl.label_am if lang == 'am' else a_lbl.label_en}", callback_data="cfg:anim")],
            [InlineKeyboardButton(text=tr(lang, "btn_menu"), callback_data="nav:menu")],
        ]
    )


def photo_grid_kb(lang: str) -> InlineKeyboardMarkup:
    grids = [(2, 1), (3, 1), (4, 1), (5, 1), (2, 2), (3, 2), (4, 2), (3, 3)]
    rows = [
        [InlineKeyboardButton(text=f"{c}×{r}", callback_data=f"img:{c}:{r}") for c, r in grids[i : i + 4]]
        for i in range(0, len(grids), 4)
    ]
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_cancel"), callback_data="nav:cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
