from __future__ import annotations

import asyncio
import html
import io
import json
import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InlineQuery,
    InlineQueryResultArticle,
    InlineQueryResultsButton,
    InputMediaAnimation,
    InputMediaPhoto,
    InputTextMessageContent,
    Message,
)

from .config import Settings
from .db import Database
from .effects import (
    DICE_GAMES,
    EFFECT_CONFETTI,
    EFFECT_FIRE,
    EFFECT_HEART,
    EFFECT_OPTIONS,
    EFFECT_THUMBS_UP,
    send_with_effect,
)
from .i18n import tr
from .icon_library import ICON_PACKS, build_icon_pack_assets, find_icon_pack_key
from .keyboards import (
    anim_picker_kb,
    append_picker_kb,
    back_menu_kb,
    cancel_kb,
    color_picker_kb,
    confirm_delete_kb,
    dice_again_kb,
    dice_menu_kb,
    fmt_picker_kb,
    font_picker_kb,
    icon_preview_kb,
    icons_menu_kb,
    main_menu_kb,
    merge_picker_kb,
    mode_picker_kb,
    pack_detail_kb,
    pack_done_kb,
    packs_list_kb,
    photo_grid_kb,
    settings_kb,
    studio_kb,
    style_picker_kb,
    tiles_picker_kb,
)
from .presets import (
    ANIMATIONS,
    FONTS,
    PALETTES,
    STYLES,
    RenderOptions,
    palette_label,
    parse_custom_color,
)
from .renderer import EmojiRenderer, RenderResult
from .telegram_packs import (
    append_tiles_to_pack,
    build_custom_emoji_entities,
    build_pack_title,
    delete_telegram_pack,
    fetch_custom_emoji_pack,
    merge_emoji_packs,
    parse_multiple_pack_short_names,
    parse_pack_short_name,
    upload_new_emoji_pack,
)

logger = logging.getLogger(__name__)


def _progress_bar(done: int, total: int, width: int = 8) -> str:
    if total <= 0:
        return "░" * width
    filled = max(0, min(width, int(round((done / total) * width))))
    return "▓" * filled + "░" * (width - filled)


def _cycle_key(keys: list[str], current: str) -> str:
    if current not in keys:
        return keys[0]
    return keys[(keys.index(current) + 1) % len(keys)]


def _fmt_display(lang: str, fmt_key: str) -> str:
    return tr(lang, {"tgs": "fmt_tgs", "video": "fmt_video", "static": "fmt_static"}.get(fmt_key, "fmt_tgs"))


def _format_preview_caption(lang: str, opts: RenderOptions, tile_count: int) -> str:
    if lang == "am":
        return "ለጽሁፍዎ <b>ፎንት፣ ቀለም፣ ቅርጽ እና አኒሜሽን</b> ይምረጡ"
    return "Choose the <b>font, color, shape, and animation</b> for your text"


def _format_settings_text(lang: str, prefs) -> str:
    st = STYLES.get(prefs.default_style, STYLES["pill"])
    ft = FONTS.get(prefs.default_font, FONTS["impact"])
    an = ANIMATIONS.get(prefs.default_anim, ANIMATIONS["shimmer"])
    return tr(
        lang,
        "settings_text",
        lang_name=tr(lang, f"lang_name_{lang}"),
        fmt=_fmt_display(lang, prefs.default_fmt),
        style=f"{st.emoji} {st.label_am if lang == 'am' else st.label_en}",
        color=palette_label(prefs.default_color, lang),
        font=f"{ft.emoji} {ft.label_am if lang == 'am' else ft.label_en}",
        anim=f"{an.emoji} {an.label_am if lang == 'am' else an.label_en}",
    )


def _is_allowed(settings: Settings, user_id: int) -> bool:
    if not settings.allowed_user_ids:
        return True
    return user_id in settings.allowed_user_ids or user_id in settings.admin_ids


async def _safe_edit_text(message: Message, text: str, reply_markup=None) -> None:
    try:
        if message.text is not None:
            await message.edit_text(text, reply_markup=reply_markup, disable_web_page_preview=True)
        else:
            await message.edit_caption(caption=text, reply_markup=reply_markup)
    except TelegramBadRequest as exc:
        if "not modified" not in str(exc).lower():
            await message.answer(text, reply_markup=reply_markup, disable_web_page_preview=True)


async def _safe_edit_markup(message: Message, text: str, reply_markup=None) -> None:
    try:
        if message.text is not None:
            await message.edit_text(text, reply_markup=reply_markup, disable_web_page_preview=True)
        else:
            await message.edit_caption(caption=text, reply_markup=reply_markup)
    except TelegramBadRequest:
        pass


async def _send_or_update_preview(
    target_message: Message,
    renderer: EmojiRenderer,
    lang: str,
    opts: RenderOptions,
    edit_existing: bool = False,
) -> None:
    res: RenderResult = await asyncio.to_thread(renderer.render_preview, opts)
    caption = _format_preview_caption(lang, opts, res.tile_count)
    kb = studio_kb(lang, opts, renderer.video_available)
    filename = "preview.gif" if res.preview_is_gif else "preview.png"
    media_file = BufferedInputFile(res.preview_bytes, filename=filename)

    if edit_existing and (target_message.photo or target_message.animation or target_message.document):
        try:
            media = (
                InputMediaAnimation(media=media_file, caption=caption)
                if res.preview_is_gif
                else InputMediaPhoto(media=media_file, caption=caption)
            )
            await target_message.edit_media(media=media, reply_markup=kb)
            return
        except TelegramBadRequest as exc:
            logger.debug("edit_media fallback: %s", exc)
            try:
                await target_message.delete()
            except TelegramBadRequest:
                pass

    if res.preview_is_gif:
        await target_message.answer_animation(media_file, caption=caption, reply_markup=kb)
    else:
        await target_message.answer_photo(media_file, caption=caption, reply_markup=kb)


async def _run_import_pack(message: Message, bot: Bot, db: Database, uid: int, lang: str, raw_link: str) -> None:
    status_msg = await message.answer(tr(lang, "confirming"))
    try:
        fetched = await fetch_custom_emoji_pack(bot, raw_link)
        await db.record_pack(
            user_id=uid,
            short_name=fetched.short_name,
            title=fetched.title,
            sticker_format=fetched.sticker_format,
            emoji_count=len(fetched.items),
            source="imported",
            needs_repainting=fetched.needs_repainting,
            emoji_items=[it.to_dict() for it in fetched.items],
        )
        saved = await db.get_pack_by_short_name(uid, fetched.short_name)
        repaint_tag = "\n🎭 <code>needs_repainting=true</code>" if fetched.needs_repainting else ""
        try:
            await status_msg.delete()
        except TelegramBadRequest:
            pass
        await send_with_effect(
            message,
            tr(
                lang,
                "imported_ok",
                title=html.escape(fetched.title),
                count=len(fetched.items),
                fmt=fetched.sticker_format,
                repaint_tag=repaint_tag,
                link=f"https://t.me/addemoji/{fetched.short_name}",
            ),
            effect_id=EFFECT_FIRE,
            reply_markup=pack_done_kb(lang, fetched.short_name, fetched.title, saved.id if saved else None),
            disable_web_page_preview=True,
        )
    except Exception as exc:
        logger.warning("Import failed for %r: %s", raw_link, exc)
        await status_msg.edit_text(
            tr(lang, "error_generic", err=html.escape(str(exc)[:220])),
            reply_markup=back_menu_kb(lang),
        )


