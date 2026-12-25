from __future__ import annotations

import asyncio
import html
import io
import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InputMediaAnimation,
    InputMediaPhoto,
    Message,
)

from .config import Settings
from .db import Database
from .i18n import tr
from .keyboards import (
    anim_picker_kb,
    append_picker_kb,
    back_menu_kb,
    cancel_kb,
    color_picker_kb,
    confirm_delete_kb,
    font_picker_kb,
    main_menu_kb,
    mode_picker_kb,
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
    build_pack_title,
    delete_telegram_pack,
    upload_new_emoji_pack,
)

logger = logging.getLogger(__name__)


def _cycle_key(keys: list[str], current: str) -> str:
    if current not in keys:
        return keys[0]
    return keys[(keys.index(current) + 1) % len(keys)]


def _format_preview_caption(lang: str, opts: RenderOptions, tile_count: int, video_available: bool = True) -> str:
    style = STYLES.get(opts.style, STYLES["pill"])
    font = FONTS.get(opts.font, FONTS["impact"])
    anim = ANIMATIONS.get(opts.animation, ANIMATIONS["shimmer"])
    mode_label = tr(lang, f"mode_{opts.mode}")
    is_anim = video_available and opts.fmt == "video" and opts.style != "adaptive"
    fmt_label = tr(lang, "fmt_video" if is_anim else "fmt_static")
    anim_line = (
        f"\n⚡ {anim.label_am if lang == 'am' else anim.label_en}"
        if is_anim
        else ""
    )
    append_line = (
        f"\n➕ <code>{html.escape(opts.append_pack_name)}</code>"
        if opts.append_pack_name
        else ""
    )
    return tr(
        lang,
        "preview_caption",
        text=html.escape(opts.text[:60]),
        mode=mode_label,
        tiles=tile_count,
        style=f"{style.emoji} {style.label_am if lang == 'am' else style.label_en}",
        color=palette_label(opts.color, lang),
        font=f"{font.emoji} {font.label_am if lang == 'am' else font.label_en}",
        fmt=fmt_label,
        anim_line=anim_line,
        append_line=append_line,
    )


def _format_settings_text(lang: str, prefs) -> str:
    st = STYLES.get(prefs.default_style, STYLES["pill"])
    ft = FONTS.get(prefs.default_font, FONTS["impact"])
    return tr(
        lang,
        "settings_text",
        lang_name=tr(lang, f"lang_name_{lang}"),
        fmt=tr(lang, "fmt_video" if prefs.default_fmt == "video" else "fmt_static"),
        style=f"{st.emoji} {st.label_am if lang == 'am' else st.label_en}",
        color=palette_label(prefs.default_color, lang),
        font=f"{ft.emoji} {ft.label_am if lang == 'am' else ft.label_en}",
    )


def _is_allowed(settings: Settings, user_id: int) -> bool:
    if not settings.allowed_user_ids:
        return True
    return user_id in settings.allowed_user_ids or user_id in settings.admin_ids


async def _safe_edit_text(message: Message, text: str, reply_markup=None) -> None:
    try:
        if message.text is not None:
            await message.edit_text(text, reply_markup=reply_markup)
        else:
            await message.edit_caption(caption=text, reply_markup=reply_markup)
    except TelegramBadRequest as exc:
        if "not modified" not in str(exc).lower():
            await message.answer(text, reply_markup=reply_markup)


