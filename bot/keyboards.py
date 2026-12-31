from __future__ import annotations

from urllib.parse import quote

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from .db import PackRecord
from .i18n import tr
from .presets import (
    ANIMATIONS,
    FONTS,
    PALETTES,
    STYLES,
    RenderOptions,
    font_keys_for_text,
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
    """Clean 5-row 👈 | value | 👉 stepper matching @EmojiTitleBot screen recording."""
    from .languages import EXTRA_STRINGS

    font = FONTS.get(opts.font, FONTS["bold"])
    color = PALETTES.get(opts.color, PALETTES["diamond"])
    style = STYLES.get(opts.style, STYLES["pill"])
    anim = ANIMATIONS.get(opts.animation, ANIMATIONS["none"])
    color_txt = (
        color.emoji
        if opts.color in PALETTES
        else (f"🎨 {opts.color[7:14]}" if opts.color.startswith("custom:") else "🎨")
    )
    if lang == "am":
        create_txt = "✅ ፓኩን ፍጠር"
        edit_txt = "✏️ ጽሁፍ ቀይር"
    elif lang in EXTRA_STRINGS and "btn_create_set" in EXTRA_STRINGS[lang]:
        create_txt = EXTRA_STRINGS[lang]["btn_create_set"]
        edit_txt = tr(lang, "btn_edit_text")
    else:
        create_txt = "✅ Create Pack"
        edit_txt = tr(lang, "btn_edit_text")
    mode_lbl = "አቀማመጥ" if lang == "am" else "Layout"
    lines_lbl = f"{opts.lines} {'መስመር' if lang == 'am' else ('Line' if opts.lines == 1 else 'Lines')}"
    title_lbl = tr(lang, "btn_pack_name")
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="👈", callback_data="step:font:prev"),
                InlineKeyboardButton(text=font.label_am if lang == "am" else font.label_en, callback_data="pick:font"),
                InlineKeyboardButton(text="👉", callback_data="step:font:next"),
            ],
            [
                InlineKeyboardButton(text="👈", callback_data="step:color:prev"),
                InlineKeyboardButton(text=color_txt, callback_data="pick:color"),
                InlineKeyboardButton(text="👉", callback_data="step:color:next"),
            ],
            [
                InlineKeyboardButton(text="👈", callback_data="step:style:prev"),
                InlineKeyboardButton(text=style.emoji, callback_data="pick:style"),
                InlineKeyboardButton(text="👉", callback_data="step:style:next"),
            ],
            [
                InlineKeyboardButton(text="👈", callback_data="step:anim:prev"),
                InlineKeyboardButton(text=anim.emoji, callback_data="pick:anim"),
                InlineKeyboardButton(text="👉", callback_data="step:anim:next"),
            ],
            [
                InlineKeyboardButton(text=f"📐 {mode_lbl}", callback_data="pick:mode"),
                InlineKeyboardButton(text=f"↩️ {lines_lbl}", callback_data="tog:lines"),
                InlineKeyboardButton(text=title_lbl, callback_data="ask:title"),
            ],
            [
                InlineKeyboardButton(text=edit_txt, callback_data="ask:text"),
                InlineKeyboardButton(text=create_txt, callback_data="act:build"),
            ],
            [
                *([InlineKeyboardButton(text=tr(lang, "btn_tiles"), callback_data="pick:tiles")] if opts.mode == "banner" else []),
                InlineKeyboardButton(text=tr(lang, "btn_append_pack"), callback_data="pick:append"),
                InlineKeyboardButton(
                    text={"tgs": "⚡ Moving", "video": "🎞 Video", "static": "🖼 Still"}.get(opts.fmt, "🎞 Type")
                    if lang != "am"
                    else {"tgs": "⚡ ተንቀሳቃሽ", "video": "🎞 ቪዲዮ", "static": "🖼 ምስል"}.get(opts.fmt, "🎞 አይነት"),
                    callback_data="pick:fmt",
                ),
            ],
            [
                InlineKeyboardButton(
                    text=("🔥 ቻናል ፓክ (7)" if lang == "am" else "🔥 Channel Pack (7)"),
                    callback_data="act:chpack",
                    style="success",
                ),
            ],
            [
                InlineKeyboardButton(text=("⭐ ዲዛይን አስቀምጥ" if lang == "am" else "⭐ Save Style"), callback_data="fav:save"),
                InlineKeyboardButton(text=("🔄 ዳግም አስጀምር" if lang == "am" else "🔄 Reset"), callback_data="fav:reset"),
            ],
        ]
    )