async def _run_merge_packs(
    message: Message,
    bot: Bot,
    db: Database,
    settings: Settings,
    bot_username: str,
    uid: int,
    lang: str,
    source_names: list[str],
    title: str = "",
) -> None:
    status_msg = await message.answer(tr(lang, "confirming"))
    try:
        async def on_prog(done: int, total: int, phase: str) -> None:
            key = "downloading" if phase == "downloading" else "uploading"
            try:
                await status_msg.edit_text(tr(lang, key, bar=_progress_bar(done, total), done=done, total=total))
            except TelegramBadRequest:
                pass

        async def on_flood(sec: int) -> None:
            try:
                await status_msg.edit_text(tr(lang, "flood_wait", sec=sec))
            except TelegramBadRequest:
                pass

        merge_title = build_pack_title(title or f"Merged {len(source_names)} Packs", settings.watermark_suffix)
        report = await merge_emoji_packs(
            bot=bot,
            user_id=uid,
            bot_username=bot_username,
            title=merge_title,
            source_short_names=source_names,
            dedupe=True,
            on_progress=on_prog,
            on_flood=on_flood,
        )
        await db.record_pack(
            user_id=uid,
            short_name=report.short_name,
            title=report.title,
            sticker_format=report.sticker_format,
            emoji_count=report.total_count,
            source="merged",
            needs_repainting=all(it.needs_repainting for it in report.new_items) if report.new_items else False,
            emoji_items=[it.to_dict() for it in report.new_items],
        )
        saved = await db.get_pack_by_short_name(uid, report.short_name)
        notes = ""
        if report.skipped_duplicates:
            notes += f"♻️ Duplicates skipped: <b>{report.skipped_duplicates}</b>\n"
        if report.truncated_over_200:
            notes += f"⚠️ Truncated over 200 cap: <b>{report.truncated_over_200}</b>\n"
        try:
            await status_msg.delete()
        except TelegramBadRequest:
            pass
        await send_with_effect(
            message,
            tr(
                lang,
                "merged_ok",
                title=html.escape(report.title),
                count=report.total_count,
                fmt=report.sticker_format,
                sources=", ".join(f"<code>{html.escape(s)}</code>" for s in report.source_packs),
                notes=notes,
                link=f"https://t.me/addemoji/{report.short_name}",
            ),
            effect_id=EFFECT_CONFETTI,
            reply_markup=pack_done_kb(lang, report.short_name, report.title, saved.id if saved else None),
            disable_web_page_preview=True,
        )
    except Exception as exc:
        logger.exception("Merge failed for user %d", uid)
        await status_msg.edit_text(
            tr(lang, "error_generic", err=html.escape(str(exc)[:220])),
            reply_markup=back_menu_kb(lang),
        )