async def _safe_edit_markup(message: Message, text: str, reply_markup=None) -> None:
    try:
        if message.text is not None:
            await message.edit_text(text, reply_markup=reply_markup)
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
    caption = _format_preview_caption(lang, opts, res.tile_count, renderer.video_available)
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

    @router.message(CommandStart())
    async def cmd_start(message: Message) -> None:
        if not await guard_message(message):
            return
        uid = message.from_user.id
        prefs = await db.ensure_user(uid)
        await db.set_pending_action(uid, None)
        await message.answer(tr(prefs.lang, "welcome"), reply_markup=main_menu_kb(prefs.lang))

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
        await message.answer(
            tr(prefs.lang, "ask_text", max_len=settings.max_text_len),
            reply_markup=cancel_kb(prefs.lang),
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
        await message.answer(
            tr(prefs.lang, "packs_header", count=len(packs)),
            reply_markup=packs_list_kb(prefs.lang, packs),
        )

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
                prefs.lang, prefs.default_fmt, prefs.default_style, prefs.default_color, prefs.default_font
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
        photo = message.photo[-1]
        await db.set_pending_action(uid, f"photo:{photo.file_id}")
        await message.answer(tr(prefs.lang, "photo_menu"), reply_markup=photo_grid_kb(prefs.lang))

    @router.message(F.text & ~F.text.startswith("/"))
    async def on_text(message: Message) -> None:
        if not await guard_message(message):
            return
        uid = message.from_user.id
        prefs = await db.ensure_user(uid)
        pending = await db.get_pending_action(uid)
        raw = (message.text or "").strip()
        if not raw:
            await message.answer(tr(prefs.lang, "text_empty"))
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

        # Normal text input -> new live preview draft
        if len(raw) > settings.max_text_len:
            await message.answer(
                tr(prefs.lang, "text_too_long", max_len=settings.max_text_len),
                reply_markup=cancel_kb(prefs.lang),
            )
            return

        await db.set_pending_action(uid, None)
        lines_mode = 2 if ("\n" in raw or "|" in raw) else 1
        opts = RenderOptions(
            text=raw,
            mode="badge" if len(raw) <= 2 and lines_mode == 1 else "banner",
            style=prefs.default_style,
            color=prefs.default_color,
            font=prefs.default_font,
            fmt=prefs.default_fmt,
            animation=prefs.default_anim,
            lines=lines_mode,
        )
        await db.save_draft(uid, opts)
        await _send_or_update_preview(message, renderer, prefs.lang, opts, edit_existing=False)

    # ---------- Navigation callbacks ----------
    @router.callback_query(F.data.startswith("nav:"))
    async def cb_nav(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        lang = prefs.lang
        action = callback.data.split(":", 1)[1]
        await callback.answer()

        if action == "menu" or action == "cancel":
            await db.set_pending_action(uid, None)
            await _safe_edit_text(callback.message, tr(lang, "welcome"), reply_markup=main_menu_kb(lang))
        elif action == "create":
            await db.set_pending_action(uid, "text")
            await callback.message.answer(
                tr(lang, "ask_text", max_len=settings.max_text_len),
                reply_markup=cancel_kb(lang),
            )
        elif action == "packs":
            packs = await db.list_packs(uid)
            if not packs:
                await _safe_edit_text(callback.message, tr(lang, "packs_empty"), reply_markup=back_menu_kb(lang))
            else:
                await _safe_edit_text(
                    callback.message,
                    tr(lang, "packs_header", count=len(packs)),
                    reply_markup=packs_list_kb(lang, packs),
                )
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
                    lang, prefs.default_fmt, prefs.default_style, prefs.default_color, prefs.default_font
                ),
            )
        elif action == "help":
            await _safe_edit_text(callback.message, tr(lang, "help_text"), reply_markup=back_menu_kb(lang))

    # ---------- Settings callbacks ----------
    @router.callback_query(F.data.startswith("cfg:"))
    async def cb_settings(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        what = callback.data.split(":", 1)[1]

        if what == "lang":
            new_lang = "en" if prefs.lang == "am" else "am"
            await db.update_pref(uid, "lang", new_lang)
        elif what == "fmt":
            await db.update_pref(uid, "default_fmt", "video" if prefs.default_fmt == "static" else "static")
        elif what == "style":
            await db.update_pref(uid, "default_style", _cycle_key(list(STYLES.keys()), prefs.default_style))
        elif what == "color":
            await db.update_pref(uid, "default_color", _cycle_key(list(PALETTES.keys()), prefs.default_color))
        elif what == "font":
            await db.update_pref(uid, "default_font", _cycle_key(list(FONTS.keys()), prefs.default_font))

        prefs = await db.ensure_user(uid)
        await callback.answer()
        await _safe_edit_text(
            callback.message,
            _format_settings_text(prefs.lang, prefs),
            reply_markup=settings_kb(
                prefs.lang, prefs.default_fmt, prefs.default_style, prefs.default_color, prefs.default_font
            ),
        )

    # ---------- Picker menus ----------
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
        elif kind == "anim":
            await _safe_edit_markup(callback.message, tr(lang, "pick_anim"), anim_picker_kb(lang, draft.animation))
        elif kind == "mode":
            await _safe_edit_markup(callback.message, tr(lang, "pick_mode"), mode_picker_kb(lang, draft.mode))
        elif kind == "tiles":
            await _safe_edit_markup(
                callback.message,
                tr(lang, "pick_tiles"),
                tiles_picker_kb(lang, draft.tiles, settings.max_tiles_banner),
            )
        elif kind == "append":
            packs = await db.list_packs(uid)
            await _safe_edit_markup(
                callback.message,
                tr(lang, "pick_append"),
                append_picker_kb(lang, packs, draft.append_pack_name),
            )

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
        d = dict(draft.__dict__)
        if field == "style" and value in STYLES:
            d["style"] = value
        elif field == "color" and value in PALETTES:
            d["color"] = value
        elif field == "font" and value in FONTS:
            d["font"] = value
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
        if what == "fmt":
            d["fmt"] = "video" if draft.fmt == "static" else "static"
        elif what == "lines":
            d["lines"] = 2 if draft.lines == 1 else 1
        elif what == "case":
            d["uppercase"] = not draft.uppercase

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

    @router.callback_query(F.data == "act:lite_info")
    async def cb_lite_info(callback: CallbackQuery) -> None:
        prefs = await db.ensure_user(callback.from_user.id)
        msg = (
            "Static PNG mode ብቻ ነው በዚህ 256MB server ላይ ነቅቶ ያለው (ያለ OOM 24/7 እንዲሰራ)።"
            if prefs.lang == "am"
            else "Static PNG mode is active on this 256MB server for reliable 24/7 uptime."
        )
        await callback.answer(msg, show_alert=True)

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
        count = renderer.estimate_count(draft)
        await _safe_edit_markup(
            callback.message,
            _format_preview_caption(prefs.lang, draft, count, renderer.video_available),
            studio_kb(prefs.lang, draft, renderer.video_available),
        )

    # ---------- Build & Upload Custom Emoji Pack ----------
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
        status_msg = await callback.message.answer(tr(lang, "rendering", done=0, total=est))

        try:
            res = await asyncio.to_thread(renderer.render_pack_assets, draft)
            await status_msg.edit_text(tr(lang, "uploading", done=0, total=res.tile_count))

            async def on_prog(done: int, total: int) -> None:
                try:
                    await status_msg.edit_text(tr(lang, "uploading", done=done, total=total))
                except TelegramBadRequest:
                    pass

            async def on_flood(sec: int) -> None:
                try:
                    await status_msg.edit_text(tr(lang, "flood_wait", sec=sec))
                except TelegramBadRequest:
                    pass

            fmt_label = tr(lang, "fmt_video" if (renderer.video_available and draft.fmt == "video" and not res.needs_repainting) else "fmt_static")
            title_source = draft.pack_title or draft.text
            pack_title = build_pack_title(title_source, settings.watermark_suffix)

            if draft.append_pack_name:
                added, total_count, need_new = await append_tiles_to_pack(
                    bot, uid, draft.append_pack_name, res.tiles, on_progress=on_prog, on_flood=on_flood
                )
                if not need_new:
                    await db.update_pack_count(draft.append_pack_name, total_count)
                    existing = await db.get_pack_by_short_name(uid, draft.append_pack_name)
                    link = f"https://t.me/addemoji/{draft.append_pack_name}"
                    await status_msg.edit_text(
                        tr(
                            lang,
                            "appended_ok",
                            added=added,
                            title=html.escape(existing.title if existing else draft.append_pack_name),
                            count=total_count,
                            link=link,
                        ),
                        reply_markup=pack_done_kb(lang, draft.append_pack_name, existing.id if existing else None),
                        disable_web_page_preview=True,
                    )
                    return
                await status_msg.edit_text(tr(lang, "pack_full_new"))

            short_name, count = await upload_new_emoji_pack(
                bot=bot,
                user_id=uid,
                bot_username=bot_username,
                title=pack_title,
                tiles=res.tiles,
                needs_repainting=res.needs_repainting,
                on_progress=on_prog,
                on_flood=on_flood,
            )
            sticker_fmt = "video" if (renderer.video_available and draft.fmt == "video" and not res.needs_repainting) else "static"
            await db.record_pack(uid, short_name, pack_title, sticker_fmt, count)
            saved = await db.get_pack_by_short_name(uid, short_name)
            link = f"https://t.me/addemoji/{short_name}"
            await status_msg.edit_text(
                tr(
                    lang,
                    "created_ok",
                    title=html.escape(pack_title),
                    count=count,
                    fmt=fmt_label,
                    link=link,
                ),
                reply_markup=pack_done_kb(lang, short_name, saved.id if saved else None),
                disable_web_page_preview=True,
            )
        except Exception as exc:
            logger.exception("Pack build failed for user %d", uid)
            await status_msg.edit_text(
                tr(lang, "error_generic", err=html.escape(str(exc)[:180])),
                reply_markup=back_menu_kb(lang),
            )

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
                    await status_msg.edit_text(tr(lang, "uploading", done=done, total=total))
                except TelegramBadRequest:
                    pass

            async def on_flood(sec: int) -> None:
                try:
                    await status_msg.edit_text(tr(lang, "flood_wait", sec=sec))
                except TelegramBadRequest:
                    pass

            pack_title = build_pack_title(f"Photo Grid {cols}x{rows}", settings.watermark_suffix)
            short_name, count = await upload_new_emoji_pack(
                bot=bot,
                user_id=uid,
                bot_username=bot_username,
                title=pack_title,
                tiles=res.tiles,
                needs_repainting=False,
                on_progress=on_prog,
                on_flood=on_flood,
            )
            await db.record_pack(uid, short_name, pack_title, "static", count)
            saved = await db.get_pack_by_short_name(uid, short_name)
            await status_msg.edit_text(
                tr(
                    lang,
                    "created_ok",
                    title=html.escape(pack_title),
                    count=count,
                    fmt=tr(lang, "fmt_static"),
                    link=f"https://t.me/addemoji/{short_name}",
                ),
                reply_markup=pack_done_kb(lang, short_name, saved.id if saved else None),
                disable_web_page_preview=True,
            )
        except Exception as exc:
            logger.exception("Image split failed for user %d", uid)
            await status_msg.edit_text(
                tr(lang, "error_generic", err=html.escape(str(exc)[:180])),
                reply_markup=back_menu_kb(lang),
            )

    # ---------- Pack management ----------
    @router.callback_query(F.data.startswith("pk:delask:"))
    async def cb_del_ask(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        pack_id = int(callback.data.split(":")[2])
        pack = await db.get_pack_by_id(uid, pack_id)
        if not pack:
            await callback.answer("Not found", show_alert=True)
            return
        await callback.answer()
        await _safe_edit_text(
            callback.message,
            tr(prefs.lang, "pack_delete_confirm", title=html.escape(pack.title)),
            reply_markup=confirm_delete_kb(prefs.lang, pack.id),
        )

    @router.callback_query(F.data.startswith("pk:delok:"))
    async def cb_del_ok(callback: CallbackQuery, bot: Bot) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        pack_id = int(callback.data.split(":")[2])
        pack = await db.delete_pack(uid, pack_id)
        if pack:
            await delete_telegram_pack(bot, pack.short_name)
        await callback.answer(tr(prefs.lang, "pack_deleted"), show_alert=True)
        packs = await db.list_packs(uid)
        if not packs:
            await _safe_edit_text(callback.message, tr(prefs.lang, "packs_empty"), reply_markup=back_menu_kb(prefs.lang))
        else:
            await _safe_edit_text(
                callback.message,
                tr(prefs.lang, "packs_header", count=len(packs)),
                reply_markup=packs_list_kb(prefs.lang, packs),
            )

    return router
