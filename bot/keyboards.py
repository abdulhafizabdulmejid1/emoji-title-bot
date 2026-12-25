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
    """Clean 5-row 👈 | value | 👉 stepper matching @EmojiTitleBot screen recording."""
    font = FONTS.get(opts.font, FONTS["bold"])
    color = PALETTES.get(opts.color, PALETTES["diamond"])
    style = STYLES.get(opts.style, STYLES["pill"])
    anim = ANIMATIONS.get(opts.animation, ANIMATIONS["none"])
    color_txt = color.emoji if opts.color in PALETTES else "🎨"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="👈", callback_data="step:font:prev"),
                InlineKeyboardButton(text=font.label_en, callback_data="pick:font"),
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
                InlineKeyboardButton(
                    text="✅ Create Sticker Set" if lang == "en" else "✅ ፓክ ፍጠር (Create Set)",
                    callback_data="act:build",
                )
            ],
        ]
    )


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


def icons_menu_kb(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="💰 JOIN BIRR Logo", callback_data="ic:show:joinbirr"),
                InlineKeyboardButton(text="✈️ Telegram (8)", callback_data="ic:show:telegram"),
            ],
            [
                InlineKeyboardButton(text="💚 Telebirr", callback_data="ic:show:telebirr"),
                InlineKeyboardButton(text="🏦 CBE", callback_data="ic:show:cbe"),
                InlineKeyboardButton(text="🦁 BOA", callback_data="ic:show:boa"),
            ],
            [
                InlineKeyboardButton(text="🏛 Dashen", callback_data="ic:show:dashen"),
                InlineKeyboardButton(text="🏦 Awash", callback_data="ic:show:awash"),
                InlineKeyboardButton(text="📱 M-Pesa", callback_data="ic:show:mpesa"),
            ],
            [
                InlineKeyboardButton(text="⚡ Chapa", callback_data="ic:show:chapa"),
                InlineKeyboardButton(text="📡 EthioTel", callback_data="ic:show:ethiotelecom"),
                InlineKeyboardButton(text="🪙 ETB Birr", callback_data="ic:show:birr"),
            ],
            [
                InlineKeyboardButton(text="🇪🇹 Ethiopia", callback_data="ic:show:ethiopia"),
                InlineKeyboardButton(text="▶️ YouTube", callback_data="ic:show:youtube"),
                InlineKeyboardButton(text="🎵 TikTok", callback_data="ic:show:tiktok"),
            ],
            [
                InlineKeyboardButton(text="📸 Instagram", callback_data="ic:show:instagram"),
                InlineKeyboardButton(text="💬 WhatsApp", callback_data="ic:show:whatsapp"),
                InlineKeyboardButton(text="💎 Diamond", callback_data="ic:show:diamond"),
            ],
            [
                InlineKeyboardButton(text="🏦 Coop", callback_data="ic:show:coop"),
                InlineKeyboardButton(text="🏦 Hibret", callback_data="ic:show:hibret"),
                InlineKeyboardButton(text="🏦 Zemen", callback_data="ic:show:zemen"),
            ],
            [
                InlineKeyboardButton(text="🐝 Nib", callback_data="ic:show:nib"),
                InlineKeyboardButton(text="☕ Bunna", callback_data="ic:show:bunna"),
                InlineKeyboardButton(text="🌊 Abay", callback_data="ic:show:abay"),
            ],
            [
                InlineKeyboardButton(text="🏦 Wegagen", callback_data="ic:show:wegagen"),
                InlineKeyboardButton(text="🌸 Enat", callback_data="ic:show:enat"),
                InlineKeyboardButton(text="💳 ArifPay", callback_data="ic:show:arifpay"),
            ],
        ]
    )


def icon_preview_kb(lang: str, icon_key: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💎 Create Custom Emoji Pack (100×100)", callback_data=f"ic:emoji:{icon_key}")],
            [InlineKeyboardButton(text="🏷 Create Sticker Pack (512×512)", callback_data=f"ic:sticker:{icon_key}")],
            [
                InlineKeyboardButton(text="🔤 Text Banner Instead", callback_data=f"ic:text:{icon_key}"),
                InlineKeyboardButton(text="🗂 All Icons", callback_data="ic:menu"),
            ],
        ]
    )