def fmt_picker_kb(lang: str, current: str, video_available: bool = True) -> InlineKeyboardMarkup:
    if lang == "am":
        options = [
            ("tgs", "⚡ ተንቀሳቃሽ"),
            ("static", "🖼 ቋሚ ምስል"),
        ]
        if video_available:
            options.append(("video", "🎞 ቪዲዮ"))
    else:
        options = [
            ("tgs", "⚡ Animated"),
            ("static", "🖼 Still Image"),
        ]
        if video_available:
            options.append(("video", "🎞 Video"))
    rows = [
        [InlineKeyboardButton(text=("✓ " if k == current else "") + lbl, callback_data=f"set:fmt:{k}")]
        for k, lbl in options
    ]
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="act:studio")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def style_picker_kb(lang: str, current: str, has_gold: bool = True) -> InlineKeyboardMarkup:
    from .templates import GOLD_STYLE_KEYS

    items = list(STYLES.values())
    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(items), 2):
        rows.append(
            [
                InlineKeyboardButton(
                    text=(
                        ("🔒 " if (st.key in GOLD_STYLE_KEYS and not has_gold) else ("✓ " if st.key == current else ""))
                        + f"{st.emoji} {st.label_am if lang == 'am' else st.label_en}"
                    ),
                    callback_data=f"set:style:{st.key}",
                )
                for st in items[i : i + 2]
            ]
        )
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="act:studio")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def color_picker_kb(lang: str, current: str, has_gold: bool = True) -> InlineKeyboardMarkup:
    from .templates import GOLD_COLOR_KEYS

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
                    text=(
                        ("🔒 " if (p.key in GOLD_COLOR_KEYS and not has_gold) else ("✓ " if p.key == current else ""))
                        + f"{p.emoji} {p.label_am if lang == 'am' else p.label_en}"
                    ),
                    callback_data=f"set:color:{p.key}",
                )
                for p in rest[i : i + 2]
            ]
        )
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_custom_hex"), callback_data="ask:hex")])
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="act:studio")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def font_picker_kb(lang: str, current: str, text: str = "") -> InlineKeyboardMarkup:
    keys = font_keys_for_text(text) if text else list(FONTS.keys())
    items = [FONTS[k] for k in keys if k in FONTS]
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
        if p.emoji_count >= 200 or p.source in ("imported", "sticker"):
            continue
        mark = "✓ " if p.short_name == current_short else ""
        rows.append(
            [InlineKeyboardButton(text=f"{mark}📦 {p.title[:26]} ({p.emoji_count}/200)", callback_data=f"set:append:{p.id}")]
        )
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="act:studio")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def pack_done_kb(
    lang: str,
    short_name: str,
    title: str = "",
    pack_id: int | None = None,
    bot_username: str = "",
) -> InlineKeyboardMarkup:
    url = f"https://t.me/addemoji/{short_name}"
    via = f" • made with @{bot_username}" if bot_username else ""
    share_url = f"https://t.me/share/url?url={quote(url, safe='')}&text={quote(f'💎 {title or short_name}{via}', safe='')}"
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(text=tr(lang, "btn_add_emoji"), url=url),
            InlineKeyboardButton(text=tr(lang, "btn_share"), url=share_url),
        ],
    ]
    if pack_id is not None:
        no_wm_lbl = "✨ ያለ ቦት ስም" if lang == "am" else "✨ No Watermark"
        rows.append(
            [
                InlineKeyboardButton(text=tr(lang, "btn_preview_ent"), callback_data=f"pk:ent:{pack_id}"),
                InlineKeyboardButton(text=no_wm_lbl, callback_data="nav:nowm"),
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
        badge = {"imported": "📥", "merged": "🔀", "sticker": "🏷"}.get(p.source, "📦")
        link_kind = "addstickers" if p.source == "sticker" else "addemoji"
        rows.append(
            [
                InlineKeyboardButton(text=f"{badge} {p.title[:22]} ({p.emoji_count})", callback_data=f"pk:view:{p.id}"),
                InlineKeyboardButton(text="➕", url=f"https://t.me/{link_kind}/{p.short_name}"),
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
    link_kind = "addstickers" if pack.source == "sticker" else "addemoji"
    url = f"https://t.me/{link_kind}/{pack.short_name}"
    share_url = f"https://t.me/share/url?url={quote(url, safe='')}&text={quote(f'💎 {pack.title}', safe='')}"
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(text=tr(lang, "btn_add_emoji"), url=url),
            InlineKeyboardButton(text=tr(lang, "btn_share"), url=share_url),
        ],
    ]
    ren_lbl = "✏️ ስም ቀይር" if lang == "am" else "✏️ Rename"
    if pack.source != "sticker":
        rows.append(
            [
                InlineKeyboardButton(text=tr(lang, "btn_preview_ent"), callback_data=f"pk:ent:{pack.id}"),
                InlineKeyboardButton(text=ren_lbl, callback_data=f"pk:ren:{pack.id}"),
            ]
        )
    else:
        rows.append([InlineKeyboardButton(text=ren_lbl, callback_data=f"pk:ren:{pack.id}")])
    rows.append(
        [
            InlineKeyboardButton(text=tr(lang, "btn_delete_pack"), callback_data=f"pk:delask:{pack.id}"),
            InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="nav:packs"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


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
    fmt_lbl = (
        {"tgs": "⚡ ተንቀሳቃሽ", "video": "🎞 ቪዲዮ", "static": "🖼 ምስል"}.get(default_fmt, "⚡ ተንቀሳቃሽ")
        if lang == "am"
        else {"tgs": "⚡ Animated", "video": "🎞 Video", "static": "🖼 Still"}.get(default_fmt, "⚡ Animated")
    )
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
    rows.append([InlineKeyboardButton(text="⬅️ Back to Studio" if lang == "en" else "⬅️ ወደ ስቱዲዮ", callback_data="ist:back")])
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_cancel"), callback_data="nav:cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def image_studio_kb(lang: str, opts) -> InlineKeyboardMarkup:
    from .image_studio import IMG_ANIMS, IMG_BORDERS, IMG_FILTERS, IMG_STYLES

    st_em, st_en, st_am = IMG_STYLES.get(opts.style, IMG_STYLES["diamond"])
    bd_em, bd_en, _ = IMG_BORDERS.get(opts.border, IMG_BORDERS["diamond"])
    fl_em, fl_en, fl_am = IMG_FILTERS.get(opts.flt, IMG_FILTERS["none"])
    an_em, an_en, an_am = IMG_ANIMS.get(opts.anim, IMG_ANIMS["shine"])

    bg_lbl = tr(lang, "ist_bg_on" if opts.bg_remove else "ist_bg_off")
    bg_icon = "✂️" if opts.bg_remove else "⬜"
    sh_lbl = tr(lang, "ist_shadow")
    sh_icon = "🌗" if opts.shadow else "⬜"
    cap_short = (opts.caption[:6] + "…") if len(opts.caption) > 6 else opts.caption
    cap_lbl = f"✍️ {cap_short}" if opts.caption else f"✍️ {tr(lang, 'ist_text')}"
    out_lbl = f"🏷 {tr(lang, 'ist_sticker')}" if opts.output == "sticker" else f"💎 {tr(lang, 'ist_emoji')}"
    build_lbl = tr(lang, "ist_build_sticker" if opts.output == "sticker" else "ist_build_emoji")
    em_lbl = f"{opts.emoji} {tr(lang, 'ist_icon')}"
    grid_lbl = f"🧩 {tr(lang, 'ist_grid')}"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="👈", callback_data="ist:style:prev"),
                InlineKeyboardButton(text=f"{st_em} {st_am if lang == 'am' else st_en}", callback_data="ist:style:next"),
                InlineKeyboardButton(text="👉", callback_data="ist:style:next"),
            ],
            [
                InlineKeyboardButton(text="👈", callback_data="ist:border:prev"),
                InlineKeyboardButton(text=f"{bd_em} {bd_en}", callback_data="ist:border:next"),
                InlineKeyboardButton(text="👉", callback_data="ist:border:next"),
            ],
            [
                InlineKeyboardButton(text="👈", callback_data="ist:flt:prev"),
                InlineKeyboardButton(text=f"{fl_em} {fl_am if lang == 'am' else fl_en}", callback_data="ist:flt:next"),
                InlineKeyboardButton(text="👉", callback_data="ist:flt:next"),
            ],
            [
                InlineKeyboardButton(text="👈", callback_data="ist:anim:prev"),
                InlineKeyboardButton(text=f"{an_em} {an_am if lang == 'am' else an_en}", callback_data="ist:anim:next"),
                InlineKeyboardButton(text="👉", callback_data="ist:anim:next"),
            ],
            [
                InlineKeyboardButton(text=f"{bg_icon} {bg_lbl}", callback_data="ist:bg:tog"),
                InlineKeyboardButton(text=f"{sh_icon} {sh_lbl}", callback_data="ist:sh:tog"),
                InlineKeyboardButton(text=cap_lbl, callback_data="ist:cap:ask"),
            ],
            [
                InlineKeyboardButton(text=em_lbl, callback_data="ist:em:pick"),
                InlineKeyboardButton(text=out_lbl, callback_data="ist:out:tog"),
                InlineKeyboardButton(text=grid_lbl, callback_data="ist:grid"),
            ],
            [
                InlineKeyboardButton(text=build_lbl, callback_data="ist:build"),
            ],
        ]
    )