def build_router(
    db: Database,
    renderer: EmojiRenderer,
    settings: Settings,
    bot_username: str,
) -> Router:
    router = Router(name="emoji_title_bot")

    async def guard_message(message: Message) -> bool:
        if not message.from_user:
            return False
        if not _is_allowed(settings, message.from_user.id):
            await message.answer(tr(settings.default_lang, "access_denied"))
            return False
        return True

    async def guard_callback(callback: CallbackQuery) -> bool:
        if not callback.from_user:
            return False
        if not _is_allowed(settings, callback.from_user.id):
            await callback.answer(tr(settings.default_lang, "access_denied"), show_alert=True)
            return False
        return True

    async def _get_merge_selection(uid: int) -> set[int]:
        pending = await db.get_pending_action(uid)
        if pending and pending.startswith("merge_sel:"):
            try:
                return set(int(x) for x in json.loads(pending.split(":", 1)[1]))
            except Exception:
                return set()
        return set()

    async def _set_merge_selection(uid: int, ids: set[int]) -> None:
        await db.set_pending_action(uid, f"merge_sel:{json.dumps(sorted(ids))}")

    @router.message(CommandStart())
    async def cmd_start(message: Message) -> None:
        if not await guard_message(message):
            return
        uid = message.from_user.id
        prefs = await db.ensure_user(uid)
        await db.set_pending_action(uid, None)
        start_parts = (message.text or "").split(maxsplit=1)
        payload = start_parts[1].strip().lower() if len(start_parts) > 1 else ""
        if payload == "create":
            await db.set_pending_action(uid, "text")
            await send_with_effect(
                message,
                tr(prefs.lang, "ask_text", max_len=settings.max_text_len),
                effect_id=EFFECT_HEART,
                reply_markup=cancel_kb(prefs.lang),
            )
            return
        if payload == "icons":
            await send_with_effect(
                message,
                "🗂 <b>Real Icon Packs (Exchangers, Bot Devs, Channel Owners & JOIN BIRR)</b>\n"
                "Tap a pack below, or send a keyword (<code>crypto</code>, <code>trading</code>, <code>botdev</code>, <code>channel</code>, <code>joinbirr</code>):",
                effect_id=EFFECT_FIRE,
                reply_markup=icons_menu_kb(prefs.lang),
            )
            return
        if prefs.lang == "am":
            welcome = (
                f"👋 ሰላም! እኔ <b>@{bot_username}</b> ነኝ። "
                "ማንኛውንም ጽሁፍ ወደ ቆንጆ custom emoji ባነር እቀይራለሁ። "
                "ጽሁፍዎን ብቻ ይላኩ — ፓኩን ወዲያው እፈጥርልዎታለሁ!"
            )
        else:
            welcome = (
                f"👋 Hello! I'm <b>@{bot_username}</b>. "
                "I can convert any text into beautiful animated emoji text. "
                "Just send me your text and I will create a custom emoji pack for you!"
            )
        await send_with_effect(message, welcome, effect_id=EFFECT_HEART)

    @router.message(Command("help"))
    async def cmd_help(message: Message) -> None:
        if not await guard_message(message):
            return
        prefs = await db.ensure_user(message.from_user.id)
        await message.answer(tr(prefs.lang, "help_text"), reply_markup=back_menu_kb(prefs.lang))

    @router.message(Command("create", "new"))
    async def cmd_create(message: Message) -> None:
        if not await guard_message(message):
            return
        uid = message.from_user.id
        prefs = await db.ensure_user(uid)
        await db.set_pending_action(uid, "text")
        await message.answer(tr(prefs.lang, "ask_text", max_len=settings.max_text_len), reply_markup=cancel_kb(prefs.lang))

    @router.message(Command("import"))
    async def cmd_import(message: Message, bot: Bot) -> None:
        if not await guard_message(message):
            return
        uid = message.from_user.id
        prefs = await db.ensure_user(uid)
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) > 1 and parse_pack_short_name(parts[1]):
            await _run_import_pack(message, bot, db, uid, prefs.lang, parts[1])
            return
        await db.set_pending_action(uid, "import")
        await message.answer(tr(prefs.lang, "ask_import"), reply_markup=cancel_kb(prefs.lang))

    @router.message(Command("merge"))
    async def cmd_merge(message: Message, bot: Bot) -> None:
        if not await guard_message(message):
            return
        uid = message.from_user.id
        prefs = await db.ensure_user(uid)
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) > 1:
            names = parse_multiple_pack_short_names(parts[1])
            if len(names) >= 2:
                await _run_merge_packs(message, bot, db, settings, bot_username, uid, prefs.lang, names)
                return
        packs = await db.list_packs(uid)
        await _set_merge_selection(uid, set())
        await message.answer(tr(prefs.lang, "ask_merge_links"), reply_markup=merge_picker_kb(prefs.lang, packs, set()))

    @router.message(Command("icons", "icon"))
    async def cmd_icons(message: Message) -> None:
        if not await guard_message(message):
            return
        uid = message.from_user.id
        prefs = await db.ensure_user(uid)
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) > 1:
            key = find_icon_pack_key(parts[1])
            if key:
                wait_msg = await message.answer("⏳ Fetching real icon artwork…")
                try:
                    spec, tiles, preview = await build_icon_pack_assets(key, as_sticker=False)
                    await wait_msg.delete()
                    await message.answer_photo(
                        BufferedInputFile(preview, filename=f"{key}_icons.png"),
                        caption=f"{spec.emoji} <b>{html.escape(spec.title)}</b> ({len(tiles)} icons)\n{html.escape(spec.description)}",
                        reply_markup=icon_preview_kb(prefs.lang, key),
                    )
                except Exception as exc:
                    await wait_msg.edit_text(tr(prefs.lang, "error_generic", err=html.escape(str(exc)[:180])))
                return
        await message.answer(
            "🗂 <b>Real Icon Packs (Exchangers, Bot Devs, Channel Owners & JOIN BIRR)</b>\n"
            "Tap a pack below, or send a keyword (<code>crypto</code>, <code>trading</code>, <code>botdev</code>, <code>channel</code>, <code>joinbirr</code>):",
            reply_markup=icons_menu_kb(prefs.lang),
        )

    @router.message(Command("dice", "spin", "dart", "slot", "luck"))
    async def cmd_dice(message: Message) -> None:
        if not await guard_message(message):
            return
        prefs = await db.ensure_user(message.from_user.id)
        lang = prefs.lang
        raw_cmd = (message.text or "").split()[0].lstrip("/").split("@")[0].lower()
        parts = (message.text or "").split(maxsplit=1)
        arg = parts[1].strip().lower() if len(parts) > 1 else ""

        chosen = None
        if raw_cmd == "dart":
            chosen = "dart"
        elif raw_cmd in ("slot", "spin"):
            chosen = "slot"
        elif arg in DICE_GAMES:
            chosen = arg
        else:
            for k, (em, lbl_en, _) in DICE_GAMES.items():
                if arg and (arg == em or arg == lbl_en.lower()):
                    chosen = k
                    break

        if chosen:
            em = DICE_GAMES[chosen][0]
            await message.answer_dice(emoji=em, reply_markup=dice_again_kb(lang, chosen))
            return

        text = (
            "🎲 <b>Animated Giveaway & Luck Games</b>\n"
            "<blockquote>Tap any game below to launch a real Telegram animated dice, dart, or slot!</blockquote>"
            if lang == "en"
            else "🎲 <b>Animated Giveaway & ዕጣ ጨዋታዎች</b>\n"
            "<blockquote>ከታች ካሉት አንዱን ይጫኑና እውነተኛ የTelegram animated dice / slot ይወርውሩ!</blockquote>"
        )
        await send_with_effect(message, text, effect_id=EFFECT_THUMBS_UP, reply_markup=dice_menu_kb(lang))

    @router.callback_query(F.data.startswith("dc:"))
    async def cb_dice(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        prefs = await db.ensure_user(callback.from_user.id)
        lang = prefs.lang
        key = callback.data.split(":", 1)[1]
        if key == "menu":
            await callback.answer()
            text = (
                "🎲 <b>Animated Giveaway & Luck Games</b>\nPick a game:"
                if lang == "en"
                else "🎲 <b>Animated Giveaway & ዕጣ ጨዋታዎች</b>\nጨዋታ ይምረጡ፦"
            )
            await callback.message.answer(text, reply_markup=dice_menu_kb(lang))
            return
        if key not in DICE_GAMES:
            await callback.answer("Game not found", show_alert=True)
            return
        em = DICE_GAMES[key][0]
        await callback.answer(em)
        await callback.message.answer_dice(emoji=em, reply_markup=dice_again_kb(lang, key))

    @router.message(Command("effect", "effects", "fx"))
    async def cmd_effect(message: Message) -> None:
        if not await guard_message(message):
            return
        rows = [
            [
                InlineKeyboardButton(text=f"{em} {name.title()}", callback_data=f"fx:{name}")
                for name, (em, _eid) in list(EFFECT_OPTIONS.items())[i : i + 3]
            ]
            for i in range(0, len(EFFECT_OPTIONS), 3)
        ]
        await send_with_effect(
            message,
            "✨ <b>Free Telegram Message Effects</b>\n"
            "<blockquote>Tap any button below to fire a real full-screen effect!</blockquote>",
            effect_id=EFFECT_CONFETTI,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        )

    @router.callback_query(F.data.startswith("fx:"))
    async def cb_effect(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        key = callback.data.split(":", 1)[1]
        if key not in EFFECT_OPTIONS:
            await callback.answer("Unknown effect", show_alert=True)
            return
        em, eid = EFFECT_OPTIONS[key]
        await callback.answer(em)
        await send_with_effect(
            callback.message,
            f"{em} <b>{key.title()} Effect!</b>\n"
            "<i>Tap the tiny emoji next to the timestamp to replay it anytime.</i>",
            effect_id=eid,
        )

    @router.message(Command("my_emoji", "my_packs", "packs"))
    async def cmd_packs(message: Message) -> None:
        if not await guard_message(message):
            return
        uid = message.from_user.id
        prefs = await db.ensure_user(uid)
        packs = await db.list_packs(uid)
        if not packs:
            await message.answer(tr(prefs.lang, "packs_empty"), reply_markup=back_menu_kb(prefs.lang))
            return
        header = tr(prefs.lang, "packs_header", count=len(packs))
        if len(packs) >= 4:
            items_txt = "\n".join(
                f"• <a href='https://t.me/addemoji/{p.short_name}'>{html.escape(p.title)}</a> ({p.emoji_count})"
                for p in packs[:40]
            )
            if len(packs) > 40:
                items_txt += f"\n… +{len(packs) - 40} more"
            header += f"\n<blockquote expandable>{items_txt}</blockquote>"
        await message.answer(header, reply_markup=packs_list_kb(prefs.lang, packs), disable_web_page_preview=True)

    @router.message(Command("styles"))
    async def cmd_styles(message: Message) -> None:
        if not await guard_message(message):
            return
        prefs = await db.ensure_user(message.from_user.id)
        lang = prefs.lang
        await message.answer(
            tr(
                lang,
                "styles_overview",
                styles=", ".join(f"{s.emoji} {s.label_am if lang == 'am' else s.label_en}" for s in STYLES.values()),
                colors=", ".join(f"{c.emoji} {c.label_am if lang == 'am' else c.label_en}" for c in PALETTES.values()),
                anims=", ".join(f"{a.emoji} {a.label_am if lang == 'am' else a.label_en}" for a in ANIMATIONS.values()),
                fonts=", ".join(f"{f.emoji} {f.label_am if lang == 'am' else f.label_en}" for f in FONTS.values()),
            ),
            reply_markup=back_menu_kb(lang),
        )

    @router.message(Command("settings"))
    async def cmd_settings(message: Message) -> None:
        if not await guard_message(message):
            return
        prefs = await db.ensure_user(message.from_user.id)
        await message.answer(
            _format_settings_text(prefs.lang, prefs),
            reply_markup=settings_kb(
                prefs.lang, prefs.default_fmt, prefs.default_style, prefs.default_color, prefs.default_font, prefs.default_anim
            ),
        )

    @router.message(Command("stats"))
    async def cmd_stats(message: Message) -> None:
        if not await guard_message(message):
            return
        uid = message.from_user.id
        if settings.admin_ids and uid not in settings.admin_ids:
            return
        prefs = await db.ensure_user(uid)
        users, packs, emojis = await db.stats()
        await message.answer(tr(prefs.lang, "stats_text", users=users, packs=packs, emojis=emojis))

    @router.message(F.photo)
    async def on_photo(message: Message) -> None:
        if not await guard_message(message):
            return
        uid = message.from_user.id
        prefs = await db.ensure_user(uid)
        await db.set_pending_action(uid, f"photo:{message.photo[-1].file_id}")
        await message.answer(tr(prefs.lang, "photo_menu"), reply_markup=photo_grid_kb(prefs.lang))

    @router.message(F.text & ~F.text.startswith("/"))
    async def on_text(message: Message, bot: Bot) -> None:
        if not await guard_message(message):
            return
        uid = message.from_user.id
        prefs = await db.ensure_user(uid)
        pending = await db.get_pending_action(uid)
        raw = (message.text or "").strip()
        if not raw:
            await message.answer(tr(prefs.lang, "text_empty"))
            return

        if pending == "import":
            await db.set_pending_action(uid, None)
            await _run_import_pack(message, bot, db, uid, prefs.lang, raw)
            return

        if pending == "merge_links":
            names = parse_multiple_pack_short_names(raw)
            if len(names) < 2:
                await message.answer(tr(prefs.lang, "ask_merge_links"), reply_markup=cancel_kb(prefs.lang))
                return
            await db.set_pending_action(uid, None)
            await _run_merge_packs(message, bot, db, settings, bot_username, uid, prefs.lang, names)
            return

        if pending == "hex":
            parsed = parse_custom_color(raw)
            if not parsed:
                await message.answer(tr(prefs.lang, "invalid_hex"), reply_markup=cancel_kb(prefs.lang))
                return
            draft = await db.get_draft(uid)
            await db.set_pending_action(uid, None)
            if not draft:
                await message.answer(tr(prefs.lang, "no_active_draft"), reply_markup=main_menu_kb(prefs.lang))
                return
            updated = RenderOptions(**{**draft.__dict__, "color": parsed.key})
            await db.save_draft(uid, updated)
            await _send_or_update_preview(message, renderer, prefs.lang, updated, edit_existing=False)
            return

        if pending == "title":
            draft = await db.get_draft(uid)
            await db.set_pending_action(uid, None)
            if not draft:
                await message.answer(tr(prefs.lang, "no_active_draft"), reply_markup=main_menu_kb(prefs.lang))
                return
            updated = RenderOptions(**{**draft.__dict__, "pack_title": raw[:50], "append_pack_name": ""})
            await db.save_draft(uid, updated)
            await _send_or_update_preview(message, renderer, prefs.lang, updated, edit_existing=False)
            return

        # Auto-detect pasted t.me/addemoji/ link(s) anytime!
        if "t.me/addemoji/" in raw.lower() or "t.me/addstickers/" in raw.lower() or "tg://addemoji" in raw.lower():
            names = parse_multiple_pack_short_names(raw)
            await db.set_pending_action(uid, None)
            if len(names) >= 2:
                await _run_merge_packs(message, bot, db, settings, bot_username, uid, prefs.lang, names)
            elif len(names) == 1:
                await _run_import_pack(message, bot, db, uid, prefs.lang, names[0])
            return

        # Auto-match real icon pack keywords (joinbirr, crypto, trading, botdev, channel)!
        icon_key = find_icon_pack_key(raw)
        if icon_key:
            await db.set_pending_action(uid, None)
            wait_msg = await message.answer("⏳ Fetching real icon artwork…")
            try:
                spec, tiles, preview = await build_icon_pack_assets(icon_key, as_sticker=False)
                await wait_msg.delete()
                await message.answer_photo(
                    BufferedInputFile(preview, filename=f"{icon_key}_icons.png"),
                    caption=f"{spec.emoji} <b>{html.escape(spec.title)}</b> ({len(tiles)} icons)\n{html.escape(spec.description)}",
                    reply_markup=icon_preview_kb(prefs.lang, icon_key),
                )
            except Exception as exc:
                await wait_msg.edit_text(tr(prefs.lang, "error_generic", err=html.escape(str(exc)[:180])))
            return

        if len(raw) > settings.max_text_len:
            await message.answer(tr(prefs.lang, "text_too_long", max_len=settings.max_text_len), reply_markup=cancel_kb(prefs.lang))
            return

        await db.set_pending_action(uid, None)
        lines_mode = 2 if ("\n" in raw or "|" in raw) else 1
        opts = RenderOptions(
            text=raw,
            mode="banner",
            style=prefs.default_style if prefs.default_style in STYLES else "pill",
            color=prefs.default_color if prefs.default_color in PALETTES else "diamond",
            font=prefs.default_font if prefs.default_font in FONTS else "bold",
            fmt="static" if prefs.default_anim == "none" else "tgs",
            animation=prefs.default_anim if prefs.default_anim in ANIMATIONS else "none",
            lines=lines_mode,
        )
        await db.save_draft(uid, opts)
        await _send_or_update_preview(message, renderer, prefs.lang, opts, edit_existing=False)

    # ---------- Icon & Sticker Library callbacks ----------
    @router.callback_query(F.data.startswith("ic:"))
    async def cb_icons(callback: CallbackQuery, bot: Bot) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        lang = prefs.lang
        parts = callback.data.split(":", 2)
        action = parts[1]

        if action == "menu":
            await callback.answer()
            await callback.message.answer(
                "🗂 <b>Real Icon Packs (Exchangers, Bot Devs, Channel Owners & JOIN BIRR)</b>\nTap a pack:",
                reply_markup=icons_menu_kb(lang),
            )
            return

        key = parts[2] if len(parts) > 2 else ""
        if key not in ICON_PACKS:
            await callback.answer("Icon pack not found", show_alert=True)
            return

        if action == "show":
            await callback.answer("⏳")
            wait_msg = await callback.message.answer("⏳ Fetching real icon artwork…")
            try:
                spec, tiles, preview = await build_icon_pack_assets(key, as_sticker=False)
                await wait_msg.delete()
                await callback.message.answer_photo(
                    BufferedInputFile(preview, filename=f"{key}_icons.png"),
                    caption=f"{spec.emoji} <b>{html.escape(spec.title)}</b> ({len(tiles)} icons)\n{html.escape(spec.description)}",
                    reply_markup=icon_preview_kb(lang, key),
                )
            except Exception as exc:
                await wait_msg.edit_text(tr(lang, "error_generic", err=html.escape(str(exc)[:180])))
            return

        if action == "text":
            await callback.answer()
            spec = ICON_PACKS[key]
            opts = RenderOptions(
                text="JOIN BIRR" if key == "joinbirr" else spec.title.split("(")[0].strip()[:24],
                mode="banner",
                style="pill",
                color="emerald" if key == "joinbirr" else "diamond",
                font="bold",
                fmt="static",
                animation="none",
            )
            await db.save_draft(uid, opts)
            await _send_or_update_preview(callback.message, renderer, lang, opts, edit_existing=False)
            return

        if action in ("emoji", "sticker"):
            as_sticker = action == "sticker"
            await callback.answer("⏳")
            status_msg = await callback.message.answer(
                f"⏳ Building <b>{html.escape(ICON_PACKS[key].title)}</b> {'Sticker' if as_sticker else 'Custom Emoji'} pack…"
            )
            try:
                spec, tiles, _preview = await build_icon_pack_assets(key, as_sticker=as_sticker)
                stype = "regular" if as_sticker else "custom_emoji"
                pack_title = build_pack_title(
                    f"{spec.title} {'Stickers' if as_sticker else 'Emojis'}",
                    settings.watermark_suffix,
                )

                async def on_prog(done: int, total: int) -> None:
                    try:
                        await status_msg.edit_text(tr(lang, "uploading", bar=_progress_bar(done, total), done=done, total=total))
                    except TelegramBadRequest:
                        pass

                short_name, count, items = await upload_new_emoji_pack(
                    bot=bot,
                    user_id=uid,
                    bot_username=bot_username,
                    title=pack_title,
                    tiles=tiles,
                    needs_repainting=False,
                    sticker_type=stype,
                    on_progress=on_prog,
                )
                await db.record_pack(
                    uid, short_name, pack_title, "static", count, "created", False, [it.to_dict() for it in items]
                )
                saved = await db.get_pack_by_short_name(uid, short_name)
                link_kind = "addstickers" if as_sticker else "addemoji"
                link = f"https://t.me/{link_kind}/{short_name}"
                try:
                    await status_msg.delete()
                except TelegramBadRequest:
                    pass
                kb = (
                    pack_done_kb(lang, short_name, pack_title, saved.id if saved else None)
                    if not as_sticker
                    else InlineKeyboardMarkup(
                        inline_keyboard=[[InlineKeyboardButton(text="➕ Add Sticker Pack", url=link)]]
                    )
                )
                await send_with_effect(
                    callback.message,
                    f"✅ <b>{html.escape(pack_title)}</b> confirmed by Telegram!\n"
                    f"<blockquote>🧩 Items: <b>{count}</b> ({'512×512 Sticker' if as_sticker else '100×100 Custom Emoji'})\n"
                    f"🔗 {link}</blockquote>",
                    effect_id=EFFECT_FIRE,
                    reply_markup=kb,
                    disable_web_page_preview=True,
                )
            except Exception as exc:
                logger.exception("Icon pack build failed for %s", key)
                await status_msg.edit_text(tr(lang, "error_generic", err=html.escape(str(exc)[:220])))

    # ---------- Navigation ----------
    @router.callback_query(F.data.startswith("nav:"))
    async def cb_nav(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        lang = prefs.lang
        action = callback.data.split(":", 1)[1]
        await callback.answer()

        if action in ("menu", "cancel"):
            await db.set_pending_action(uid, None)
            await _safe_edit_text(callback.message, tr(lang, "welcome"), reply_markup=main_menu_kb(lang))
        elif action == "create":
            await db.set_pending_action(uid, "text")
            await callback.message.answer(tr(lang, "ask_text", max_len=settings.max_text_len), reply_markup=cancel_kb(lang))
        elif action == "import":
            await db.set_pending_action(uid, "import")
            await callback.message.answer(tr(lang, "ask_import"), reply_markup=cancel_kb(lang))
        elif action == "merge":
            packs = await db.list_packs(uid)
            await _set_merge_selection(uid, set())
            await _safe_edit_text(callback.message, tr(lang, "ask_merge_links"), reply_markup=merge_picker_kb(lang, packs, set()))
        elif action == "packs":
            packs = await db.list_packs(uid)
            if not packs:
                await _safe_edit_text(callback.message, tr(lang, "packs_empty"), reply_markup=back_menu_kb(lang))
            else:
                await _safe_edit_text(callback.message, tr(lang, "packs_header", count=len(packs)), reply_markup=packs_list_kb(lang, packs))
        elif action == "styles":
            await _safe_edit_text(
                callback.message,
                tr(
                    lang,
                    "styles_overview",
                    styles=", ".join(f"{s.emoji} {s.label_am if lang == 'am' else s.label_en}" for s in STYLES.values()),
                    colors=", ".join(f"{c.emoji} {c.label_am if lang == 'am' else c.label_en}" for c in PALETTES.values()),
                    anims=", ".join(f"{a.emoji} {a.label_am if lang == 'am' else a.label_en}" for a in ANIMATIONS.values()),
                    fonts=", ".join(f"{f.emoji} {f.label_am if lang == 'am' else f.label_en}" for f in FONTS.values()),
                ),
                reply_markup=back_menu_kb(lang),
            )
        elif action == "settings":
            await _safe_edit_text(
                callback.message,
                _format_settings_text(lang, prefs),
                reply_markup=settings_kb(
                    lang, prefs.default_fmt, prefs.default_style, prefs.default_color, prefs.default_font, prefs.default_anim
                ),
            )
        elif action == "help":
            await _safe_edit_text(callback.message, tr(lang, "help_text"), reply_markup=back_menu_kb(lang))

    # ---------- Merge callbacks ----------
    @router.callback_query(F.data.startswith("mg:"))
    async def cb_merge(callback: CallbackQuery, bot: Bot) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        lang = prefs.lang
        action = callback.data.split(":", 1)[1]

        if action == "links":
            await callback.answer()
            await db.set_pending_action(uid, "merge_links")
            await callback.message.answer(tr(lang, "ask_merge_links"), reply_markup=cancel_kb(lang))
            return

        if action.startswith("tog:"):
            pid = int(action.split(":", 1)[1])
            sel = await _get_merge_selection(uid)
            if pid in sel:
                sel.remove(pid)
            else:
                sel.add(pid)
            await _set_merge_selection(uid, sel)
            packs = await db.list_packs(uid)
            await callback.answer()
            await _safe_edit_text(callback.message, tr(lang, "ask_merge_links"), reply_markup=merge_picker_kb(lang, packs, sel))
            return

        if action == "run":
            sel = await _get_merge_selection(uid)
            names: list[str] = []
            for pid in sorted(sel):
                p = await db.get_pack_by_id(uid, pid)
                if p:
                    names.append(p.short_name)
            if len(names) < 2:
                await callback.answer("Select at least 2 packs", show_alert=True)
                return
            await callback.answer("⏳")
            await db.set_pending_action(uid, None)
            await _run_merge_packs(callback.message, bot, db, settings, bot_username, uid, lang, names)

    # ---------- Settings ----------
    @router.callback_query(F.data.startswith("cfg:"))
    async def cb_settings(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        what = callback.data.split(":", 1)[1]
        if what == "lang":
            await db.update_pref(uid, "lang", "en" if prefs.lang == "am" else "am")
        elif what == "fmt":
            fmts = ["tgs", "static", "video"] if renderer.video_available else ["tgs", "static"]
            await db.update_pref(uid, "default_fmt", _cycle_key(fmts, prefs.default_fmt))
        elif what == "style":
            await db.update_pref(uid, "default_style", _cycle_key(list(STYLES.keys()), prefs.default_style))
        elif what == "color":
            await db.update_pref(uid, "default_color", _cycle_key(list(PALETTES.keys()), prefs.default_color))
        elif what == "font":
            await db.update_pref(uid, "default_font", _cycle_key(list(FONTS.keys()), prefs.default_font))
        elif what == "anim":
            await db.update_pref(uid, "default_anim", _cycle_key(list(ANIMATIONS.keys()), prefs.default_anim))

        prefs = await db.ensure_user(uid)
        await callback.answer()
        await _safe_edit_text(
            callback.message,
            _format_settings_text(prefs.lang, prefs),
            reply_markup=settings_kb(
                prefs.lang, prefs.default_fmt, prefs.default_style, prefs.default_color, prefs.default_font, prefs.default_anim
            ),
        )

    # ---------- Studio Pickers ----------
    @router.callback_query(F.data.startswith("pick:"))
    async def cb_pick(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        draft = await db.get_draft(uid)
        if not draft:
            await callback.answer(tr(prefs.lang, "no_active_draft"), show_alert=True)
            return
        kind = callback.data.split(":", 1)[1]
        lang = prefs.lang
        await callback.answer()

        if kind == "style":
            await _safe_edit_markup(callback.message, tr(lang, "pick_style"), style_picker_kb(lang, draft.style))
        elif kind == "color":
            await _safe_edit_markup(callback.message, tr(lang, "pick_color"), color_picker_kb(lang, draft.color))
        elif kind == "font":
            await _safe_edit_markup(callback.message, tr(lang, "pick_font"), font_picker_kb(lang, draft.font))
        elif kind == "fmt":
            await _safe_edit_markup(callback.message, tr(lang, "pick_fmt"), fmt_picker_kb(lang, draft.fmt, renderer.video_available))
        elif kind == "anim":
            await _safe_edit_markup(callback.message, tr(lang, "pick_anim"), anim_picker_kb(lang, draft.animation))
        elif kind == "mode":
            await _safe_edit_markup(callback.message, tr(lang, "pick_mode"), mode_picker_kb(lang, draft.mode))
        elif kind == "tiles":
            await _safe_edit_markup(callback.message, tr(lang, "pick_tiles"), tiles_picker_kb(lang, draft.tiles, settings.max_tiles_banner))
        elif kind == "append":
            packs = await db.list_packs(uid)
            await _safe_edit_markup(callback.message, tr(lang, "pick_append"), append_picker_kb(lang, packs, draft.append_pack_name))

    @router.callback_query(F.data.startswith("step:"))
    async def cb_step(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        draft = await db.get_draft(uid)
        if not draft:
            await callback.answer(tr(prefs.lang, "no_active_draft"), show_alert=True)
            return
        _, field, direction = callback.data.split(":", 2)
        delta = 1 if direction == "next" else -1
        d = dict(draft.__dict__)

        def _shift(keys: list[str], cur: str) -> str:
            idx = keys.index(cur) if cur in keys else 0
            return keys[(idx + delta) % len(keys)]

        if field == "font":
            d["font"] = _shift(list(FONTS.keys()), draft.font)
        elif field == "color":
            d["color"] = _shift(list(PALETTES.keys()), draft.color)
        elif field == "style":
            d["style"] = _shift(list(STYLES.keys()), draft.style)
        elif field == "anim":
            new_anim = _shift(list(ANIMATIONS.keys()), draft.animation)
            d["animation"] = new_anim
            # Instant automatic format selection: 🚫 None -> crisp Static PNG, any anim -> 60fps TGS!
            d["fmt"] = "static" if new_anim == "none" else "tgs"

        updated = RenderOptions(**d)
        await db.save_draft(uid, updated)
        await callback.answer()
        await _send_or_update_preview(callback.message, renderer, prefs.lang, updated, edit_existing=True)

    @router.callback_query(F.data.startswith("set:"))
    async def cb_set(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        draft = await db.get_draft(uid)
        if not draft:
            await callback.answer(tr(prefs.lang, "no_active_draft"), show_alert=True)
            return

        _, field, value = callback.data.split(":", 2)
        if field == "fmt" and value == "video" and not renderer.video_available:
            await callback.answer(
                "WEBM video encoding needs PyAV/NumPy (>=512MB RAM). Use TGS Animated Vector or Static PNG!",
                show_alert=True,
            )
            return

        d = dict(draft.__dict__)
        if field == "style" and value in STYLES:
            d["style"] = value
        elif field == "color" and value in PALETTES:
            d["color"] = value
        elif field == "font" and value in FONTS:
            d["font"] = value
        elif field == "fmt" and value in ("tgs", "static", "video"):
            d["fmt"] = value
        elif field == "anim" and value in ANIMATIONS:
            d["animation"] = value
        elif field == "mode" and value in ("banner", "letters", "badge"):
            d["mode"] = value
            if value != "banner":
                d["tiles"] = 0
        elif field == "tiles":
            d["tiles"] = max(0, min(int(value), settings.max_tiles_banner))
        elif field == "append":
            if not value:
                d["append_pack_name"] = ""
            else:
                pack = await db.get_pack_by_id(uid, int(value))
                d["append_pack_name"] = pack.short_name if pack else ""

        updated = RenderOptions(**d)
        await db.save_draft(uid, updated)
        await callback.answer("✓")
        await _send_or_update_preview(callback.message, renderer, prefs.lang, updated, edit_existing=True)

    @router.callback_query(F.data.startswith("tog:"))
    async def cb_toggle(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        draft = await db.get_draft(uid)
        if not draft:
            await callback.answer(tr(prefs.lang, "no_active_draft"), show_alert=True)
            return

        what = callback.data.split(":", 1)[1]
        d = dict(draft.__dict__)
        if what == "lines":
            d["lines"] = 2 if draft.lines == 1 else 1
        elif what == "case":
            # Cycle: Preserve (Ab) -> UPPER (AA) -> lower (aa) -> Preserve
            if not draft.uppercase and not draft.lowercase:
                d["uppercase"], d["lowercase"] = True, False
            elif draft.uppercase:
                d["uppercase"], d["lowercase"] = False, True
            else:
                d["uppercase"], d["lowercase"] = False, False
        elif what == "unique":
            d["unique_letters"] = not draft.unique_letters

        updated = RenderOptions(**d)
        await db.save_draft(uid, updated)
        await callback.answer("✓")
        await _send_or_update_preview(callback.message, renderer, prefs.lang, updated, edit_existing=True)

    @router.callback_query(F.data.startswith("ask:"))
    async def cb_ask(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        what = callback.data.split(":", 1)[1]
        await callback.answer()
        if what == "hex":
            await db.set_pending_action(uid, "hex")
            await callback.message.answer(tr(prefs.lang, "ask_hex"), reply_markup=cancel_kb(prefs.lang))
        elif what == "title":
            await db.set_pending_action(uid, "title")
            await callback.message.answer(tr(prefs.lang, "ask_pack_title"), reply_markup=cancel_kb(prefs.lang))

    @router.callback_query(F.data == "act:studio")
    async def cb_studio(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        draft = await db.get_draft(uid)
        if not draft:
            await callback.answer(tr(prefs.lang, "no_active_draft"), show_alert=True)
            return
        await callback.answer()
        await _safe_edit_markup(
            callback.message,
            _format_preview_caption(prefs.lang, draft, renderer.estimate_count(draft)),
            studio_kb(prefs.lang, draft, renderer.video_available),
        )

    # ---------- Build & Confirm Custom Emoji Pack ----------
    @router.callback_query(F.data == "act:build")
    async def cb_build(callback: CallbackQuery, bot: Bot) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        lang = prefs.lang
        draft = await db.get_draft(uid)
        if not draft:
            await callback.answer(tr(lang, "no_active_draft"), show_alert=True)
            return

        await callback.answer("⏳")
        est = renderer.estimate_count(draft)
        status_msg = await callback.message.answer(tr(lang, "rendering", bar=_progress_bar(0, est), done=0, total=est))

        try:
            res = await asyncio.to_thread(renderer.render_pack_assets, draft)
            await status_msg.edit_text(tr(lang, "uploading", bar=_progress_bar(0, res.tile_count), done=0, total=res.tile_count))

            async def on_prog(done: int, total: int) -> None:
                try:
                    await status_msg.edit_text(tr(lang, "uploading", bar=_progress_bar(done, total), done=done, total=total))
                except TelegramBadRequest:
                    pass

            async def on_flood(sec: int) -> None:
                try:
                    await status_msg.edit_text(tr(lang, "flood_wait", sec=sec))
                except TelegramBadRequest:
                    pass

            fmt_label = _fmt_display(lang, "static" if res.sticker_format == "static" else ("video" if res.sticker_format == "video" else "tgs"))
            pack_title = build_pack_title(draft.pack_title or draft.text, settings.watermark_suffix)

            if draft.append_pack_name:
                added, total_count, need_new, all_items = await append_tiles_to_pack(
                    bot, uid, draft.append_pack_name, res.tiles, on_progress=on_prog, on_flood=on_flood
                )
                if not need_new:
                    await db.update_pack_count(draft.append_pack_name, total_count, [it.to_dict() for it in all_items])
                    existing = await db.get_pack_by_short_name(uid, draft.append_pack_name)
                    try:
                        await status_msg.delete()
                    except TelegramBadRequest:
                        pass
                    await send_with_effect(
                        callback.message,
                        tr(
                            lang,
                            "appended_ok",
                            added=added,
                            title=html.escape(existing.title if existing else draft.append_pack_name),
                            count=total_count,
                            link=f"https://t.me/addemoji/{draft.append_pack_name}",
                        ),
                        effect_id=EFFECT_CONFETTI,
                        reply_markup=pack_done_kb(
                            lang,
                            draft.append_pack_name,
                            existing.title if existing else draft.append_pack_name,
                            existing.id if existing else None,
                        ),
                        disable_web_page_preview=True,
                    )
                    return
                await status_msg.edit_text(tr(lang, "pack_full_new"))

            short_name, count, items = await upload_new_emoji_pack(
                bot=bot,
                user_id=uid,
                bot_username=bot_username,
                title=pack_title,
                tiles=res.tiles,
                needs_repainting=res.needs_repainting,
                on_progress=on_prog,
                on_flood=on_flood,
            )
            await db.record_pack(
                user_id=uid,
                short_name=short_name,
                title=pack_title,
                sticker_format=res.sticker_format,
                emoji_count=count,
                source="created",
                needs_repainting=res.needs_repainting,
                emoji_items=[it.to_dict() for it in items],
            )
            saved = await db.get_pack_by_short_name(uid, short_name)
            repaint_tag = "\n🎭 <code>needs_repainting=true</code>" if res.needs_repainting else ""
            try:
                await status_msg.delete()
            except TelegramBadRequest:
                pass
            await send_with_effect(
                callback.message,
                tr(
                    lang,
                    "created_ok",
                    title=html.escape(pack_title),
                    count=count,
                    fmt=fmt_label,
                    repaint_tag=repaint_tag,
                    link=f"https://t.me/addemoji/{short_name}",
                ),
                effect_id=EFFECT_CONFETTI,
                reply_markup=pack_done_kb(lang, short_name, pack_title, saved.id if saved else None),
                disable_web_page_preview=True,
            )
        except Exception as exc:
            logger.exception("Pack build failed for user %d", uid)
            await status_msg.edit_text(tr(lang, "error_generic", err=html.escape(str(exc)[:220])), reply_markup=back_menu_kb(lang))

    # ---------- Image Grid Splitter ----------
    @router.callback_query(F.data.startswith("img:"))
    async def cb_image_split(callback: CallbackQuery, bot: Bot) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        lang = prefs.lang
        pending = await db.get_pending_action(uid)
        if not pending or not pending.startswith("photo:"):
            await callback.answer(tr(lang, "no_active_draft"), show_alert=True)
            return

        file_id = pending.split(":", 1)[1]
        _, cols_s, rows_s = callback.data.split(":")
        cols, rows = int(cols_s), int(rows_s)
        await db.set_pending_action(uid, None)
        await callback.answer("⏳")

        status_msg = await callback.message.answer(tr(lang, "photo_splitting", cols=cols, rows=rows))
        try:
            tg_file = await bot.get_file(file_id)
            buf = io.BytesIO()
            await bot.download_file(tg_file.file_path, destination=buf)
            res = await asyncio.to_thread(renderer.split_image_to_tiles, buf.getvalue(), cols, rows)

            async def on_prog(done: int, total: int) -> None:
                try:
                    await status_msg.edit_text(tr(lang, "uploading", bar=_progress_bar(done, total), done=done, total=total))
                except TelegramBadRequest:
                    pass

            pack_title = build_pack_title(f"Photo Grid {cols}x{rows}", settings.watermark_suffix)
            short_name, count, items = await upload_new_emoji_pack(
                bot=bot,
                user_id=uid,
                bot_username=bot_username,
                title=pack_title,
                tiles=res.tiles,
                needs_repainting=False,
                on_progress=on_prog,
            )
            await db.record_pack(uid, short_name, pack_title, "static", count, "created", False, [it.to_dict() for it in items])
            saved = await db.get_pack_by_short_name(uid, short_name)
            try:
                await status_msg.delete()
            except TelegramBadRequest:
                pass
            await send_with_effect(
                callback.message,
                tr(lang, "created_ok", title=html.escape(pack_title), count=count, fmt=tr(lang, "fmt_static"), repaint_tag="", link=f"https://t.me/addemoji/{short_name}"),
                effect_id=EFFECT_CONFETTI,
                reply_markup=pack_done_kb(lang, short_name, pack_title, saved.id if saved else None),
                disable_web_page_preview=True,
            )
        except Exception as exc:
            logger.exception("Image split failed for user %d", uid)
            await status_msg.edit_text(tr(lang, "error_generic", err=html.escape(str(exc)[:220])), reply_markup=back_menu_kb(lang))

    # ---------- Pack Inspect / IDs / Entities / Delete ----------
    @router.callback_query(F.data.startswith("pk:view:"))
    async def cb_pack_view(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        pack = await db.get_pack_by_id(uid, int(callback.data.split(":")[2]))
        if not pack:
            await callback.answer("Not found", show_alert=True)
            return
        await callback.answer()
        repaint_tag = "\n🎭 <code>needs_repainting=true</code>" if pack.needs_repainting else ""
        await _safe_edit_text(
            callback.message,
            tr(
                prefs.lang,
                "pack_detail",
                title=html.escape(pack.title),
                short_name=pack.short_name,
                count=pack.emoji_count,
                fmt=pack.sticker_format,
                source=pack.source,
                repaint_tag=repaint_tag,
            ),
            reply_markup=pack_detail_kb(prefs.lang, pack),
        )

    @router.callback_query(F.data.startswith("pk:ids:"))
    async def cb_pack_ids(callback: CallbackQuery, bot: Bot) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        pack = await db.get_pack_by_id(uid, int(callback.data.split(":")[2]))
        if not pack:
            await callback.answer("Not found", show_alert=True)
            return
        await callback.answer("🆔")
        items = pack.emoji_items
        if not items:
            try:
                fetched = await fetch_custom_emoji_pack(bot, pack.short_name)
                items = [it.to_dict() for it in fetched.items]
                await db.update_pack_count(pack.short_name, len(items), items)
            except Exception as exc:
                await callback.message.answer(tr(prefs.lang, "error_generic", err=html.escape(str(exc)[:180])))
                return
        id_lines: list[str] = []
        for idx, it in enumerate(items[:40], start=1):
            cid = it.get("custom_emoji_id") or ""
            alt = html.escape(str(it.get("emoji") or "💎"))
            fmt = it.get("format") or pack.sticker_format
            id_lines.append(f"{idx:02d}. {alt} <code>{cid}</code> ({fmt})")
        if len(items) > 40:
            id_lines.append(f"… +{len(items) - 40} more")
        header = f"🆔 <b>{html.escape(pack.title)}</b> — <code>custom_emoji_id</code> ({len(items)}):"
        body = "\n".join(id_lines) if id_lines else "—"
        msg_text = f"{header}\n<blockquote expandable>{body}</blockquote>"
        await callback.message.answer(msg_text, reply_markup=pack_detail_kb(prefs.lang, pack))

    @router.callback_query(F.data.startswith("pk:ent:"))
    async def cb_pack_entities(callback: CallbackQuery, bot: Bot) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        pack = await db.get_pack_by_id(uid, int(callback.data.split(":")[2]))
        if not pack:
            await callback.answer("Not found", show_alert=True)
            return
        await callback.answer("✨")
        items = pack.emoji_items
        if not items:
            try:
                fetched = await fetch_custom_emoji_pack(bot, pack.short_name)
                items = [it.to_dict() for it in fetched.items]
                await db.update_pack_count(pack.short_name, len(items), items)
            except Exception as exc:
                await callback.message.answer(tr(prefs.lang, "error_generic", err=html.escape(str(exc)[:180])))
                return
        try:
            text, entities = build_custom_emoji_entities(items, header=f"{pack.title}\n", separator="", max_items=30)
            # Send WITHOUT parse_mode so our exact UTF-16 MessageEntity list is sent verbatim!
            await callback.message.answer(text, entities=entities, parse_mode=None)
            await callback.message.answer(tr(prefs.lang, "entity_note").strip())
        except Exception as exc:
            await callback.message.answer(tr(prefs.lang, "error_generic", err=html.escape(str(exc)[:180])))

    @router.callback_query(F.data.startswith("pk:delask:"))
    async def cb_del_ask(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        pack = await db.get_pack_by_id(uid, int(callback.data.split(":")[2]))
        if not pack:
            await callback.answer("Not found", show_alert=True)
            return
        await callback.answer()
        await _safe_edit_text(callback.message, tr(prefs.lang, "pack_delete_confirm", title=html.escape(pack.title)), reply_markup=confirm_delete_kb(prefs.lang, pack.id))

    @router.callback_query(F.data.startswith("pk:delok:"))
    async def cb_del_ok(callback: CallbackQuery, bot: Bot) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        pack = await db.delete_pack(uid, int(callback.data.split(":")[2]))
        if pack and pack.source != "imported":
            await delete_telegram_pack(bot, pack.short_name)
        await callback.answer(tr(prefs.lang, "pack_deleted"), show_alert=True)
        packs = await db.list_packs(uid)
        if not packs:
            await _safe_edit_text(callback.message, tr(prefs.lang, "packs_empty"), reply_markup=back_menu_kb(prefs.lang))
        else:
            await _safe_edit_text(callback.message, tr(prefs.lang, "packs_header", count=len(packs)), reply_markup=packs_list_kb(prefs.lang, packs))

    # ---------- Inline Mode (@text2sticker1_bot <query>) ----------
    @router.inline_query()
    async def on_inline_query(inline_query: InlineQuery) -> None:
        if not inline_query.from_user or not _is_allowed(settings, inline_query.from_user.id):
            await inline_query.answer([], cache_time=5, is_personal=True)
            return
        uid = inline_query.from_user.id
        q = (inline_query.query or "").strip()
        ql = q.lower()
        results: list[InlineQueryResultArticle] = []

        # 1. Styled cards when the user types text
        if q:
            safe_q = html.escape(q[:300])
            results.append(
                InlineQueryResultArticle(
                    id="card_quote",
                    title=f"💬 Quote Card: {q[:40]}",
                    description="Sleek Telegram quote card (<blockquote>)",
                    input_message_content=InputTextMessageContent(
                        message_text=f"<blockquote>{safe_q}</blockquote>",
                        parse_mode="HTML",
                    ),
                )
            )
            results.append(
                InlineQueryResultArticle(
                    id="card_exp",
                    title=f"📂 Expandable Card: {q[:38]}",
                    description="Tap-to-expand collapsible card (<blockquote expandable>)",
                    input_message_content=InputTextMessageContent(
                        message_text=f"<blockquote expandable>{safe_q}</blockquote>",
                        parse_mode="HTML",
                    ),
                )
            )
            results.append(
                InlineQueryResultArticle(
                    id="card_bold",
                    title=f"💎 Bold Title: {q[:40]}",
                    description="Clean bold headline with link to create animated pack",
                    input_message_content=InputTextMessageContent(
                        message_text=f"<b>💎 {safe_q}</b>",
                        parse_mode="HTML",
                    ),
                    reply_markup=InlineKeyboardMarkup(
                        inline_keyboard=[
                            [
                                InlineKeyboardButton(
                                    text="✨ Make Custom Emoji Pack",
                                    url=f"https://t.me/{bot_username}?start=create",
                                )
                            ]
                        ]
                    ),
                )
            )

        # 2. User's saved custom emoji packs (filtered if query present)
        try:
            packs = await db.list_packs(uid)
        except Exception:
            packs = []
        for p in packs:
            if q and ql not in p.title.lower() and ql not in p.short_name.lower():
                continue
            url = f"https://t.me/addemoji/{p.short_name}"
            results.append(
                InlineQueryResultArticle(
                    id=f"pk_{p.id}",
                    title=f"📦 {p.title[:48]} ({p.emoji_count})",
                    description=f"Custom Emoji Pack • {p.sticker_format} • Tap to share link",
                    input_message_content=InputTextMessageContent(
                        message_text=(
                            f"💎 <b>{html.escape(p.title)}</b>\n"
                            f"<blockquote>🧩 {p.emoji_count} custom emojis ({p.sticker_format})\n"
                            f"🔗 {url}</blockquote>"
                        ),
                        parse_mode="HTML",
                        disable_web_page_preview=False,
                    ),
                    reply_markup=InlineKeyboardMarkup(
                        inline_keyboard=[[InlineKeyboardButton(text="➕ Add Emoji Pack", url=url)]]
                    ),
                )
            )
            if len(results) >= 18:
                break

        # 3. Featured real icon packs (JOIN BIRR, Crypto, Trading, BotDev, Channel)
        for key, spec in ICON_PACKS.items():
            hay = f"{key} {spec.title} {spec.description} {' '.join(spec.aliases)}".lower()
            if q and ql not in hay:
                continue
            results.append(
                InlineQueryResultArticle(
                    id=f"ic_{key}",
                    title=f"{spec.emoji} {spec.title}",
                    description=spec.description[:80],
                    input_message_content=InputTextMessageContent(
                        message_text=(
                            f"{spec.emoji} <b>{html.escape(spec.title)}</b>\n"
                            f"<blockquote>{html.escape(spec.description)}</blockquote>\n"
                            f"👉 Open @{bot_username} and type <code>{key}</code>"
                        ),
                        parse_mode="HTML",
                    ),
                    reply_markup=InlineKeyboardMarkup(
                        inline_keyboard=[
                            [
                                InlineKeyboardButton(
                                    text=f"🗂 Open {spec.emoji} {spec.title[:20]}",
                                    url=f"https://t.me/{bot_username}?start=icons",
                                )
                            ]
                        ]
                    ),
                )
            )
            if len(results) >= 24:
                break

        await inline_query.answer(
            results[:25],
            cache_time=5,
            is_personal=True,
            button=InlineQueryResultsButton(
                text=f"💎 Create Emoji Pack" + (f": {q[:18]}" if q else ""),
                start_parameter="create",
            ),
        )

    return router