def image_emoji_picker_kb(lang: str, current: str) -> InlineKeyboardMarkup:
    from .image_studio import EMOJI_CHOICES

    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(EMOJI_CHOICES), 5):
        rows.append(
            [
                InlineKeyboardButton(
                    text=("✓" if em == current else "") + em,
                    callback_data=f"ist:em:set:{em}",
                )
                for em in EMOJI_CHOICES[i : i + 5]
            ]
        )
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="ist:back")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def lang_picker_kb(current: str = "", detected: str = "") -> InlineKeyboardMarkup:
    """Show English and Arabic up front (no pre-selected checkmark); 14 more stay under More."""
    from .languages import PRIMARY_LANGS, lang_label

    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                text=lang_label(code),
                callback_data=f"lang:set:{code}",
            )
            for code in PRIMARY_LANGS
        ],
        [InlineKeyboardButton(text="🌍 More Languages…", callback_data="lang:more")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def templates_kb(
    lang: str,
    is_vip: bool = False,
    stars_price: int = 100,
    page: int = 0,
    show_premium: bool = False,
) -> InlineKeyboardMarkup:
    """Clean zero-jealousy /templates layout:

    - Default view (`show_premium=False`): shows ALL 24 Free pure-vector animated templates
      (12×2) with ZERO locked VIP buttons visible + active seasonal holiday templates + one
      full-width BLUE button (`style="primary"`) at the bottom hiding the VIP section.
    - Premium view (`show_premium=True`): shows ALL 6 luxury 100% text-free Nano Banana 3D
      VIP badges (3×2) + ALL 18 Exclusive VIP animated vector templates (9×2), locked 🔒 for
      non-VIP and GREEN 👑 for VIP!
    """
    from .templates import TEMPLATES, is_seasonal_unlocked
    from .vip_nano_badges import VIP_NANO_BADGES

    _ = page
    seasonal_active = [t for t in TEMPLATES if t.seasonal and is_seasonal_unlocked(t.seasonal)]
    free_tpls = [t for t in TEMPLATES if not t.seasonal and not t.vip_only]
    prem_tpls = [t for t in TEMPLATES if not t.seasonal and t.vip_only]

    rows: list[list[InlineKeyboardButton]] = []

    if not show_premium:
        # 1. Active seasonal holiday templates (only visible when holiday date is active)
        if seasonal_active:
            rows.append([InlineKeyboardButton(text=("🌙 ወቅታዊ" if lang == "am" else "🌙 Seasonal"), callback_data="noop")])
            for i in range(0, len(seasonal_active), 2):
                rows.append([
                    InlineKeyboardButton(text=f"{t.emoji} {t.label_for(lang)}", callback_data=f"tpl:{t.key}")
                    for t in seasonal_active[i : i + 2]
                ])

        # 2. ALL 24 Free pure-vector editable signature templates (12 rows × 2 cols)
        for i in range(0, len(free_tpls), 2):
            rows.append([
                InlineKeyboardButton(text=f"{t.emoji} {t.label_for(lang)}", callback_data=f"tpl:{t.key}")
                for t in free_tpls[i : i + 2]
            ])

        # 3. Full-width BLUE button hiding ALL VIP templates cleanly at the bottom
        prem_btn_txt = "👑 ፕሪሚየም ቴምፕሌቶች ▾" if lang == "am" else "👑 Premium Templates ▾"
        rows.append([InlineKeyboardButton(text=prem_btn_txt, callback_data="tplview:prem", style="primary")])
        return InlineKeyboardMarkup(inline_keyboard=rows)

    # ---- Premium expanded view (opened via the full-width BLUE button) ----
    rows.append([
        InlineKeyboardButton(
            text=("⬅️ ነፃ ቴምፕሌቶች" if lang == "am" else "⬅️ Free Templates"),
            callback_data="tplview:free",
            style="primary",
        )
    ])

    # 1. ALL 6 Luxury 3D VIP Blank Badges (Nano Banana — zero baked text, 100% editable!)
    rows.append([
        InlineKeyboardButton(
            text=("💎 ልዩ 3D VIP ባጆች 💎" if lang == "am" else "💎 Luxury 3D VIP Badges 💎"),
            callback_data="noop",
        )
    ])
    for i in range(0, len(VIP_NANO_BADGES), 2):
        row_nb: list[InlineKeyboardButton] = []
        for b in VIP_NANO_BADGES[i : i + 2]:
            name = b.label_am if lang == "am" else b.label_en
            if is_vip:
                row_nb.append(InlineKeyboardButton(text=f"{b.emoji} {name} 👑", callback_data=f"nb:pick:{b.key}", style="success"))
            else:
                row_nb.append(InlineKeyboardButton(text=f"🔒 {name}", callback_data=f"nb:pick:{b.key}"))
        rows.append(row_nb)

    # 2. ALL 18 Exclusive VIP Animated Vector Templates
    rows.append([
        InlineKeyboardButton(
            text=("✨ VIP አኒሜትድ ዲዛይኖች ✨" if lang == "am" else "✨ VIP Animated Designs ✨"),
            callback_data="noop",
        )
    ])
    for i in range(0, len(prem_tpls), 2):
        row_btns: list[InlineKeyboardButton] = []
        for t in prem_tpls[i : i + 2]:
            name = t.label_for(lang)
            if is_vip:
                row_btns.append(InlineKeyboardButton(text=f"{t.emoji} {name} 👑", callback_data=f"tpl:{t.key}", style="success"))
            else:
                row_btns.append(InlineKeyboardButton(text=f"🔒 {name}", callback_data=f"tpl:{t.key}"))
        rows.append(row_btns)

    rewards_lbl = "🎁 ሽልማቶች: 3 · 5 · 10" if lang == "am" else "🎁 Unlock: 3 · 5 · 10"
    rows.append([InlineKeyboardButton(text=rewards_lbl, callback_data="nav:invite", style="primary")])
    if not is_vip:
        rows.append([InlineKeyboardButton(text=f"⭐ PRO — {stars_price} Stars", callback_data="stars:buy", style="success")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def vip_nano_detail_kb(
    lang: str,
    key: str,
    custom: bool = False,
    draft: RenderOptions | None = None,
) -> InlineKeyboardMarkup:
    """Full customization panel for Nano Banana 3D VIP badges (Font, Color, Case, Tilt, Lines, Tiles, Studio, Reset)."""
    from .vip_nano_badges import NB_TEXT_COLORS

    _ = custom
    cur_font = draft.font if draft else "akira"
    cur_color = draft.color if draft else "gold"
    cur_tiles = draft.tiles if (draft and draft.tiles in (2, 3, 4)) else 3
    cur_lines = draft.lines if (draft and draft.lines in (1, 2)) else 1
    f_obj = FONTS.get(cur_font, FONTS["bold"])
    f_lbl = f_obj.label_am if lang == "am" else f_obj.label_en
    c_info = NB_TEXT_COLORS.get(cur_color, NB_TEXT_COLORS["gold"])
    c_lbl = f"{c_info[0]} {c_info[2] if lang == 'am' else c_info[1]}"

    if draft and draft.uppercase:
        case_lbl = "AA UPPER"
    elif draft and draft.lowercase:
        case_lbl = "aa lower"
    else:
        case_lbl = "Aa Normal"

    slant_val = draft.nb_slant if draft else ""
    if slant_val == "italic":
        slant_lbl = "𝐼 Italic"
    elif slant_val == "upright":
        slant_lbl = "I Upright"
    else:
        slant_lbl = "I Auto"

    lines_lbl = f"↩️ {cur_lines} {'መስመር' if lang == 'am' else ('Line' if cur_lines == 1 else 'Lines')}"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="👈", callback_data="nbstep:font:prev"),
                InlineKeyboardButton(text=f"🔤 {f_lbl}", callback_data="nbpick:font"),
                InlineKeyboardButton(text="👉", callback_data="nbstep:font:next"),
            ],
            [
                InlineKeyboardButton(text="👈", callback_data="nbstep:color:prev"),
                InlineKeyboardButton(text=c_lbl, callback_data="nbpick:color"),
                InlineKeyboardButton(text="👉", callback_data="nbstep:color:next"),
            ],
            [
                InlineKeyboardButton(text=case_lbl, callback_data="nbtog:case"),
                InlineKeyboardButton(text=slant_lbl, callback_data="nbtog:slant"),
                InlineKeyboardButton(text=lines_lbl, callback_data="nbtog:lines"),
            ],
            [
                InlineKeyboardButton(text=("✓ 2 Tiles" if cur_tiles == 2 else "2 Tiles"), callback_data="nbtiles:2"),
                InlineKeyboardButton(text=("✓ 3 Tiles" if cur_tiles == 3 else "3 Tiles"), callback_data="nbtiles:3"),
                InlineKeyboardButton(text=("✓ 4 Tiles" if cur_tiles == 4 else "4 Tiles"), callback_data="nbtiles:4"),
            ],
            [
                InlineKeyboardButton(
                    text=("✏️ ጽሁፍ ቀይር" if lang == "am" else "✏️ Edit Text"),
                    callback_data=f"nb:edit:{key}",
                ),
                InlineKeyboardButton(
                    text=("✅ ፓክ ፍጠር" if lang == "am" else "✅ Create Pack"),
                    callback_data="nbc:build",
                    style="success",
                ),
            ],
            [
                InlineKeyboardButton(
                    text=("⚡ አኒሜትድ ስቱዲዮ" if lang == "am" else "⚡ Animated Studio"),
                    callback_data=f"nb:studio:{key}",
                    style="primary",
                ),
                InlineKeyboardButton(
                    text=("🔄 ዳግም" if lang == "am" else "🔄 Reset"),
                    callback_data=f"nb:reset:{key}",
                ),
            ],
            [
                InlineKeyboardButton(
                    text=("⬅️ ፕሪሚየም" if lang == "am" else "⬅️ Premium"),
                    callback_data="tplview:prem",
                )
            ],
        ]
    )


def vip_nano_font_picker_kb(lang: str, key: str, current: str, text: str = "") -> InlineKeyboardMarkup:
    keys = font_keys_for_text(text) if text else list(FONTS.keys())
    items = [FONTS[k] for k in keys if k in FONTS]
    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(items), 2):
        rows.append(
            [
                InlineKeyboardButton(
                    text=("✓ " if f.key == current else "") + f"{f.emoji} {f.label_am if lang == 'am' else f.label_en}",
                    callback_data=f"nbset:font:{f.key}",
                )
                for f in items[i : i + 2]
            ]
        )
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data=f"nb:back:{key}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def vip_nano_color_picker_kb(lang: str, key: str, current: str) -> InlineKeyboardMarkup:
    from .vip_nano_badges import NB_TEXT_COLORS

    items = list(NB_TEXT_COLORS.items())
    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(items), 2):
        rows.append(
            [
                InlineKeyboardButton(
                    text=("✓ " if ck == current else "") + f"{em} {am if lang == 'am' else en}",
                    callback_data=f"nbset:color:{ck}",
                )
                for ck, (em, en, am, *_) in items[i : i + 2]
            ]
        )
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data=f"nb:back:{key}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def invite_kb(lang: str, invite_url: str, stars_price: int = 100) -> InlineKeyboardMarkup:
    share_txt = quote(
        "💎 Free unlimited Telegram Custom Emoji & Photo-to-Sticker Bot!"
        if lang != "am"
        else "💎 ጽሁፍን ወደ የሚንቀሳቀስ የቴሌግራም ኢሞጂና ፎቶን ወደ ስቲከር የሚቀይር ነፃ ቦት!",
        safe="",
    )
    share_url = f"https://t.me/share/url?url={quote(invite_url, safe='')}&text={share_txt}"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=tr(lang, "btn_share"), url=share_url)],
            [InlineKeyboardButton(text=f"⭐ Get PRO — {stars_price} Stars", callback_data="stars:buy", style="success")],
            [InlineKeyboardButton(text=tr(lang, "btn_templates"), callback_data="nav:templates")],
        ]
    )


def lang_more_kb(current: str = "") -> InlineKeyboardMarkup:
    """Expanded grid of 12 additional international languages."""
    from .languages import MORE_LANGS, lang_label

    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(MORE_LANGS), 2):
        rows.append(
            [
                InlineKeyboardButton(
                    text=("✓ " if code == current else "") + lang_label(code),
                    callback_data=f"lang:set:{code}",
                )
                for code in MORE_LANGS[i : i + 2]
            ]
        )
    rows.append([InlineKeyboardButton(text=tr(current or "en", "btn_back"), callback_data="lang:back")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


_MENU_BUTTON_KEYS: tuple[tuple[str, str], ...] = (
    ("create", "btn_create"),
    ("packs", "btn_packs"),
    ("import", "btn_import"),
    ("merge", "btn_merge"),
    ("templates", "btn_templates"),
    ("invite", "btn_invite"),
    ("support", "btn_support"),
    # Keep legacy labels matched gracefully if a client still has an older keyboard cached
    ("styles", "btn_styles"),
    ("settings", "btn_settings"),
    ("help", "btn_help"),
)


def reply_menu_kb(lang: str) -> ReplyKeyboardMarkup:
    """Collapsible bottom reply keyboard (shows Telegram's v hide button & :: toggle).

    Excludes Settings/Styles per user request, adds 1-Tap Templates & Invite VIP,
    and renders a full-width blue Support button on the last row.
    """
    placeholder = "ጽሁፍ ወይም ፎቶ ይላኩ…" if lang == "am" else "Send text or a photo…"
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=tr(lang, "btn_create")), KeyboardButton(text=tr(lang, "btn_packs"))],
            [KeyboardButton(text=tr(lang, "btn_import")), KeyboardButton(text=tr(lang, "btn_merge"))],
            [KeyboardButton(text=tr(lang, "btn_templates")), KeyboardButton(text=tr(lang, "btn_invite"))],
            [KeyboardButton(text=tr(lang, "btn_support"), style="primary")],
        ],
        resize_keyboard=True,
        is_persistent=False,
        input_field_placeholder=placeholder,
    )


def support_exit_kb(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=tr(lang, "btn_support_exit"), callback_data="sup:exit")]
        ]
    )


def match_reply_menu_action(text: str) -> str | None:
    """Match a tapped reply-keyboard button label in ANY supported language."""
    from .i18n import STRINGS
    from .languages import ALL_LANGS

    cleaned = (text or "").strip()
    if not cleaned:
        return None
    for action, key in _MENU_BUTTON_KEYS:
        for code in ALL_LANGS:
            if cleaned == tr(code, key).strip():
                return action
        if cleaned == STRINGS["en"].get(key, "").strip():
            return action
    return None
