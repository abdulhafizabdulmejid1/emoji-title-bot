from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import html
import io
import json
import logging
import re

from aiogram import Bot, F, Router
from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramNetworkError,
    TelegramServerError,
)
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    ChatMemberUpdated,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputMediaAnimation,
    InputMediaPhoto,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
)

from .config import Settings
from .db import Database, RefundPreWriteError, normalize_channel_username
from .effects import (
    EFFECT_CONFETTI,
    EFFECT_FIRE,
    EFFECT_HEART,
    send_alt_effect,
    send_with_effect,
)
from .i18n import tr
from .image_studio import (
    EMOJI_CHOICES,
    IMG_ANIMS,
    IMG_BORDERS,
    IMG_FILTERS,
    IMG_STYLES,
    ImageDraftOptions,
    build_image_pack_tile,
    ensure_user_image_bytes,
    render_image_preview_media,
    save_user_image_bytes,
)
from .rate_limit import RateLimiter
from .keyboards import (
    anim_picker_kb,
    append_picker_kb,
    back_menu_kb,
    cancel_kb,
    color_picker_kb,
    confirm_delete_kb,
    fmt_picker_kb,
    font_picker_kb,
    image_emoji_picker_kb,
    image_studio_kb,
    invite_kb,
    lang_more_kb,
    lang_picker_kb,
    main_menu_kb,
    match_reply_menu_action,
    merge_picker_kb,
    mode_picker_kb,
    pack_detail_kb,
    pack_done_kb,
    packs_list_kb,
    photo_grid_kb,
    reply_menu_kb,
    settings_kb,
    studio_kb,
    style_picker_kb,
    support_exit_kb,
    templates_kb,
    tiles_picker_kb,
    vip_nano_color_picker_kb,
    vip_nano_detail_kb,
    vip_nano_font_picker_kb,
)
from .support_ai import ADMIN_HANDLE, ask_support_ai, clear_support_history
from .templates import (
    GOLD_COLOR_KEYS,
    GOLD_INVITES,
    GOLD_STYLE_KEYS,
    LEGEND_INVITES,
    TEMPLATE_MAP,
    VIP_INVITES,
    referral_badge,
)
from .loader import get_image_loader_media, get_text_loader_media
from .moderation import is_text_allowed
from .presets import (
    ANIMATIONS,
    FONTS,
    PALETTES,
    STYLES,
    RenderOptions,
    default_font_for_text,
    font_keys_for_text,
    palette_label,
    parse_custom_color,
)
from .renderer import EmojiRenderer, RenderResult
from .telegram_packs import (
    PackRateLimitError,
    append_tiles_to_pack,
    build_custom_emoji_entities,
    build_pack_title,
    delete_telegram_pack,
    fetch_custom_emoji_pack,
    get_add_cooldown_remaining,
    get_create_cooldown_remaining,
    merge_emoji_packs,
    parse_multiple_pack_short_names,
    parse_pack_short_name,
    upload_new_emoji_pack,
)

logger = logging.getLogger(__name__)
_preview_seq: dict[Any, int] = {}
_limiter = RateLimiter(max_users=1000)


def _progress_bar(done: int, total: int, width: int = 8) -> str:
    if total <= 0:
        return "░" * width
    filled = max(0, min(width, int(round((done / total) * width))))
    return "▓" * filled + "░" * (width - filled)


def _fmt_wait_label(seconds: int, lang: str) -> str:
    import math

    sec = max(1, int(seconds))
    if sec < 60:
        return f"{sec} ሰከንድ" if lang == "am" else f"{sec}s"
    mins = math.ceil(sec / 60)
    return f"~{mins} ደቂቃ" if lang == "am" else f"~{mins} min"


def _format_rate_limit_msg(seconds: int, lang: str, retry_cb: str = "") -> tuple[str, InlineKeyboardMarkup]:
    wait_lbl = _fmt_wait_label(seconds, lang)
    if lang == "am":
        action_hint = (
            f"እባክዎ <b>{wait_lbl}</b> ቆይተው ከታች ያለውን <b>እንደገና ሞክር</b> ይንኩ።"
            if retry_cb
            else f"እባክዎ <b>{wait_lbl}</b> ቆይተው በድጋሚ ይሞክሩ።"
        )
        text = (
            f"⏳ <b>በአሁኑ ሰዓት ብዙ ሰው ፓክ እየፈጠረ ነው።</b>\n\n"
            f"{action_hint}\n"
            f"<i>ዲዛይንዎ አልጠፋም — ቦቱ ሳይዘጋ ዝግጁ ሆኖ ይጠብቅዎታል!</i>"
        )
        retry_lbl = "🔄 እንደገና ሞክር"
    else:
        action_hint = (
            f"Please wait <b>{wait_lbl}</b> and tap <b>Retry</b> below."
            if retry_cb
            else f"Please wait <b>{wait_lbl}</b> and try again."
        )
        text = (
            f"⏳ <b>High traffic right now!</b>\n\n"
            f"{action_hint}\n"
            f"<i>Your design is saved — no need to start over!</i>"
        )
        retry_lbl = "🔄 Retry Now"
    rows: list[list[InlineKeyboardButton]] = []
    if retry_cb:
        rows.append([InlineKeyboardButton(text=retry_lbl, callback_data=retry_cb, style="primary")])
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_menu"), callback_data="nav:menu")])
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


def _make_throttled_progress(status_msg: Message, lang: str, key: str, min_interval: float = 2.0):
    import time as _t

    last_ts = [0.0]

    async def _cb(done: int, total: int) -> None:
        now = _t.monotonic()
        if done < total and (now - last_ts[0]) < min_interval:
            return
        last_ts[0] = now
        try:
            await status_msg.edit_text(tr(lang, key, bar=_progress_bar(done, total), done=done, total=total))
        except Exception:
            pass

    return _cb


async def _find_fallback_pack(
    db: Database,
    uid: int,
    *,
    sticker_type: str,
    needs_repainting: bool,
    needed_slots: int,
    preferred_format: str = "",
):
    """Find the user's most recent compatible bot-created pack with room to skip createNewStickerSet."""
    max_cap = 120 if sticker_type == "regular" else 200
    packs = await db.list_packs(uid, limit=30)
    eligible = []
    for p in packs:
        if p.id <= 0:
            continue
        if sticker_type == "regular":
            if p.source != "sticker":
                continue
        else:
            if p.source not in ("created", "merged"):
                continue
            if bool(p.needs_repainting) != bool(needs_repainting):
                continue
        if p.emoji_count + needed_slots <= max_cap:
            eligible.append(p)
    if not eligible:
        return None
    if preferred_format:
        for p in eligible:
            if p.sticker_format == preferred_format:
                return p
    return eligible[0]


def _cycle_key(keys: list[str], current: str) -> str:
    if current not in keys:
        return keys[0]
    return keys[(keys.index(current) + 1) % len(keys)]


def _fmt_display(lang: str, fmt_key: str) -> str:
    return tr(lang, {"tgs": "fmt_tgs", "video": "fmt_video", "static": "fmt_static"}.get(fmt_key, "fmt_tgs"))


def _format_preview_caption(lang: str, opts: RenderOptions, tile_count: int) -> str:
    from .languages import EXTRA_STRINGS

    shown = html.escape(opts.text[:26] + ("…" if len(opts.text) > 26 else ""))
    if opts.template_fx:
        if lang == "am":
            return (
                f"✨ <b>{shown}</b> (ልዩ ዲዛይን)\n"
                "ቃሉን ለመቀየር <b>ጽሁፍ ይላኩ</b> ወይም <b>✏️ ጽሁፍ ቀይር</b> ይንኩ!"
            )
        return (
            f"✨ <b>{shown}</b> (Signature Design)\n"
            "Send any word or tap <b>✏️ Edit Text</b> to customize!"
        )
    if lang == "am":
        return "ለጽሁፍዎ <b>ፊደል፣ ቀለም፣ ቅርጽ እና እንቅስቃሴ</b> ይምረጡ"
    if lang in EXTRA_STRINGS and "preview_prompt" in EXTRA_STRINGS[lang]:
        return EXTRA_STRINGS[lang]["preview_prompt"]
    return "Pick your <b>font, color, shape &amp; motion</b>"


def _format_settings_text(lang: str, prefs) -> str:
    from .languages import lang_label

    st = STYLES.get(prefs.default_style, STYLES["pill"])
    ft = FONTS.get(prefs.default_font, FONTS["impact"])
    an = ANIMATIONS.get(prefs.default_anim, ANIMATIONS["shimmer"])
    return tr(
        lang,
        "settings_text",
        lang_name=lang_label(lang),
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
    uid: int | None = None,
    *,
    caption_override: str | None = None,
    reply_markup_override=None,
) -> Message | None:
    caption = caption_override if caption_override is not None else _format_preview_caption(lang, opts, 1)
    kb = reply_markup_override if reply_markup_override is not None else studio_kb(lang, opts, renderer.video_available)
    if len(_preview_seq) > 1000:
        _preview_seq.clear()
    seq_key = (uid, target_message.message_id) if (uid is not None and edit_existing) else uid
    my_seq = 0
    if seq_key is not None:
        my_seq = _preview_seq.get(seq_key, 0) + 1
        _preview_seq[seq_key] = my_seq

    # Step 1: check edit capability (skip wasted loader upload on fast text-studio taps!)
    can_edit = edit_existing and bool(target_message.photo or target_message.animation or target_message.document)

    # Step 2 (fast!): render silent auto-playing MP4 (or GIF fallback) guarded by render_semaphore (OOM safe!)
    async with _limiter.render_semaphore:
        res: RenderResult = await asyncio.to_thread(renderer.render_preview, opts)
    if seq_key is not None and _preview_seq.get(seq_key) != my_seq:
        return None  # Newer tap arrived — skip stale frame!

    pm = res.preview_media
    filename = pm.filename if pm is not None else ("preview.gif" if res.preview_is_gif else "preview.png")
    media_file = BufferedInputFile(res.preview_bytes, filename=filename)

    if can_edit:
        try:
            media = (
                InputMediaAnimation(
                    media=media_file,
                    caption=caption,
                    width=pm.width if pm else None,
                    height=pm.height if pm else None,
                    duration=pm.duration if pm else None,
                )
                if res.preview_is_gif
                else InputMediaPhoto(media=media_file, caption=caption)
            )
            await target_message.edit_media(media=media, reply_markup=kb)
            return target_message
        except TelegramBadRequest as exc:
            logger.warning("edit_media fallback: %s", exc)
            try:
                await target_message.delete()
            except TelegramBadRequest:
                pass

    if res.preview_is_gif:
        return await target_message.answer_animation(
            media_file,
            caption=caption,
            reply_markup=kb,
            width=pm.width if pm else None,
            height=pm.height if pm else None,
            duration=pm.duration if pm else None,
        )
    return await target_message.answer_photo(media_file, caption=caption, reply_markup=kb)


_img_decode_semaphore = asyncio.Semaphore(1)


def _make_credit_refunder(db: Database, uid: int, is_active):
    """Refund a reserved No-Watermark credit at most once; retry only if failure happened before any write."""
    refund_task: asyncio.Task[None] | None = None
    refunded = False

    async def _refund() -> None:
        nonlocal refund_task, refunded
        if refunded or not is_active():
            return
        if refund_task is None:
            refund_task = asyncio.create_task(db.release_no_wm_credit(uid))
        try:
            await asyncio.shield(refund_task)
        except RefundPreWriteError:
            if refund_task.done():
                refund_task = None
            raise
        refunded = True

    return _refund


async def _report_error(
    status_msg: Message,
    fallback_msg: Message,
    text: str,
    reply_markup=None,
) -> Message | None:
    """Safely deliver an error message even if status_msg was already deleted."""
    try:
        return await status_msg.edit_text(text, reply_markup=reply_markup)
    except Exception:
        try:
            return await fallback_msg.answer(text, reply_markup=reply_markup)
        except Exception:
            return None


async def _run_import_pack(
    message: Message,
    bot: Bot,
    db: Database,
    uid: int,
    lang: str,
    raw_link: str,
    bot_username: str = "",
) -> None:
    if _limiter.check_cooldown("import", uid, 8.0) > 0:
        await message.answer(
            "⏳ ትንሽ ጠብቀው ይሞክሩ!" if lang == "am" else "⏳ Please wait a few seconds before importing another pack."
        )
        return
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
            reply_markup=pack_done_kb(lang, fetched.short_name, fetched.title, saved.id if saved else None, bot_username),
            disable_web_page_preview=True,
        )
    except Exception as exc:
        logger.warning("Import failed for %r: %s", raw_link, exc)
        await _report_error(
            status_msg,
            message,
            tr(lang, "error_generic", err=html.escape(str(exc)[:220])),
            reply_markup=back_menu_kb(lang),
        )


async def _tier_info(
    db: Database, settings: Settings, uid: int
) -> tuple[int, bool, bool, bool, int, str]:
    """Return (invites, is_vip, has_gold, is_legend, no_wm_left, custom_brand)."""
    is_admin = uid in settings.admin_ids
    is_prem = await db.is_premium_user(uid)
    count, _, _ = await db.get_referral_info(uid)
    no_wm_used, custom_brand = await db.get_reward_state(uid)
    has_full = is_admin or is_prem
    is_vip = has_full or (count >= VIP_INVITES)
    has_gold = has_full or (count >= GOLD_INVITES)
    is_legend = has_full or (count >= LEGEND_INVITES)
    no_wm_left = max(0, count - no_wm_used) if count >= GOLD_INVITES else 0
    return count, is_vip, has_gold, is_legend, no_wm_left, custom_brand


async def _build_rewarded_pack_title(
    db: Database,
    settings: Settings,
    bot_username: str,
    uid: int,
    lang: str,
    label: str,
) -> tuple[str, str, bool]:
    """Build pack title, atomically reserving 1 No-Watermark credit once 5+ invites reached.

    Admin-granted Full Premium users (and admins) get unlimited No-Watermark / custom @brand
    without spending referral credits.
    Returns (title, note, credit_reserved). Caller MUST call db.release_no_wm_credit(uid)
    if pack creation definitively fails while credit_reserved is True.
    """
    is_admin = uid in settings.admin_ids
    is_prem = await db.is_premium_user(uid)
    count, _, _, is_legend, _, custom_brand = await _tier_info(db, settings, uid)
    if is_admin or is_prem:
        if custom_brand:
            return build_pack_title(label, f"• {custom_brand}", bot_username, allow_empty=True), "", False
        if is_prem:
            return build_pack_title(label, "", bot_username, allow_empty=True), "", False
        return build_pack_title(label, settings.watermark_suffix, bot_username), "", False
    if count >= GOLD_INVITES:
        reserved, rem = await db.reserve_no_wm_credit(uid, count, GOLD_INVITES)
        if reserved:
            if is_legend and custom_brand:
                title = build_pack_title(label, f"• {custom_brand}", bot_username, allow_empty=True)
                note = (
                    f"\n🚀 የራስዎ ብራንድ ተጨምሯል ({html.escape(custom_brand)}) · ቀሪ: <b>{rem}</b>"
                    if lang == "am"
                    else f"\n🚀 Custom brand applied ({html.escape(custom_brand)}) · Credits left: <b>{rem}</b>"
                )
                return title, note, True
            title = build_pack_title(label, "", bot_username, allow_empty=True)
            note = (
                f"\n✨ <b>No-Watermark</b> ተጠቅመዋል · ቀሪ: <b>{rem}</b>"
                if lang == "am"
                else f"\n✨ <b>No-Watermark</b> credit used · Left: <b>{rem}</b>"
            )
            return title, note, True
    return build_pack_title(label, settings.watermark_suffix, bot_username), "", False


async def _format_invite_card(
    db: Database, settings: Settings, bot_username: str, uid: int, lang: str
) -> tuple[str, str]:
    count, _, _, is_legend, no_wm_left, custom_brand = await _tier_info(db, settings, uid)
    is_prem = await db.is_premium_user(uid)
    invite_url = f"https://t.me/{bot_username}?start=ref_{uid}"
    text = tr(lang, "invite_text", link=invite_url, count=count, badge=referral_badge(count, lang))
    extras: list[str] = []
    if is_prem and uid not in settings.admin_ids:
        extras.append(
            "💎 <b>Full Premium ነቅቷል!</b> — ሁሉም VIP/Gold/Legend + ያልተገደበ No-Watermark"
            if lang == "am"
            else "💎 <b>Full Premium Active!</b> — All VIP/Gold/Legend perks + unlimited No-Watermark"
        )
    if count >= GOLD_INVITES:
        extras.append(
            f"✨ No-Watermark ቀሪ: <b>{no_wm_left}</b> / {count}"
            if lang == "am"
            else f"✨ No-Watermark credits left: <b>{no_wm_left}</b> / {count}"
        )
    if is_legend:
        b_lbl = html.escape(custom_brand) if custom_brand else ("አልተዘጋጀም" if lang == "am" else "not set")
        extras.append(
            f"🚀 ብራንድዎ: <b>{b_lbl}</b> (<code>/brand @channel</code> · <code>/brand off</code>)"
            if lang == "am"
            else f"🚀 Custom brand: <b>{b_lbl}</b> (<code>/brand @channel</code> · <code>/brand off</code>)"
        )
    if extras:
        text += "\n\n" + "\n".join(extras)
    return text, invite_url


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
    if _limiter.check_cooldown("merge", uid, 12.0) > 0:
        await message.answer(
            "⏳ ትንሽ ጠብቀው ይሞክሩ!" if lang == "am" else "⏳ Please wait a few seconds before merging again."
        )
        return
    pre_rem = get_create_cooldown_remaining()
    if pre_rem > 25:
        txt, kb = _format_rate_limit_msg(pre_rem, lang)
        await message.answer(txt, reply_markup=kb)
        return
    status_msg = await message.answer(tr(lang, "confirming"))
    credit_reserved = False
    pack_created = False
    created_short_name = ""
    def _mark_created(name: str) -> None:
        nonlocal pack_created, created_short_name
        pack_created = True
        created_short_name = name
    try:
        import time as _t

        last_prog = [0.0]
        async def on_prog(done: int, total: int, phase: str) -> None:
            now = _t.monotonic()
            if done < total and (now - last_prog[0]) < 2.0:
                return
            last_prog[0] = now
            key = "downloading" if phase == "downloading" else "uploading"
            try:
                await status_msg.edit_text(tr(lang, key, bar=_progress_bar(done, total), done=done, total=total))
            except Exception:
                pass

        async def on_flood(sec: int) -> None:
            try:
                await status_msg.edit_text(tr(lang, "flood_wait", sec=sec))
            except Exception:
                pass

        merge_title, wm_note, credit_reserved = await _build_rewarded_pack_title(
            db, settings, bot_username, uid, lang, title or f"Merged {len(source_names)} Packs"
        )
        report = await merge_emoji_packs(
            bot=bot,
            user_id=uid,
            bot_username=bot_username,
            title=merge_title,
            source_short_names=source_names,
            dedupe=True,
            on_progress=on_prog,
            on_flood=on_flood,
            on_created=_mark_created,
        )
        pack_created = True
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
        if wm_note:
            notes += wm_note.lstrip("\n") + "\n"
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
            reply_markup=pack_done_kb(lang, report.short_name, report.title, saved.id if saved else None, bot_username),
            disable_web_page_preview=True,
        )
    except PackRateLimitError as exc:
        if credit_reserved and not pack_created:
            try:
                await asyncio.shield(db.release_no_wm_credit(uid))
            except Exception:
                pass
        if pack_created and created_short_name:
            saved_cnt = max(50, int(exc.uploaded or 0))
            try:
                await db.record_pack(uid, created_short_name, merge_title, "mixed", saved_cnt, "merged", False, [])
            except Exception:
                pass
            partial_msg = (
                f"✅ <b>ፓኩ በከፊል ተፈጥሯል ({saved_cnt})!</b>\n🔗 https://t.me/addemoji/{created_short_name}\n\n"
                if lang == "am"
                else f"✅ <b>Pack started ({saved_cnt} saved)!</b>\n🔗 https://t.me/addemoji/{created_short_name}\n\n"
            )
            rl_txt, rl_kb = _format_rate_limit_msg(exc.retry_after, lang)
            await _report_error(status_msg, message, partial_msg + rl_txt, reply_markup=rl_kb)
            return
        rl_txt, rl_kb = _format_rate_limit_msg(exc.retry_after, lang)
        await _report_error(status_msg, message, rl_txt, reply_markup=rl_kb)
    except BaseException as exc:
        if credit_reserved and not pack_created:
            try:
                await asyncio.shield(db.release_no_wm_credit(uid))
            except Exception:
                pass
        if not isinstance(exc, Exception):
            raise
        logger.exception("Merge failed for user %d", uid)
        await _report_error(
            status_msg,
            message,
            tr(lang, "error_generic", err=html.escape(str(exc)[:220])),
            reply_markup=back_menu_kb(lang),
        )


def build_router(
    db: Database,
    renderer: EmojiRenderer,
    settings: Settings,
    bot_username: str,
    admin_bot: Bot | None = None,
) -> Router:
    router = Router(name="emoji_title_bot")

    _bg_user_tasks: set[asyncio.Task] = set()

    def _track_username(uid: int, username: str) -> None:
        async def _run() -> None:
            try:
                await db.remember_username(uid, username)
            except Exception:
                pass
        t = asyncio.create_task(_run())
        _bg_user_tasks.add(t)
        t.add_done_callback(_bg_user_tasks.discard)

    _fj_ok_cache: dict[tuple[str, int], float] = {}
    _fj_prompt_ts: dict[int, float] = {}
    _fj_err_log_ts: dict[str, float] = {}
    _fj_admin_alert_ts: dict[str, float] = {}
    _FJ_CACHE_TTL = 15.0

    def _member_is_active(member: object) -> bool:
        raw_status = getattr(member, "status", None)
        status = str(getattr(raw_status, "value", raw_status) or "").strip().lower()
        if status in ("creator", "administrator", "member"):
            return True
        if status == "restricted":
            return bool(getattr(member, "is_member", False))
        return False

    def _notify_fj_misconfig(channel: str, exc: BaseException) -> None:
        import time as _t

        now = _t.monotonic()
        if (now - _fj_err_log_ts.get(channel, 0.0)) >= 300.0:
            _fj_err_log_ts[channel] = now
            logger.error(
                "FORCE-JOIN BLOCKED (fail-closed) for @%s — add @%s as Administrator in @%s! Error: %s",
                channel,
                bot_username,
                channel,
                exc,
            )
        if admin_bot is None or not settings.admin_ids:
            return
        if (now - _fj_admin_alert_ts.get(channel, 0.0)) < 1800.0:
            return
        _fj_admin_alert_ts[channel] = now

        async def _alert() -> None:
            text = (
                f"🚨 <b>Force-Join Admin Required!</b>\n\n"
                f"@{html.escape(bot_username)} cannot verify members in <b>@{html.escape(channel)}</b>.\n"
                f"Error: <code>{html.escape(str(exc)[:180])}</code>\n\n"
                f"<b>Action needed:</b> Add <b>@{html.escape(bot_username)}</b> as an "
                f"<b>Administrator</b> in <b>@{html.escape(channel)}</b> right away.\n"
                f"<i>Access is currently blocked (fail-closed) so nobody can bypass Force-Join.</i>"
            )
            for aid in settings.admin_ids:
                try:
                    await admin_bot.send_message(aid, text)
                except Exception:
                    pass

        t = asyncio.create_task(_alert())
        _bg_user_tasks.add(t)
        t.add_done_callback(_bg_user_tasks.discard)

    async def _check_channel_membership(
        bot: Bot,
        uid: int,
        channel: str,
        *,
        bypass_cache: bool = False,
    ) -> tuple[bool, str | None]:
        """Strictly verify @channel membership (fail-CLOSED on errors)."""
        import time as _t

        if uid in settings.admin_ids:
            return True, None
        clean = normalize_channel_username(channel)
        cache_key = (clean.lower(), uid)
        now = _t.monotonic()
        if not bypass_cache:
            last_ok = _fj_ok_cache.get(cache_key)
            if last_ok is not None and (now - last_ok) < _FJ_CACHE_TTL:
                return True, None
        chat_ref = f"@{clean}"
        last_exc: BaseException | None = None
        for attempt in range(2):
            try:
                member = await bot.get_chat_member(chat_ref, uid)
                if _member_is_active(member):
                    if len(_fj_ok_cache) > 2000:
                        _fj_ok_cache.clear()
                    _fj_ok_cache[cache_key] = _t.monotonic()
                    return True, None
                _fj_ok_cache.pop(cache_key, None)
                return False, "not_member"
            except (TelegramBadRequest, TelegramForbiddenError) as exc:
                _fj_ok_cache.pop(cache_key, None)
                _notify_fj_misconfig(clean, exc)
                return False, "bot_not_admin"
            except (TelegramNetworkError, TelegramServerError, TimeoutError) as exc:
                last_exc = exc
                if attempt == 0:
                    await asyncio.sleep(0.5)
                    continue
            except Exception as exc:
                last_exc = exc
                break
        _fj_ok_cache.pop(cache_key, None)
        logger.error("Force-join check failed (fail-closed) for %s user=%d: %s", chat_ref, uid, last_exc)
        return False, "error"

    async def _is_channel_member(bot: Bot, uid: int, channel: str, *, bypass_cache: bool = False) -> bool:
        ok, _ = await _check_channel_membership(bot, uid, channel, bypass_cache=bypass_cache)
        return ok

    def _fj_alert_text(channel: str, lang: str, reason: str | None) -> str:
        if reason == "bot_not_admin":
            return (
                f"⚠️ ማረጋገጫው ለጊዜው አልተገኘም። @{channel} መቀላቀልዎን ያረጋግጡና ከጥቂት ጊዜ በኋላ እንደገና ይሞክሩ!"
                if lang == "am"
                else f"⚠️ Verification is temporarily unavailable. Make sure you joined @{channel} and try again shortly!"
            )
        if reason == "error":
            return (
                f"⚠️ የኔትወርክ ችግር ተከስቷል። @{channel} መቀላቀልዎን ያረጋግጡና እንደገና ይሞክሩ!"
                if lang == "am"
                else f"⚠️ Temporary connection error. Please make sure you joined @{channel} and tap I Joined again!"
            )
        return (
            f"📢 መጀመሪያ @{channel} ይቀላቀሉ!"
            if lang == "am"
            else f"📢 Please join @{channel} first!"
        )

    def _fj_prompt_parts(channel: str, lang: str, reason: str | None = None) -> tuple[str, InlineKeyboardMarkup]:
        clean = normalize_channel_username(channel)
        url = f"https://t.me/{clean}"
        extra_am = ""
        extra_en = ""
        if reason == "bot_not_admin":
            extra_am = "\n\n<i>⚠️ የአባልነት ማረጋገጫው ለጊዜው አልተገኘም — ከተቀላቀሉ በኋላ ትንሽ ቆይተው ይሞክሩ።</i>"
            extra_en = "\n\n<i>⚠️ Membership verification is temporarily unavailable — please try again shortly after joining.</i>"
        elif reason == "error":
            extra_am = "\n\n<i>⚠️ የግንኙነት ስህተት — እባክዎ ትንሽ ቆይተው «ተቀላቅያለሁ» ይንኩ።</i>"
            extra_en = "\n\n<i>⚠️ Connection hiccup — please tap «I Joined» again in a moment.</i>"
        msg = (
            f"📢 <b>ቦቱን ለመጠቀም መጀመሪያ ቻናላችንን ይቀላቀሉ!</b>\n\n"
            f"አዳዲስ ዲዛይኖችና ዝመናዎችን ለማግኘት <b>@{html.escape(clean)}</b> ን ይቀላቀሉ፣ ከዚያ <b>ተቀላቅያለሁ</b> ይንኩ።"
            f"{extra_am}"
            if lang == "am"
            else f"📢 <b>Please join our channel to use this bot!</b>\n\n"
            f"Join <b>@{html.escape(clean)}</b> first, then tap <b>I Joined</b> below to continue."
            f"{extra_en}"
        )
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text=f"📢 Join @{clean}", url=url, style="primary")],
                [InlineKeyboardButton(text=("✅ ተቀላቅያለሁ" if lang == "am" else "✅ I Joined"), callback_data="fj:check", style="success")],
            ]
        )
        return msg, kb

    async def _send_fj_prompt(
        target_msg: Message | None,
        uid: int,
        channel: str,
        lang: str,
        *,
        reason: str | None = None,
        throttle_sec: float = 0.0,
    ) -> None:
        import time as _t

        if target_msg is None:
            return
        now = _t.monotonic()
        if throttle_sec <= 0.0 or (now - _fj_prompt_ts.get(uid, 0.0)) >= throttle_sec:
            if len(_fj_prompt_ts) > 2000:
                _fj_prompt_ts.clear()
            _fj_prompt_ts[uid] = now
            msg, kb = _fj_prompt_parts(channel, lang, reason=reason)
            try:
                await target_msg.answer(msg, reply_markup=kb, disable_web_page_preview=True)
            except Exception:
                pass

    async def _ensure_joined_channel(
        bot: Bot,
        target_msg: Message | None,
        uid: int,
        lang: str,
        *,
        throttle_sec: float = 0.0,
    ) -> bool:
        bcfg = await db.get_bot_settings()
        if not bcfg["force_join_enabled"]:
            return True
        channel = normalize_channel_username(bcfg["force_join_channel"])
        ok, reason = await _check_channel_membership(bot, uid, channel)
        if ok:
            return True
        await _send_fj_prompt(target_msg, uid, channel, lang, reason=reason, throttle_sec=throttle_sec)
        return False

    async def guard_message(message: Message, *, check_join: bool = True) -> bool:
        if not message.from_user:
            return False
        uid = message.from_user.id
        if not _is_allowed(settings, uid):
            await message.answer(tr(settings.default_lang, "access_denied"))
            return False
        _track_username(uid, message.from_user.username or "")
        if check_join:
            if message.bot is None:
                return False
            prefs = await db.ensure_user(uid)
            if not await _ensure_joined_channel(message.bot, message, uid, prefs.lang):
                return False
        return True

    async def guard_callback(callback: CallbackQuery, *, check_join: bool = True) -> bool:
        if not callback.from_user:
            return False
        uid = callback.from_user.id
        if not _is_allowed(settings, uid):
            await callback.answer(tr(settings.default_lang, "access_denied"), show_alert=True)
            return False
        _track_username(uid, callback.from_user.username or "")
        if check_join:
            if callback.bot is None:
                return False
            bcfg = await db.get_bot_settings()
            if bcfg["force_join_enabled"]:
                channel = normalize_channel_username(bcfg["force_join_channel"])
                ok, reason = await _check_channel_membership(callback.bot, uid, channel)
                if not ok:
                    prefs = await db.ensure_user(uid)
                    try:
                        await callback.answer(_fj_alert_text(channel, prefs.lang, reason), show_alert=True)
                    except Exception:
                        pass
                    target = callback.message if isinstance(callback.message, Message) else None
                    await _send_fj_prompt(target, uid, channel, prefs.lang, reason=reason, throttle_sec=8.0)
                    return False
        return True

    @router.chat_member()
    async def on_channel_member_update(event: ChatMemberUpdated) -> None:
        """Immediately evict force-join cache when a user leaves or is banned from the channel."""
        import time as _t

        chat_un = (getattr(event.chat, "username", None) or "").strip().lower()
        if not chat_un:
            return
        bcfg = await db.get_bot_settings()
        target_un = normalize_channel_username(bcfg["force_join_channel"]).lower()
        if chat_un != target_un:
            return
        member_user = getattr(event.new_chat_member, "user", None)
        if not member_user:
            return
        key = (target_un, member_user.id)
        if _member_is_active(event.new_chat_member):
            if len(_fj_ok_cache) > 2000:
                _fj_ok_cache.clear()
            _fj_ok_cache[key] = _t.monotonic()
        else:
            _fj_ok_cache.pop(key, None)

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
    async def cmd_start(message: Message, bot: Bot) -> None:
        if not await guard_message(message, check_join=False):
            return
        from .languages import LANG_PICKER_HEADER, detect_telegram_lang

        uid = message.from_user.id
        prefs = await db.ensure_user(uid)
        raw_tg_lang = getattr(message.from_user, "language_code", None)
        detected = detect_telegram_lang(raw_tg_lang) or ""
        if raw_tg_lang:
            asyncio.create_task(db.remember_tg_lang(uid, raw_tg_lang))
        start_parts = (message.text or "").split(maxsplit=1)
        payload = start_parts[1].strip() if len(start_parts) > 1 else ""

        # Handle Referral deep-link FIRST so invite rewards aren't lost before Force-Join
        if payload.lower().startswith("ref_"):
            raw_ref = payload[4:].strip()
            if raw_ref.isdigit():
                ref_id = int(raw_ref)
                try:
                    is_new, ref_cnt = await db.record_referral(uid, ref_id)
                    if is_new:
                        ref_prefs = await db.ensure_user(ref_id)
                        badge = referral_badge(ref_cnt, ref_prefs.lang)
                        if ref_cnt == VIP_INVITES:
                            bonus = tr(ref_prefs.lang, "ref_vip_unlocked")
                        elif ref_cnt == GOLD_INVITES:
                            bonus = tr(ref_prefs.lang, "ref_gold_unlocked")
                        elif ref_cnt == LEGEND_INVITES:
                            bonus = tr(ref_prefs.lang, "ref_legend_unlocked")
                        else:
                            bonus = ""
                        note = tr(ref_prefs.lang, "ref_joined", count=ref_cnt, badge=badge, bonus=bonus)
                        try:
                            await bot.send_message(ref_id, note)
                        except Exception:
                            pass
                except Exception as exc:
                    logger.debug("Referral record skipped: %s", exc)

        await db.set_pending_action(uid, None)
        # Require BOTH new AND previously-started users to join the channel!
        if not await _ensure_joined_channel(bot, message, uid, prefs.lang):
            return

        if payload.lower() == "create":
            await db.set_pending_action(uid, "text")
            await send_with_effect(
                message,
                tr(prefs.lang, "ask_text", max_len=settings.max_text_len),
                effect_id=EFFECT_CONFETTI,
                reply_markup=cancel_kb(prefs.lang),
            )
            return
        await send_with_effect(
            message,
            LANG_PICKER_HEADER,
            effect_id=EFFECT_HEART,
            reply_markup=lang_picker_kb(prefs.lang, detected=detected),
        )

    @router.callback_query(F.data.startswith("lang:"))
    async def cb_lang(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        from .languages import ALL_LANGS, EXTRA_STRINGS, LANG_PICKER_HEADER, lang_label

        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        parts = callback.data.split(":")
        action = parts[1] if len(parts) > 1 else ""

        if action == "more":
            await callback.answer()
            await _safe_edit_text(callback.message, LANG_PICKER_HEADER, reply_markup=lang_more_kb(prefs.lang))
            return

        if action == "back":
            await callback.answer()
            await _safe_edit_text(callback.message, LANG_PICKER_HEADER, reply_markup=lang_picker_kb(prefs.lang))
            return

        if action == "set" and len(parts) > 2:
            code = parts[2]
            if code not in ALL_LANGS:
                await callback.answer("Unknown language", show_alert=True)
                return
            await db.update_pref(uid, "lang", code)
            await callback.answer()
            if code == "am":
                welcome = (
                    f"👋 ሰላም! እንኳን ወደ <b>@{bot_username}</b> በደህና መጡ።\n"
                    "ማንኛውንም ጽሁፍ ወደ ቆንጆ የሚንቀሳቀስ ኢሞጂ፣ ፎቶዎንም ወደ ስቲከር እቀይርልዎታለሁ። "
                    "ጽሁፍ ወይም ፎቶ ብቻ ይላኩ — ወዲያውኑ አዘጋጅልዎታለሁ!"
                )
            elif code in EXTRA_STRINGS and "welcome_short" in EXTRA_STRINGS[code]:
                welcome = EXTRA_STRINGS[code]["welcome_short"].format(bot=bot_username)
            else:
                welcome = (
                    f"👋 Hello! I'm <b>@{bot_username}</b>. "
                    "I convert any text into beautiful animated custom emoji, and photos into pro stickers — free & unlimited! "
                    "Just send me text or an image to start."
                )
            try:
                await callback.message.delete()
            except Exception:
                try:
                    await callback.message.edit_reply_markup(reply_markup=None)
                except Exception:
                    pass
            await send_with_effect(
                callback.message,
                welcome,
                effect_id=EFFECT_CONFETTI,
                reply_markup=reply_menu_kb(code),
            )

    @router.message(Command("templates", "tpl"))
    async def cmd_templates(message: Message) -> None:
        if not await guard_message(message):
            return
        uid = message.from_user.id
        prefs = await db.ensure_user(uid)
        _, is_vip, _, _, _, _ = await _tier_info(db, settings, uid)
        bcfg = await db.get_bot_settings()
        await send_alt_effect(
            message,
            tr(prefs.lang, "templates_title"),
            reply_markup=templates_kb(prefs.lang, is_vip=is_vip, stars_price=int(bcfg["stars_price"])),
        )

    async def _send_stars_invoice(target_msg: Message, uid: int, lang: str) -> None:
        bcfg = await db.get_bot_settings()
        price = int(bcfg["stars_price"])
        title = "TEXT 2 EMOJI PRO"
        desc = (
            "ሁሉንም VIP Templates፣ Gold Shapes/Colors፣ ያልተገደበ No-Watermark እና /brand @channel ይክፈቱ!"
            if lang == "am"
            else "Unlock ALL VIP Templates, Gold Shapes & Colors, unlimited No-Watermark & custom /brand @channel!"
        )
        await target_msg.answer_invoice(
            title=title,
            description=desc,
            payload=f"pro_stars:{uid}:{price}",
            provider_token="",
            currency="XTR",
            prices=[LabeledPrice(label="Full PRO Access", amount=price)],
        )

    @router.callback_query(F.data == "fj:check")
    async def cb_fj_check(callback: CallbackQuery, bot: Bot) -> None:
        if not await guard_callback(callback, check_join=False):
            return
        from .languages import LANG_PICKER_HEADER, detect_telegram_lang

        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        _fj_prompt_ts.pop(uid, None)
        bcfg = await db.get_bot_settings()
        channel = normalize_channel_username(bcfg["force_join_channel"])
        _fj_ok_cache.pop((channel.lower(), uid), None)
        ok, reason = (True, None) if not bcfg["force_join_enabled"] else await _check_channel_membership(
            bot, uid, channel, bypass_cache=True
        )
        if ok:
            await callback.answer(
                "✅ ተረጋግጧል! አሁን ቦቱን መጠቀም ይችላሉ!"
                if prefs.lang == "am"
                else "✅ Verified! You can use the bot now.",
                show_alert=True,
            )
            target = callback.message if isinstance(callback.message, Message) else None
            if target is not None:
                try:
                    await target.delete()
                except TelegramBadRequest:
                    pass
                detected = detect_telegram_lang(getattr(callback.from_user, "language_code", None)) or ""
                await send_with_effect(
                    target,
                    LANG_PICKER_HEADER,
                    effect_id=EFFECT_HEART,
                    reply_markup=lang_picker_kb(prefs.lang, detected=detected),
                )
        else:
            await callback.answer(
                _fj_alert_text(channel, prefs.lang, reason),
                show_alert=True,
            )

    @router.message(Command("premium", "buy", "pro"))
    async def cmd_buy_pro(message: Message) -> None:
        if not await guard_message(message):
            return
        uid = message.from_user.id
        prefs = await db.ensure_user(uid)
        if await db.is_premium_user(uid):
            await message.answer(
                "💎 <b>Full PRO ቀድሞ ነቅቷል!</b>" if prefs.lang == "am" else "💎 <b>Full PRO is already active on your account!</b>"
            )
            return
        await _send_stars_invoice(message, uid, prefs.lang)

    @router.callback_query(F.data == "stars:buy")
    async def cb_stars_buy(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        if await db.is_premium_user(uid):
            await callback.answer("💎 Full PRO is already active!", show_alert=True)
            return
        await callback.answer("⭐")
        await _send_stars_invoice(callback.message, uid, prefs.lang)

    @router.pre_checkout_query()
    async def on_pre_checkout(query: PreCheckoutQuery) -> None:
        payload = str(query.invoice_payload or "")
        if payload.startswith("pro_stars:") and query.currency == "XTR":
            await query.answer(ok=True)
        else:
            await query.answer(ok=False, error_message="Invalid payment request.")

    @router.message(F.successful_payment)
    async def on_successful_payment(message: Message) -> None:
        if not message.from_user or not message.successful_payment:
            return
        sp = message.successful_payment
        if sp.currency != "XTR" or not str(sp.invoice_payload or "").startswith("pro_stars:"):
            return
        uid = message.from_user.id
        prefs = await db.ensure_user(uid)
        # Grant Full PRO BEFORE recording the payment so a transient failure never leaves a paid user un-upgraded.
        ok_prem, _, _ = await db.grant_premium(str(uid), granted_by=0)
        if not ok_prem:
            logger.error("Stars payment %s: grant_premium failed for user %d", sp.telegram_payment_charge_id, uid)
            await message.answer("⚠️ Payment received! Please contact support so we can activate your PRO immediately.")
            return
        is_new = await db.record_stars_payment(uid, sp.telegram_payment_charge_id, sp.total_amount)
        if not is_new:
            return
        un = (message.from_user.username or "").strip()
        if un:
            await db.remember_username(uid, un)
        congrats = (
            f"🎉 <b>እንኳን ደስ አለዎት! Full PRO ነቅቷል!</b>\n\n"
            f"⭐ የተከፈለ: <b>{sp.total_amount} Stars</b>\n"
            f"✨ ሁሉም VIP Templates፣ Gold Shapes/Colors፣ ያልተገደበ No-Watermark እና <code>/brand @channel</code> አሁን ተከፍተዋል!"
            if prefs.lang == "am"
            else f"🎉 <b>Welcome to Full PRO!</b>\n\n"
            f"⭐ Paid: <b>{sp.total_amount} Stars</b>\n"
            f"✨ ALL VIP Templates, Gold Shapes &amp; Colors, unlimited No-Watermark &amp; <code>/brand @channel</code> are now unlocked!"
        )
        await send_with_effect(message, congrats, effect_id=EFFECT_CONFETTI)

    @router.callback_query(F.data == "nav:templates")
    async def cb_nav_templates(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        _, is_vip, _, _, _, _ = await _tier_info(db, settings, uid)
        bcfg = await db.get_bot_settings()
        await callback.answer()
        await send_alt_effect(
            callback.message,
            tr(prefs.lang, "templates_title"),
            reply_markup=templates_kb(prefs.lang, is_vip=is_vip, stars_price=int(bcfg["stars_price"])),
        )

    @router.message(Command("redeem", "code"))
    async def cmd_redeem(message: Message) -> None:
        if not await guard_message(message):
            return
        uid = message.from_user.id
        prefs = await db.ensure_user(uid)
        wait_r = _limiter.check_cooldown("redeem", uid, 10.0)
        if wait_r > 0:
            await message.answer(
                f"⏳ እባክዎ {wait_r:.0f} ሰከንድ ቆይተው ይሞክሩ።"
                if prefs.lang == "am"
                else f"⏳ Please wait {wait_r:.0f}s before trying another code."
            )
            return
        parts = (message.text or "").strip().split(maxsplit=1)
        if len(parts) < 2 or not parts[1].strip():
            await message.answer(
                "🎁 አጠቃቀም: <code>/redeem CODE</code>"
                if prefs.lang == "am"
                else "🎁 Usage: <code>/redeem CODE</code>"
            )
            return
        code = parts[1].strip().upper()
        ok, status = await db.redeem_promo_code(code, uid)
        if ok:
            msg = (
                f"🎉 <b>እንኳን ደስ አለዎት! ኮድ <code>{html.escape(code)}</code> ተቀባይነት አግኝቷል!</b>\n\n"
                "💎 <b>Full PRO</b> አሁን ተከፍቶልዎታል (VIP Templates፣ Gold Shapes/Colors፣ ያልተገደበ No-Watermark እና <code>/brand @channel</code>)!"
                if prefs.lang == "am"
                else f"🎉 <b>Code <code>{html.escape(code)}</code> redeemed!</b>\n\n"
                "💎 <b>Full PRO</b> is now unlocked (VIP Templates, Gold Shapes &amp; Colors, unlimited No-Watermark &amp; <code>/brand @channel</code>)!"
            )
            await send_with_effect(message, msg, effect_id=EFFECT_CONFETTI)
            return
        errs = {
            "not_found": ("⚠️ ይህ ኮድ አልተገኘም።" if prefs.lang == "am" else "⚠️ Code not found."),
            "already_used": ("ℹ️ ይህን ኮድ ቀድሞ ተጠቅመዋል።" if prefs.lang == "am" else "ℹ️ You already redeemed this code."),
            "exhausted": ("⏳ ይህ ኮድ አልቋል (ሁሉም ሰው ተጠቅሞታል)።" if prefs.lang == "am" else "⏳ This code has reached its limit."),
        }
        await message.answer(errs.get(status, "⚠️ Invalid code."))

    @router.callback_query(F.data == "fav:save")
    async def cb_fav_save(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        draft = await db.get_draft(uid, msg_id=callback.message.message_id)
        if not draft:
            await callback.answer(tr(prefs.lang, "no_active_draft"), show_alert=True)
            return
        _, _, has_gold, _, _, _ = await _tier_info(db, settings, uid)
        fav_payload = dict(draft.__dict__)
        if not has_gold:
            if fav_payload.get("style") in GOLD_STYLE_KEYS:
                fav_payload["style"] = "pill"
            if fav_payload.get("color") in GOLD_COLOR_KEYS:
                fav_payload["color"] = "diamond"
        await db.save_favorite_style(uid, fav_payload)
        await callback.answer(
            "⭐ ተቀምጧል! ቀጣይ የሚልኩት ጽሁፍ በዚህ ዲዛይን ይወጣል።"
            if prefs.lang == "am"
            else "⭐ Saved! Your next texts will automatically use this style.",
            show_alert=True,
        )

    async def _migrate_pending_msg(uid: int, old_mid: int, new_mid: int) -> None:
        if old_mid == new_mid:
            return
        cur_p = await db.get_pending_action(uid)
        if not cur_p:
            return
        for prefix in ("edit_text", "hex", "title"):
            if cur_p == f"{prefix}:{old_mid}":
                await db.replace_pending_action_if_eq(uid, cur_p, f"{prefix}:{new_mid}")
                return

    @router.callback_query(F.data == "fav:reset")
    async def cb_fav_reset(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        mid = callback.message.message_id
        draft = await db.get_draft(uid, msg_id=mid)
        if not draft:
            await callback.answer(tr(prefs.lang, "no_active_draft"), show_alert=True)
            return
        updated = RenderOptions(
            text=draft.text,
            mode="banner",
            style="pill",
            color="blue",
            font=default_font_for_text(draft.text, "bold"),
            fmt="tgs",
            animation="shimmer",
            lines=1,
            template_fx="",
        )
        await db.save_draft(uid, updated, sync=True, msg_id=mid)
        await callback.answer("🔄 Reset!")
        sent = await _send_or_update_preview(callback.message, renderer, prefs.lang, updated, edit_existing=True, uid=uid)
        if sent and sent.message_id != mid:
            db.bind_draft_mem(uid, sent.message_id, updated)
            await db.save_draft(uid, updated, msg_id=sent.message_id)
            await _migrate_pending_msg(uid, mid, sent.message_id)

    @router.callback_query(F.data.startswith("tpl:"))
    async def cb_template_pick(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        key = callback.data.split(":", 1)[1]
        tpl = TEMPLATE_MAP.get(key)
        if not tpl:
            await callback.answer("Template not found", show_alert=True)
            return
        from .templates import is_seasonal_unlocked

        _, is_vip, _, _, _, _ = await _tier_info(db, settings, uid)
        if tpl.vip_only and not is_vip and not is_seasonal_unlocked(tpl.seasonal):
            msg = (
                f"🔒 {VIP_INVITES} ጓደኞችን ይጋብዙና ሁሉንም ልዩ የ VIP ዲዛይኖች ይክፈቱ! (/invite)"
                if prefs.lang == "am"
                else f"🔒 Invite {VIP_INVITES} friends to unlock all exclusive VIP templates! (/invite)"
            )
            await callback.answer(msg, show_alert=True)
            return
        await callback.answer(f"{tpl.emoji} {tpl.label_for(prefs.lang)}")
        opts = tpl.to_options(prefs.lang)
        # Send preview first so we bind THIS exact message_id -> opts (never overwritten by other templates!)
        sent = await _send_or_update_preview(callback.message, renderer, prefs.lang, opts, edit_existing=False)
        mid = sent.message_id if sent else None
        db.bind_draft_mem(uid, mid, opts)
        try:
            await db.save_draft(uid, opts, sync=True, msg_id=mid)
        except Exception as exc:
            logger.warning("Failed to save template draft for %d: %s", uid, exc)
            await callback.message.answer(tr(prefs.lang, "error_generic", err="Could not save draft — please try again."))
            return
        # Keep edit_text bound to THIS exact template message!
        await db.set_pending_action(uid, f"edit_text:{mid}" if mid is not None else "edit_text")

    # ---------- Unified 3D Templates (Free + Premium VIP) ----------
    @router.callback_query(F.data == "noop")
    async def cb_noop(callback: CallbackQuery) -> None:
        await callback.answer()

    @router.callback_query(F.data.startswith("tplview:"))
    async def cb_templates_view(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        mode = callback.data.split(":", 1)[1]
        show_prem = mode == "prem"
        _, is_vip, _, _, _, _ = await _tier_info(db, settings, uid)
        bcfg = await db.get_bot_settings()
        await callback.answer()
        if show_prem:
            txt = (
                "👑 <b>ፕሪሚየም ቴምፕሌቶች</b>\n"
                "ማንኛውንም የVIP ቴምፕሌት ይንኩ — ፓክ ይፍጠሩ ወይም <b>✏️ ጽሁፍ ቀይር</b> ብለው ያስተካክሉ!"
                if (prefs.lang == "am" and is_vip)
                else "👑 <b>ፕሪሚየም ቴምፕሌቶች</b>\n"
                f"ለመክፈት {VIP_INVITES} ጓደኞችን ይጋብዙ ወይም ⭐ PRO (Stars) ይጠቀሙ!"
                if prefs.lang == "am"
                else "👑 <b>Premium Templates</b>\n"
                "Tap any VIP template to build it or hit <b>✏️ Edit Text</b> to customize!"
                if is_vip
                else "👑 <b>Premium Templates</b>\n"
                f"Invite {VIP_INVITES} friends or unlock ⭐ PRO (Stars) to use these exclusive designs!"
            )
        else:
            txt = (
                "⚡ <b>ነፃ ቴምፕሌቶች</b>\n"
                "ማንኛውንም ቴምፕሌት ይንኩ — በ1 ንኪ ፓክ ይፍጠሩ ወይም <b>✏️ ጽሁፍ ቀይር</b> ብለው ያስተካክሉ!"
                if prefs.lang == "am"
                else "⚡ <b>Free Templates</b>\n"
                "Tap any template to build it instantly or hit <b>✏️ Edit Text</b> to customize!"
            )
        await _safe_edit_markup(
            callback.message,
            txt,
            templates_kb(
                prefs.lang,
                is_vip=is_vip,
                stars_price=int(bcfg["stars_price"]),
                show_premium=show_prem,
            ),
        )

    @router.callback_query(F.data.startswith("tplpg:"))
    async def cb_templates_page(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        _, is_vip, _, _, _, _ = await _tier_info(db, settings, uid)
        bcfg = await db.get_bot_settings()
        await callback.answer()
        txt = (
            "⚡ <b>ነፃ ቴምፕሌቶች</b>\n"
            "ማንኛውንም ቴምፕሌት ይንኩ — በ1 ንኪ ፓክ ይፍጠሩ ወይም <b>✏️ ጽሁፍ ቀይር</b> ብለው ያስተካክሉ!"
            if prefs.lang == "am"
            else "⚡ <b>Free Templates</b>\n"
            "Tap any template to build it instantly or hit <b>✏️ Edit Text</b> to customize!"
        )
        await _safe_edit_markup(
            callback.message,
            txt,
            templates_kb(prefs.lang, is_vip=is_vip, stars_price=int(bcfg["stars_price"]), show_premium=False),
        )

    async def _vip_nano_caption(lang: str, meta, draft: RenderOptions) -> str:
        shown = html.escape(draft.text[:28] + ("…" if len(draft.text) > 28 else ""))
        if lang == "am":
            return (
                f"💎 <b>{meta.emoji} {shown} 👑</b>\n"
                "ፊደል፣ ቀለም፣ ቅርጽ እና ጽሁፍ ይቀይሩ — ወይም <b>⚡ አኒሜትድ ስቱዲዮ</b> ይክፈቱ!"
            )
        return (
            f"💎 <b>{meta.emoji} {shown} 👑</b>\n"
            "Change <b>font, color, case, tilt, lines &amp; tiles</b> — or open <b>⚡ Animated Studio</b>!"
        )

    _nb_locks: dict[tuple[int, int], asyncio.Lock] = {}
    _nb_lock_refs: dict[tuple[int, int], int] = {}
    _nb_seq: dict[tuple[int, int], int] = {}

    @asynccontextmanager
    async def _nb_lock_for(uid: int, mid: int):
        key = (uid, mid)
        lock = _nb_locks.get(key)
        if lock is None:
            if len(_nb_locks) > 1000:
                stale = [k for k in list(_nb_locks) if _nb_lock_refs.get(k, 0) == 0]
                for k in stale:
                    _nb_locks.pop(k, None)
                    _nb_lock_refs.pop(k, None)
                    _nb_seq.pop(k, None)
            lock = asyncio.Lock()
            _nb_locks[key] = lock
        _nb_lock_refs[key] = _nb_lock_refs.get(key, 0) + 1
        try:
            async with lock:
                yield
        finally:
            rem = _nb_lock_refs.get(key, 1) - 1
            if rem <= 0:
                _nb_lock_refs.pop(key, None)
                if len(_nb_locks) > 1000:
                    _nb_locks.pop(key, None)
                    _nb_seq.pop(key, None)
            else:
                _nb_lock_refs[key] = rem

    def _next_nb_seq(uid: int, mid: int) -> int:
        key = (uid, mid)
        if len(_nb_seq) > 1000:
            stale = [k for k in list(_nb_seq) if k != key and _nb_lock_refs.get(k, 0) == 0]
            for k in stale:
                _nb_seq.pop(k, None)
        nxt = _nb_seq.get(key, 0) + 1
        _nb_seq[key] = nxt
        return nxt

    async def _update_vip_nano_card(
        callback: CallbackQuery,
        uid: int,
        lang: str,
        meta,
        draft: RenderOptions,
        reply_markup=None,
        caption_override: str | None = None,
        *,
        expected_seq: int | None = None,
    ) -> None:
        from .vip_nano_badges import render_vip_nano_preview

        mid = callback.message.message_id
        seq_key = (uid, mid)
        my_seq = expected_seq if expected_seq is not None else _next_nb_seq(uid, mid)
        async with _limiter.render_semaphore:
            prev = await asyncio.to_thread(render_vip_nano_preview, meta.key, draft.text, renderer.fonts, draft=draft)
        if _nb_seq.get(seq_key) != my_seq:
            return
        cap = caption_override if caption_override is not None else await _vip_nano_caption(lang, meta, draft)
        if _nb_seq.get(seq_key) != my_seq:
            return
        kb = reply_markup if reply_markup is not None else vip_nano_detail_kb(lang, meta.key, draft=draft)
        try:
            await callback.message.edit_media(
                InputMediaPhoto(media=BufferedInputFile(prev, filename=f"vipnb_{meta.key}.png"), caption=cap),
                reply_markup=kb,
            )
        except TelegramBadRequest as exc:
            if "not modified" not in str(exc).lower():
                if _nb_seq.get(seq_key) != my_seq:
                    return
                sent = await callback.message.answer_photo(
                    BufferedInputFile(prev, filename=f"vipnb_{meta.key}.png"),
                    caption=cap,
                    reply_markup=kb,
                )
                if sent:
                    db.bind_draft_mem(uid, sent.message_id, draft)
                    await db.save_draft(uid, draft, msg_id=sent.message_id)
        else:
            if _nb_seq.get(seq_key) == my_seq:
                db.bind_draft_mem(uid, mid, draft)

    @router.callback_query(F.data.startswith("nb:pick:"))
    async def cb_vip_nano_pick(callback: CallbackQuery) -> None:
        from .vip_nano_badges import VIP_NANO_MAP, default_vip_nano_draft, render_vip_nano_preview

        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        key = callback.data.split(":", 2)[2]
        meta = VIP_NANO_MAP.get(key)
        if not meta:
            await callback.answer("Not found", show_alert=True)
            return
        _, is_vip, _, _, _, _ = await _tier_info(db, settings, uid)
        if not is_vip:
            await callback.answer(
                f"🔒 {VIP_INVITES} ጓደኞችን ይጋብዙ ወይም ⭐ PRO (Stars) ይክፈቱ!"
                if prefs.lang == "am"
                else f"🔒 Invite {VIP_INVITES} friends or unlock ⭐ PRO (Stars) for these luxury 3D VIP badges!",
                show_alert=True,
            )
            return
        lbl = meta.label_am if prefs.lang == "am" else meta.label_en
        draft = default_vip_nano_draft(meta, lbl)
        await callback.answer(f"{meta.emoji} {lbl}")
        async with _limiter.render_semaphore:
            prev = await asyncio.to_thread(render_vip_nano_preview, meta.key, draft.text, renderer.fonts, draft=draft)
        cap = await _vip_nano_caption(prefs.lang, meta, draft)
        sent = await callback.message.answer_photo(
            BufferedInputFile(prev, filename=f"vipnb_{meta.key}.png"),
            caption=cap,
            reply_markup=vip_nano_detail_kb(prefs.lang, meta.key, draft=draft),
        )
        new_mid = sent.message_id if sent else None
        db.bind_draft_mem(uid, new_mid, draft)
        await db.save_draft(uid, draft, sync=True, msg_id=new_mid)

    @router.callback_query(F.data.startswith("nb:edit:"))
    async def cb_vip_nano_edit(callback: CallbackQuery) -> None:
        from .vip_nano_badges import VIP_NANO_MAP

        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        key = callback.data.split(":", 2)[2]
        meta = VIP_NANO_MAP.get(key)
        if not meta:
            await callback.answer("Not found", show_alert=True)
            return
        _, is_vip, _, _, _, _ = await _tier_info(db, settings, uid)
        if not is_vip:
            await callback.answer(
                f"🔒 {VIP_INVITES} ጓደኞችን ይጋብዙ ወይም ⭐ PRO (Stars) ይክፈቱ!"
                if prefs.lang == "am"
                else f"🔒 Invite {VIP_INVITES} friends or unlock ⭐ PRO (Stars)!",
                show_alert=True,
            )
            return
        await callback.answer("✏️")
        mid = callback.message.message_id if callback.message else None
        await db.set_pending_action(uid, f"nb_text:{meta.key}:{mid}" if mid is not None else f"nb_text:{meta.key}")
        lbl = meta.label_am if prefs.lang == "am" else meta.label_en
        await callback.message.answer(
            f"✏️ <b>{meta.emoji} {html.escape(lbl)}</b> — የራስዎን ጽሁፍ ይላኩ!\n"
            "የመረጡት ፊደልና ቀለም ተጠብቆ በ3D ዲዛይኑ ውስጥ ይቀመጣል (አማርኛ / English / العربية)።"
            if prefs.lang == "am"
            else f"✏️ <b>{meta.emoji} {html.escape(lbl)}</b> — send your text!\n"
            "Your chosen font, color &amp; style will be preserved (English / Amharic / Arabic / etc.).",
            reply_markup=cancel_kb(prefs.lang),
        )

    @router.callback_query(F.data.startswith("nbstep:"))
    async def cb_vip_nano_step(callback: CallbackQuery) -> None:
        from .vip_nano_badges import NB_COLOR_KEYS, VIP_NANO_MAP

        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        mid = callback.message.message_id
        draft = await db.get_draft(uid, msg_id=mid)
        if not draft or not draft.vip_nb_key:
            await callback.answer(tr(prefs.lang, "no_active_draft"), show_alert=True)
            return
        meta = VIP_NANO_MAP.get(draft.vip_nb_key)
        if not meta:
            await callback.answer("Not found", show_alert=True)
            return
        _, is_vip, _, _, _, _ = await _tier_info(db, settings, uid)
        if not is_vip:
            await callback.answer(f"🔒 Invite {VIP_INVITES} friends or unlock ⭐ PRO (Stars)!", show_alert=True)
            return
        if _limiter.check_cooldown("nb_step", uid, 0.40) > 0:
            await callback.answer("⏳")
            return
        _, field, direction = callback.data.split(":", 2)
        delta = 1 if direction == "next" else -1
        await callback.answer()
        async with _nb_lock_for(uid, mid):
            cur = await db.get_draft(uid, msg_id=mid)
            if not cur or cur.vip_nb_key != meta.key:
                return
            d = dict(cur.__dict__)
            if field == "font":
                f_keys = font_keys_for_text(cur.text)
                idx = f_keys.index(cur.font) if cur.font in f_keys else 0
                d["font"] = f_keys[(idx + delta) % len(f_keys)]
            elif field == "color":
                idx = NB_COLOR_KEYS.index(cur.color) if cur.color in NB_COLOR_KEYS else 0
                d["color"] = NB_COLOR_KEYS[(idx + delta) % len(NB_COLOR_KEYS)]
            updated = RenderOptions(**d)
            seq = _next_nb_seq(uid, mid)
            await db.save_draft(uid, updated, msg_id=mid)
            await _update_vip_nano_card(callback, uid, prefs.lang, meta, updated, expected_seq=seq)

    @router.callback_query(F.data.startswith("nbpick:"))
    async def cb_vip_nano_picker(callback: CallbackQuery) -> None:
        from .vip_nano_badges import VIP_NANO_MAP

        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        mid = callback.message.message_id
        draft = await db.get_draft(uid, msg_id=mid)
        if not draft or not draft.vip_nb_key:
            await callback.answer(tr(prefs.lang, "no_active_draft"), show_alert=True)
            return
        meta = VIP_NANO_MAP.get(draft.vip_nb_key)
        if not meta:
            await callback.answer("Not found", show_alert=True)
            return
        _, is_vip, _, _, _, _ = await _tier_info(db, settings, uid)
        if not is_vip:
            await callback.answer(f"🔒 Invite {VIP_INVITES} friends or unlock ⭐ PRO (Stars)!", show_alert=True)
            return
        kind = callback.data.split(":", 1)[1]
        await callback.answer()
        if kind == "font":
            await _safe_edit_markup(callback.message, tr(prefs.lang, "pick_font"), vip_nano_font_picker_kb(prefs.lang, meta.key, draft.font, draft.text))
        elif kind == "color":
            await _safe_edit_markup(callback.message, tr(prefs.lang, "pick_color"), vip_nano_color_picker_kb(prefs.lang, meta.key, draft.color))

    @router.callback_query(F.data.startswith("nbset:"))
    async def cb_vip_nano_set(callback: CallbackQuery) -> None:
        from .vip_nano_badges import NB_TEXT_COLORS, VIP_NANO_MAP

        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        mid = callback.message.message_id
        draft = await db.get_draft(uid, msg_id=mid)
        if not draft or not draft.vip_nb_key:
            await callback.answer(tr(prefs.lang, "no_active_draft"), show_alert=True)
            return
        meta = VIP_NANO_MAP.get(draft.vip_nb_key)
        if not meta:
            await callback.answer("Not found", show_alert=True)
            return
        _, is_vip, _, _, _, _ = await _tier_info(db, settings, uid)
        if not is_vip:
            await callback.answer(f"🔒 Invite {VIP_INVITES} friends or unlock ⭐ PRO (Stars)!", show_alert=True)
            return
        _, field, value = callback.data.split(":", 2)
        if not ((field == "font" and value in FONTS) or (field == "color" and value in NB_TEXT_COLORS)):
            await callback.answer()
            return
        await callback.answer("✓")
        async with _nb_lock_for(uid, mid):
            cur = await db.get_draft(uid, msg_id=mid)
            if not cur or cur.vip_nb_key != meta.key:
                return
            d = dict(cur.__dict__)
            if field == "font":
                d["font"] = value
                keep_cap = tr(prefs.lang, "pick_font")
                updated = RenderOptions(**d)
                keep_kb = vip_nano_font_picker_kb(prefs.lang, meta.key, updated.font, updated.text)
            else:
                d["color"] = value
                keep_cap = tr(prefs.lang, "pick_color")
                updated = RenderOptions(**d)
                keep_kb = vip_nano_color_picker_kb(prefs.lang, meta.key, updated.color)
            seq = _next_nb_seq(uid, mid)
            await db.save_draft(uid, updated, msg_id=mid)
            await _update_vip_nano_card(
                callback, uid, prefs.lang, meta, updated, reply_markup=keep_kb, caption_override=keep_cap, expected_seq=seq
            )

    @router.callback_query(F.data.startswith("nbtog:"))
    async def cb_vip_nano_toggle(callback: CallbackQuery) -> None:
        from .vip_nano_badges import VIP_NANO_MAP

        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        mid = callback.message.message_id
        draft = await db.get_draft(uid, msg_id=mid)
        if not draft or not draft.vip_nb_key:
            await callback.answer(tr(prefs.lang, "no_active_draft"), show_alert=True)
            return
        meta = VIP_NANO_MAP.get(draft.vip_nb_key)
        if not meta:
            await callback.answer("Not found", show_alert=True)
            return
        _, is_vip, _, _, _, _ = await _tier_info(db, settings, uid)
        if not is_vip:
            await callback.answer(f"🔒 Invite {VIP_INVITES} friends or unlock ⭐ PRO (Stars)!", show_alert=True)
            return
        what = callback.data.split(":", 1)[1]
        await callback.answer("✓")
        async with _nb_lock_for(uid, mid):
            cur = await db.get_draft(uid, msg_id=mid)
            if not cur or cur.vip_nb_key != meta.key:
                return
            d = dict(cur.__dict__)
            if what == "case":
                if not cur.uppercase and not cur.lowercase:
                    d["uppercase"], d["lowercase"] = True, False
                elif cur.uppercase:
                    d["uppercase"], d["lowercase"] = False, True
                else:
                    d["uppercase"], d["lowercase"] = False, False
            elif what == "slant":
                order = ["", "italic", "upright"]
                idx = order.index(cur.nb_slant) if cur.nb_slant in order else 0
                d["nb_slant"] = order[(idx + 1) % len(order)]
            elif what == "lines":
                d["lines"] = 2 if cur.lines == 1 else 1
            updated = RenderOptions(**d)
            seq = _next_nb_seq(uid, mid)
            await db.save_draft(uid, updated, msg_id=mid)
            await _update_vip_nano_card(callback, uid, prefs.lang, meta, updated, expected_seq=seq)

    @router.callback_query(F.data.startswith("nbtiles:"))
    async def cb_vip_nano_tiles(callback: CallbackQuery) -> None:
        from .vip_nano_badges import VIP_NANO_MAP

        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        mid = callback.message.message_id
        draft = await db.get_draft(uid, msg_id=mid)
        if not draft or not draft.vip_nb_key:
            await callback.answer(tr(prefs.lang, "no_active_draft"), show_alert=True)
            return
        meta = VIP_NANO_MAP.get(draft.vip_nb_key)
        if not meta:
            await callback.answer("Not found", show_alert=True)
            return
        _, is_vip, _, _, _, _ = await _tier_info(db, settings, uid)
        if not is_vip:
            await callback.answer(f"🔒 Invite {VIP_INVITES} friends or unlock ⭐ PRO (Stars)!", show_alert=True)
            return
        raw_n = callback.data.split(":", 1)[1]
        n = max(2, min(4, int(raw_n) if raw_n.isdigit() else 3))
        await callback.answer(f"{n} Tiles")
        async with _nb_lock_for(uid, mid):
            cur = await db.get_draft(uid, msg_id=mid)
            if not cur or cur.vip_nb_key != meta.key:
                return
            updated = RenderOptions(**{**cur.__dict__, "tiles": n})
            _next_nb_seq(uid, mid)
            await db.save_draft(uid, updated, msg_id=mid)
            await _safe_edit_markup(callback.message, await _vip_nano_caption(prefs.lang, meta, updated), vip_nano_detail_kb(prefs.lang, meta.key, draft=updated))

    @router.callback_query(F.data.startswith("nb:back:"))
    async def cb_vip_nano_back(callback: CallbackQuery) -> None:
        from .vip_nano_badges import VIP_NANO_MAP

        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        key = callback.data.split(":", 2)[2]
        meta = VIP_NANO_MAP.get(key)
        mid = callback.message.message_id
        draft = await db.get_draft(uid, msg_id=mid)
        if not meta or not draft:
            await callback.answer(tr(prefs.lang, "no_active_draft"), show_alert=True)
            return
        await callback.answer()
        async with _nb_lock_for(uid, mid):
            cur = await db.get_draft(uid, msg_id=mid)
            if not cur:
                return
            await _safe_edit_markup(callback.message, await _vip_nano_caption(prefs.lang, meta, cur), vip_nano_detail_kb(prefs.lang, meta.key, draft=cur))

    @router.callback_query(F.data.startswith("nb:reset:"))
    async def cb_vip_nano_reset(callback: CallbackQuery) -> None:
        from .vip_nano_badges import VIP_NANO_MAP, default_vip_nano_draft

        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        mid = callback.message.message_id
        key = callback.data.split(":", 2)[2]
        meta = VIP_NANO_MAP.get(key)
        if not meta:
            await callback.answer("Not found", show_alert=True)
            return
        _, is_vip, _, _, _, _ = await _tier_info(db, settings, uid)
        if not is_vip:
            await callback.answer(f"🔒 Invite {VIP_INVITES} friends or unlock ⭐ PRO (Stars)!", show_alert=True)
            return
        await callback.answer("🔄 Reset!")
        async with _nb_lock_for(uid, mid):
            old = await db.get_draft(uid, msg_id=mid)
            cur_txt = old.text if (old and old.text.strip()) else (meta.label_am if prefs.lang == "am" else meta.label_en)
            updated = default_vip_nano_draft(meta, cur_txt)
            seq = _next_nb_seq(uid, mid)
            await db.save_draft(uid, updated, sync=True, msg_id=mid)
            await _update_vip_nano_card(callback, uid, prefs.lang, meta, updated, expected_seq=seq)

    @router.callback_query(F.data.startswith("nb:studio:"))
    async def cb_vip_nano_studio(callback: CallbackQuery) -> None:
        from .vip_nano_badges import VIP_NANO_MAP, default_vip_nano_draft, vip_nano_to_studio_options

        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        key = callback.data.split(":", 2)[2]
        meta = VIP_NANO_MAP.get(key)
        if not meta:
            await callback.answer("Not found", show_alert=True)
            return
        _, is_vip, _, _, _, _ = await _tier_info(db, settings, uid)
        if not is_vip:
            await callback.answer(f"🔒 Invite {VIP_INVITES} friends or unlock ⭐ PRO (Stars)!", show_alert=True)
            return
        await callback.answer("⚡")
        cur_draft = await db.get_draft(uid, msg_id=callback.message.message_id)
        if not cur_draft or cur_draft.vip_nb_key != meta.key:
            cur_draft = default_vip_nano_draft(meta, meta.label_am if prefs.lang == "am" else meta.label_en)
        opts = vip_nano_to_studio_options(meta, cur_draft)
        sent = await _send_or_update_preview(callback.message, renderer, prefs.lang, opts, edit_existing=False)
        new_mid = sent.message_id if sent else None
        db.bind_draft_mem(uid, new_mid, opts)
        try:
            await db.save_draft(uid, opts, sync=True, msg_id=new_mid)
        except Exception as exc:
            logger.warning("Failed to save VIP Nano studio draft for %d: %s", uid, exc)
            await callback.message.answer(tr(prefs.lang, "error_generic", err="Could not save draft — please try again."))
            return
        await db.set_pending_action(uid, f"edit_text:{new_mid}" if new_mid is not None else "edit_text")

    async def _build_vip_nano_pack(
        callback: CallbackQuery,
        bot: Bot,
        key: str,
        label_text: str,
        tiles_n: int,
        retry_cb: str,
        retry_draft: RenderOptions | None = None,
    ) -> None:
        from .vip_nano_badges import slice_vip_nano_tiles

        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        lang = prefs.lang
        wait_b = _limiter.check_cooldown("build", uid, 15.0)
        if wait_b > 0:
            await callback.answer(
                f"⏳ እባክዎ {wait_b:.0f} ሰከንድ ይጠብቁ!" if lang == "am" else f"⏳ Please wait {wait_b:.0f}s before building another pack.",
                show_alert=True,
            )
            return
        await callback.answer("💎")
        if not await _ensure_joined_channel(bot, callback.message, uid, lang):
            return
        status_msg = await callback.message.answer(
            tr(lang, "rendering", bar=_progress_bar(0, tiles_n), done=0, total=tiles_n)
        )
        credit_reserved = False
        pack_created = False
        created_short_name = ""
        pack_title = label_text[:50]
        _refund_credit_once = _make_credit_refunder(db, uid, lambda: credit_reserved and not pack_created)
        try:
            async with _limiter.render_semaphore:
                tiles_list = await asyncio.to_thread(
                    slice_vip_nano_tiles, key, label_text, renderer.fonts, tiles_n, draft=retry_draft
                )
            on_prog = _make_throttled_progress(status_msg, lang, "uploading", min_interval=2.0)

            async def on_flood(sec: int) -> None:
                try:
                    await status_msg.edit_text(tr(lang, "flood_wait", sec=sec))
                except Exception:
                    pass

            def _mark_nb_created(name: str) -> None:
                nonlocal pack_created, created_short_name
                pack_created = True
                created_short_name = name

            pack_title, wm_note, credit_reserved = await _build_rewarded_pack_title(
                db, settings, bot_username, uid, lang, label_text[:50]
            )
            short_name, count, items = await upload_new_emoji_pack(
                bot=bot,
                user_id=uid,
                bot_username=bot_username,
                title=pack_title,
                tiles=tiles_list,
                needs_repainting=False,
                on_progress=on_prog,
                on_flood=on_flood,
                on_created=_mark_nb_created,
            )
            pack_created = True
            await db.record_pack(
                user_id=uid,
                short_name=short_name,
                title=pack_title,
                sticker_format="static",
                emoji_count=count,
                source="created",
                needs_repainting=False,
                emoji_items=[it.to_dict() for it in items],
            )
            saved = await db.get_pack_by_short_name(uid, short_name)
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
                    fmt=_fmt_display(lang, "static"),
                    repaint_tag="",
                    link=f"https://t.me/addemoji/{short_name}",
                )
                + wm_note,
                effect_id=EFFECT_CONFETTI,
                reply_markup=pack_done_kb(lang, short_name, pack_title, saved.id if saved else None, bot_username),
                disable_web_page_preview=True,
            )
        except PackRateLimitError as exc:
            try:
                await _refund_credit_once()
            except Exception:
                pass
            if pack_created and created_short_name:
                try:
                    await db.record_pack(uid, created_short_name, pack_title, "static", max(int(exc.uploaded or 0), 1), "created", False, [])
                except Exception:
                    pass
                rl_txt, rl_kb = _format_rate_limit_msg(exc.retry_after, lang)
                await _report_error(status_msg, callback.message, f"✅ https://t.me/addemoji/{created_short_name}\n\n" + rl_txt, reply_markup=rl_kb)
                return
            rl_txt, rl_kb = _format_rate_limit_msg(exc.retry_after, lang, retry_cb=retry_cb)
            rl_msg = await _report_error(status_msg, callback.message, rl_txt, reply_markup=rl_kb)
            if retry_draft is not None and rl_msg:
                db.bind_draft_mem(uid, rl_msg.message_id, retry_draft)
                await db.save_draft(uid, retry_draft, msg_id=rl_msg.message_id)
        except BaseException as exc:
            try:
                await _refund_credit_once()
            except Exception:
                pass
            if not isinstance(exc, Exception):
                raise
            logger.exception("VIP Nano badge pack failed for user %d", uid)
            await _report_error(status_msg, callback.message, tr(lang, "error_generic", err=html.escape(str(exc)[:180])))

    @router.callback_query(F.data.startswith("nb:build:"))
    async def cb_vip_nano_build(callback: CallbackQuery, bot: Bot) -> None:
        from .vip_nano_badges import VIP_NANO_MAP

        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        parts = callback.data.split(":")
        key = parts[2] if len(parts) > 2 else ""
        tiles_n = max(2, min(4, int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 3))
        meta = VIP_NANO_MAP.get(key)
        if not meta:
            await callback.answer("Not found", show_alert=True)
            return
        _, is_vip, _, _, _, _ = await _tier_info(db, settings, uid)
        if not is_vip:
            await callback.answer(
                f"🔒 {VIP_INVITES} ጓደኞችን ይጋብዙ ወይም ⭐ PRO (Stars) ይክፈቱ!"
                if prefs.lang == "am"
                else f"🔒 Invite {VIP_INVITES} friends or unlock ⭐ PRO (Stars)!",
                show_alert=True,
            )
            return
        lbl = meta.label_am if prefs.lang == "am" else meta.label_en
        await _build_vip_nano_pack(callback, bot, meta.key, lbl, tiles_n, f"nb:build:{meta.key}:{tiles_n}")

    @router.callback_query(F.data.startswith("nbc:build"))
    async def cb_vip_nano_custom_build(callback: CallbackQuery, bot: Bot) -> None:
        from .vip_nano_badges import VIP_NANO_MAP

        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        parts = callback.data.split(":")
        mid = callback.message.message_id if callback.message else None
        draft = await db.get_draft(uid, msg_id=mid)
        if not draft or not draft.vip_nb_key:
            await callback.answer(tr(prefs.lang, "no_active_draft"), show_alert=True)
            return
        tiles_n = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else (draft.tiles if draft.tiles in (2, 3, 4) else 3)
        tiles_n = max(2, min(4, tiles_n))
        meta = VIP_NANO_MAP.get(draft.vip_nb_key)
        if not meta:
            await callback.answer("Not found", show_alert=True)
            return
        _, is_vip, _, _, _, _ = await _tier_info(db, settings, uid)
        if not is_vip:
            await callback.answer(
                f"🔒 {VIP_INVITES} ጓደኞችን ይጋብዙ ወይም ⭐ PRO (Stars) ይክፈቱ!"
                if prefs.lang == "am"
                else f"🔒 Invite {VIP_INVITES} friends or unlock ⭐ PRO (Stars)!",
                show_alert=True,
            )
            return
        await _build_vip_nano_pack(callback, bot, meta.key, draft.text, tiles_n, f"nbc:build:{tiles_n}", retry_draft=draft)

    @router.callback_query(F.data.startswith("gb:") | F.data.startswith("gbc:"))
    async def cb_legacy_image_badge(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        prefs = await db.ensure_user(callback.from_user.id)
        msg = (
            "✨ አዳዲስ ንጹሕና አኒሜትድ ቴምፕሌቶች ተሻሽለዋል! /templates ይክፈቱ።"
            if prefs.lang == "am"
            else "✨ Replaced with upgraded animated editable templates! Open /templates."
        )
        await callback.answer(msg, show_alert=True)

    _COUNTRY_CHOICES: tuple[tuple[str, str], ...] = (
        ("ET", "🇪🇹 Ethiopia"), ("SA", "🇸🇦 Saudi"), ("AE", "🇦🇪 UAE"), ("EG", "🇪🇬 Egypt"),
        ("KE", "🇰🇪 Kenya"), ("NG", "🇳🇬 Nigeria"), ("TR", "🇹🇷 Turkey"), ("RU", "🇷🇺 Russia"),
        ("US", "🇺🇸 USA"), ("GB", "🇬🇧 UK"), ("DE", "🇩🇪 Germany"), ("FR", "🇫🇷 France"),
        ("IN", "🇮🇳 India"), ("PK", "🇵🇰 Pakistan"), ("CN", "🇨🇳 China"), ("IR", "🇮🇷 Iran"),
        ("ID", "🇮🇩 Indonesia"), ("BR", "🇧🇷 Brazil"), ("OTHER", "🌍 Other"),
    )

    @router.message(Command("country"))
    async def cmd_country(message: Message) -> None:
        if not await guard_message(message):
            return
        uid = message.from_user.id
        prefs = await db.ensure_user(uid)
        rows = [
            [InlineKeyboardButton(text=lbl, callback_data=f"country:{code}") for code, lbl in _COUNTRY_CHOICES[i : i + 2]]
            for i in range(0, len(_COUNTRY_CHOICES), 2)
        ]
        prompt = "🌍 ሀገርዎን ይምረጡ (አማራጭ)፦" if prefs.lang == "am" else "🌍 Select your country (optional):"
        await message.answer(prompt, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))

    @router.callback_query(F.data.startswith("country:"))
    async def cb_country_pick(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        code = callback.data.split(":", 1)[1].upper()
        valid = {c for c, _ in _COUNTRY_CHOICES}
        if code not in valid:
            await callback.answer("Invalid", show_alert=True)
            return
        await db.set_user_country(uid, code)
        label = dict(_COUNTRY_CHOICES).get(code, code)
        await callback.answer(f"✅ {label}")
        try:
            await callback.message.delete()
        except TelegramBadRequest:
            pass

    @router.message(Command("invite", "ref", "referral"))
    async def cmd_invite(message: Message) -> None:
        if not await guard_message(message):
            return
        uid = message.from_user.id
        prefs = await db.ensure_user(uid)
        text, invite_url = await _format_invite_card(db, settings, bot_username, uid, prefs.lang)
        bcfg = await db.get_bot_settings()
        await send_alt_effect(
            message,
            text,
            reply_markup=invite_kb(prefs.lang, invite_url, stars_price=int(bcfg["stars_price"])),
            disable_web_page_preview=True,
        )

    @router.message(Command("brand"))
    async def cmd_brand(message: Message) -> None:
        if not await guard_message(message):
            return
        uid = message.from_user.id
        prefs = await db.ensure_user(uid)
        _, _, _, is_legend, _, custom_brand = await _tier_info(db, settings, uid)
        if not is_legend:
            await message.answer(
                f"🔒 የራስ @channel ስም በፓኩ ርዕስ ላይ ለማስገባት {LEGEND_INVITES} ጓደኞችን ይጋብዙ! (/invite)"
                if prefs.lang == "am"
                else f"🔒 Invite {LEGEND_INVITES} friends to set a custom @channel pack brand! (/invite)"
            )
            return
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) < 2:
            cur = f"<b>{html.escape(custom_brand)}</b>" if custom_brand else ("አልተዘጋጀም" if prefs.lang == "am" else "none")
            await message.answer(
                f"🚀 የአሁኑ ብራንድ: {cur}\nምሳሌ: <code>/brand @YourChannel</code> ወይም <code>/brand off</code>"
                if prefs.lang == "am"
                else f"🚀 Current brand: {cur}\nUsage: <code>/brand @YourChannel</code> or <code>/brand off</code>"
            )
            return
        arg = parts[1].strip()
        if arg.lower() in ("off", "clear", "none", "reset"):
            await db.set_custom_brand(uid, "")
            await message.answer("✅ ብራንድ ተነስቷል።" if prefs.lang == "am" else "✅ Custom brand cleared.")
            return
        if not arg.startswith("@"):
            arg = "@" + arg
        if not re.fullmatch(r"@[A-Za-z][A-Za-z0-9_]{3,31}", arg) or not is_text_allowed(arg):
            await message.answer(
                "⚠️ እባክዎ ትክክለኛ @username ያስገቡ (ለምሳሌ <code>/brand @MyChannel</code>)።"
                if prefs.lang == "am"
                else "⚠️ Please enter a valid @username (e.g., <code>/brand @MyChannel</code>)."
            )
            return
        await db.set_custom_brand(uid, arg)
        await message.answer(
            f"✅ ተቀምጧል! No-Watermark ክሬዲትዎን ሲጠቀሙ ፓኩ በ <b>{html.escape(arg)}</b> ይታተማል።"
            if prefs.lang == "am"
            else f"✅ Saved! Your next No-Watermark packs will carry <b>{html.escape(arg)}</b>."
        )

    @router.callback_query(F.data == "nav:invite")
    async def cb_nav_invite(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        text, invite_url = await _format_invite_card(db, settings, bot_username, uid, prefs.lang)
        bcfg = await db.get_bot_settings()
        await callback.answer()
        await callback.message.answer(
            text,
            reply_markup=invite_kb(prefs.lang, invite_url, stars_price=int(bcfg["stars_price"])),
            disable_web_page_preview=True,
        )

    @router.callback_query(F.data == "nav:nowm")
    async def cb_nav_nowm(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        count, _, _, _, no_wm_left, _ = await _tier_info(db, settings, uid)
        is_prem = await db.is_premium_user(uid)
        invite_url = f"https://t.me/{bot_username}?start=ref_{uid}"
        if is_prem:
            text = (
                "✨ <b>ያለ ቦት ስም (No-Watermark) ነቅቷል!</b>\n\n"
                "ፓኮችዎ ያለ <code>@text2emojiibot</code> ስም <b>ያለ ገደብ</b> ይፈጠራሉ።"
                if prefs.lang == "am"
                else "✨ <b>No-Watermark is Active!</b>\n\n"
                "Your packs are created cleanly without <code>@text2emojiibot</code> (unlimited)."
            )
        elif count >= GOLD_INVITES:
            text = (
                f"✨ <b>ያለ ቦት ስም (No-Watermark) ነቅቷል!</b>\n\n"
                f"🎟 ቀሪ ክሬዲት: <b>{no_wm_left}</b> / {count}\n"
                f"🔗 {invite_url}"
                if prefs.lang == "am"
                else f"✨ <b>No-Watermark Unlocked!</b>\n\n"
                f"🎟 Credits left: <b>{no_wm_left}</b> / {count}\n"
                f"🔗 {invite_url}"
            )
        else:
            text = (
                f"✨ <b>ያለ ቦት ስም (No-Watermark) ፓክ</b>\n\n"
                f"<b>{GOLD_INVITES} ጓደኞችን</b> በሊንክዎ ይጋብዙና <code>@text2emojiibot</code> ስምን ከፓክዎ ያንሱ።\n"
                f"እያንዳንዱ ግብዣ 1 ያለ ቦት ስም ፓክ ይሰጥዎታል።\n\n"
                f"👥 የተጋበዙ: <b>{count} / {GOLD_INVITES}</b>\n"
                f"🔗 {invite_url}"
                if prefs.lang == "am"
                else f"✨ <b>No-Watermark Packs</b>\n\n"
                f"Invite <b>{GOLD_INVITES} friends</b> with your link to remove <code>@text2emojiibot</code> from your pack name.\n"
                f"Each invite gives you 1 No-Watermark pack.\n\n"
                f"👥 Friends invited: <b>{count} / {GOLD_INVITES}</b>\n"
                f"🔗 {invite_url}"
            )
        bcfg = await db.get_bot_settings()
        await callback.answer()
        await callback.message.answer(
            text,
            reply_markup=invite_kb(prefs.lang, invite_url, stars_price=int(bcfg["stars_price"])),
            disable_web_page_preview=True,
        )

    @router.callback_query(F.data == "sup:exit")
    async def cb_support_exit(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        clear_support_history(uid)
        await db.set_pending_action(uid, None)
        await callback.answer()
        done_txt = (
            "✅ ከድጋፍ ማእከል ወጥተዋል። ጽሁፍ ወይም ፎቶ ይላኩ!"
            if prefs.lang == "am"
            else "✅ Exited support mode. Send any text or photo anytime!"
        )
        await _safe_edit_text(callback.message, done_txt, reply_markup=None)

    @router.message(Command("support"))
    async def cmd_support(message: Message) -> None:
        if not await guard_message(message):
            return
        uid = message.from_user.id
        prefs = await db.ensure_user(uid)
        clear_support_history(uid)
        await db.set_pending_action(uid, "support")
        await message.answer(
            tr(prefs.lang, "support_intro"),
            reply_markup=support_exit_kb(prefs.lang),
        )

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
        await send_alt_effect(
            message,
            tr(prefs.lang, "ask_text", max_len=settings.max_text_len),
            reply_markup=reply_menu_kb(prefs.lang),
        )

    @router.message(Command("import"))
    async def cmd_import(message: Message, bot: Bot) -> None:
        if not await guard_message(message):
            return
        uid = message.from_user.id
        prefs = await db.ensure_user(uid)
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) > 1 and parse_pack_short_name(parts[1]):
            await _run_import_pack(message, bot, db, uid, prefs.lang, parts[1], bot_username)
            return
        await db.set_pending_action(uid, "import")
        await send_alt_effect(message, tr(prefs.lang, "ask_import"), reply_markup=cancel_kb(prefs.lang))

    @router.message(Command("merge", "join"))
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
        await send_alt_effect(message, tr(prefs.lang, "ask_merge_links"), reply_markup=merge_picker_kb(prefs.lang, packs, set()))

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
                f"• <a href='https://t.me/{'addstickers' if p.source == 'sticker' else 'addemoji'}/{p.short_name}'>{html.escape(p.title)}</a> ({p.emoji_count})"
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

    async def _send_or_update_image_preview(
        target_message: Message,
        bot: Bot,
        uid: int,
        lang: str,
        opts: ImageDraftOptions,
        edit_existing: bool = False,
        *,
        caption_override: str | None = None,
        reply_markup_override=None,
    ) -> None:
        raw = await ensure_user_image_bytes(bot, uid, opts.photo_file_id)
        if not raw:
            await target_message.answer(
                "⚠️ Send a photo or image first." if lang == "en" else "⚠️ መጀመሪያ ፎቶ ወይም ምስል ይላኩ።"
            )
            return
        an_em, an_en, an_am = IMG_ANIMS.get(opts.anim, IMG_ANIMS["shine"])
        st_em, st_en, st_am = IMG_STYLES.get(opts.style, IMG_STYLES["diamond"])
        cap_line = f"\n✍️ <code>{html.escape(opts.caption)}</code>" if opts.caption else ""
        if caption_override is not None:
            caption = caption_override
        elif lang == "am":
            caption = (
                f"🎬 <b>ምስል ወደ ስቲከር ስቱዲዮ</b>\n"
                f"<blockquote>{st_em} <b>{st_am}</b> · {an_em} <b>{an_am}</b> · {opts.emoji} "
                f"{'ስቲከር' if opts.output == 'sticker' else 'ኢሞጂ'}{cap_line}</blockquote>"
            )
        else:
            caption = (
                f"🎬 <b>Photo → Sticker Studio</b>\n"
                f"<blockquote>{st_em} <b>{st_en}</b> · {an_em} <b>{an_en}</b> · {opts.emoji} "
                f"{'Big Sticker' if opts.output == 'sticker' else 'Small Emoji'}{cap_line}</blockquote>"
            )
        kb = reply_markup_override if reply_markup_override is not None else image_studio_kb(lang, opts)
        my_seq = _preview_seq.get(uid, 0) + 1
        _preview_seq[uid] = my_seq

        can_edit = edit_existing and bool(target_message.animation or target_message.photo or target_message.document)

        # Render silent auto-playing MP4 directly in 1 upload (cuts button latency in half!)
        async with _limiter.render_semaphore:
            pm = await asyncio.to_thread(render_image_preview_media, raw, opts, renderer.fonts)
        if _preview_seq.get(uid) != my_seq:
            return  # Newer tap arrived — skip stale frame!

        media_file = BufferedInputFile(pm.data, filename=pm.filename)
        if can_edit:
            try:
                await target_message.edit_media(
                    media=InputMediaAnimation(
                        media=media_file,
                        caption=caption,
                        width=pm.width,
                        height=pm.height,
                        duration=pm.duration,
                    ),
                    reply_markup=kb,
                )
                return
            except TelegramBadRequest as exc:
                logger.warning("image GIF edit_media fallback: %s", exc)
                try:
                    await target_message.delete()
                except TelegramBadRequest:
                    pass
        await target_message.answer_animation(
            media_file,
            caption=caption,
            reply_markup=kb,
            width=pm.width,
            height=pm.height,
            duration=pm.duration,
        )

    async def _open_image_studio(message: Message, bot: Bot, file_id: str, file_size: int | None = None) -> None:
        from .image_studio import MAX_IMAGE_BYTES

        uid = message.from_user.id
        prefs = await db.ensure_user(uid)
        if file_size and file_size > MAX_IMAGE_BYTES:
            await message.answer(
                "⚠️ Image is larger than 5 MB. Please send a smaller photo."
                if prefs.lang != "am"
                else "⚠️ ምስሉ ከ 5 MB በላይ ትልቅ ነው። እባክዎ ትንሽ አድርገው ይላኩ።"
            )
            return
        wait_msg = await message.answer("⏳ Loading image…" if prefs.lang == "en" else "⏳ ምስሉን እያዘጋጀሁ ነው…")
        try:
            tg_file = await bot.get_file(file_id)
            buf = io.BytesIO()
            await bot.download_file(tg_file.file_path, destination=buf)
            # Strictly serialize full-resolution image intake decoding (1 at a time) for 256 MiB RAM safety
            async with _img_decode_semaphore:
                await asyncio.to_thread(save_user_image_bytes, uid, buf.getvalue())
            opts = ImageDraftOptions(photo_file_id=file_id)
            await db.set_pending_action(uid, f"img_studio:{opts.to_json()}")
            try:
                await wait_msg.delete()
            except TelegramBadRequest:
                pass
            await _send_or_update_image_preview(message, bot, uid, prefs.lang, opts, edit_existing=False)
        except Exception as exc:
            logger.exception("Image load failed for user %d", uid)
            await _report_error(wait_msg, message, tr(prefs.lang, "error_generic", err=html.escape(str(exc)[:180])))

    @router.message(F.photo)
    async def on_photo(message: Message, bot: Bot) -> None:
        if not await guard_message(message):
            return
        ph = message.photo[-1]
        await _open_image_studio(message, bot, ph.file_id, ph.file_size)

    @router.message(F.document & F.document.mime_type.startswith("image/"))
    async def on_image_document(message: Message, bot: Bot) -> None:
        if not await guard_message(message):
            return
        await _open_image_studio(message, bot, message.document.file_id, message.document.file_size)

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

        menu_action = match_reply_menu_action(raw)
        if menu_action:
            await db.set_pending_action(uid, None)
            if menu_action == "create":
                await cmd_create(message)
            elif menu_action == "packs":
                await cmd_packs(message)
            elif menu_action == "import":
                await db.set_pending_action(uid, "import")
                await send_alt_effect(message, tr(prefs.lang, "ask_import"), reply_markup=cancel_kb(prefs.lang))
            elif menu_action == "merge":
                packs = await db.list_packs(uid)
                await _set_merge_selection(uid, set())
                await send_alt_effect(
                    message,
                    tr(prefs.lang, "ask_merge_links"),
                    reply_markup=merge_picker_kb(prefs.lang, packs, set()),
                )
            elif menu_action == "templates":
                _, is_vip, _, _, _, _ = await _tier_info(db, settings, uid)
                bcfg = await db.get_bot_settings()
                await send_alt_effect(
                    message,
                    tr(prefs.lang, "templates_title"),
                    reply_markup=templates_kb(prefs.lang, is_vip=is_vip, stars_price=int(bcfg["stars_price"])),
                )
            elif menu_action == "invite":
                text, invite_url = await _format_invite_card(db, settings, bot_username, uid, prefs.lang)
                bcfg = await db.get_bot_settings()
                await send_alt_effect(
                    message,
                    text,
                    reply_markup=invite_kb(prefs.lang, invite_url, stars_price=int(bcfg["stars_price"])),
                    disable_web_page_preview=True,
                )
            elif menu_action == "support":
                clear_support_history(uid)
                await db.set_pending_action(uid, "support")
                await send_alt_effect(
                    message,
                    tr(prefs.lang, "support_intro"),
                    reply_markup=support_exit_kb(prefs.lang),
                )
            elif menu_action == "styles":
                await cmd_styles(message)
            elif menu_action == "settings":
                await cmd_settings(message)
            elif menu_action == "help":
                await cmd_help(message)
            return

        if pending == "support":
            wait_s = _limiter.check_cooldown("ai", uid, 3.0)
            if wait_s > 0:
                await message.answer(
                    f"⏳ እባክዎ {wait_s:.0f} ሰከንድ ጠብቀው ይላኩ።"
                    if prefs.lang == "am"
                    else f"⏳ Please wait {wait_s:.0f}s before sending another message."
                )
                return
            _, _, _, is_legend, _, _ = await _tier_info(db, settings, uid)
            ai_limit = 100 if is_legend else 40
            if not _limiter.check_daily("ai_day", uid, ai_limit):
                await message.answer(
                    f"⚠️ የዛሬው የAI ድጋፍ ገደብ ({ai_limit} መልዕክቶች) አልቋል። ነገ እንደገና ይሞክሩ!"
                    if prefs.lang == "am"
                    else f"⚠️ You reached today's AI Support limit ({ai_limit} messages). Please try again tomorrow!"
                )
                return
            try:
                await bot.send_chat_action(message.chat.id, "typing")
            except Exception:
                pass
            reply = await ask_support_ai(
                api_key=settings.gemini_api_key,
                user_id=uid,
                user_text=raw,
                bot_username=bot_username,
                user_lang=prefs.lang,
            )
            await message.answer(
                reply,
                parse_mode=None,
                reply_markup=support_exit_kb(prefs.lang),
                disable_web_page_preview=True,
            )
            # Forward genuinely serious escalated issues directly to the Admin Bot!
            if admin_bot is not None and ADMIN_HANDLE.lower() in reply.lower():
                from .admin_bot import forward_escalation_to_admins

                asyncio.create_task(
                    forward_escalation_to_admins(
                        admin_bot,
                        db,
                        settings,
                        user_id=uid,
                        username=message.from_user.username or "",
                        full_name=message.from_user.full_name or "",
                        lang=prefs.lang,
                        user_message=raw,
                        ai_reply=reply,
                        priority=is_legend,
                    )
                )
            return

        if pending == "import":
            await db.set_pending_action(uid, None)
            await _run_import_pack(message, bot, db, uid, prefs.lang, raw, bot_username)
            return

        if pending == "merge_links":
            names = parse_multiple_pack_short_names(raw)
            if len(names) < 2:
                await message.answer(tr(prefs.lang, "ask_merge_links"), reply_markup=cancel_kb(prefs.lang))
                return
            if not await _ensure_joined_channel(bot, message, uid, prefs.lang):
                return
            await db.set_pending_action(uid, None)
            await _run_merge_packs(message, bot, db, settings, bot_username, uid, prefs.lang, names)
            return

        if pending and pending.startswith("nb_text:"):
            from .text_engine import TextCannotFitError
            from .vip_nano_badges import VIP_NANO_MAP, default_vip_nano_draft, render_vip_nano_preview

            p_parts = pending.split(":")
            key = p_parts[1] if len(p_parts) > 1 else ""
            src_mid = int(p_parts[2]) if len(p_parts) > 2 and p_parts[2].isdigit() else None
            meta = VIP_NANO_MAP.get(key)
            if not meta:
                await db.set_pending_action(uid, None)
                await message.answer(tr(prefs.lang, "no_active_draft"), reply_markup=main_menu_kb(prefs.lang))
                return
            _, is_vip, _, _, _, _ = await _tier_info(db, settings, uid)
            if not is_vip:
                await db.set_pending_action(uid, None)
                await message.answer(
                    f"🔒 {VIP_INVITES} ጓደኞችን ይጋብዙ ወይም ⭐ PRO (Stars) ይክፈቱ!"
                    if prefs.lang == "am"
                    else f"🔒 Invite {VIP_INVITES} friends or unlock ⭐ PRO (Stars)!"
                )
                return
            if not is_text_allowed(raw):
                await message.answer(tr(prefs.lang, "moderation_blocked"))
                return
            clean_txt = raw.strip()[:40]
            prev_draft = await db.get_draft(uid, msg_id=src_mid) if src_mid is not None else None
            if prev_draft and prev_draft.vip_nb_key == meta.key:
                # Preserve user's custom Font, Color, Case, Slant, Lines & Tiles when changing text!
                opts = RenderOptions(
                    **{
                        **prev_draft.__dict__,
                        "text": clean_txt,
                        "font": default_font_for_text(clean_txt, prev_draft.font),
                    }
                )
            else:
                opts = default_vip_nano_draft(meta, clean_txt)
            try:
                async with _limiter.render_semaphore:
                    prev = await asyncio.to_thread(
                        render_vip_nano_preview, meta.key, clean_txt, renderer.fonts, draft=opts, raise_on_overflow=True
                    )
            except TextCannotFitError as fit_exc:
                tip = (
                    f"⚠️ ይህ ጽሁፍ በዚህ 3D ባጅ ውስጥ በጥራት አይገጥምም!\n"
                    f"እባክዎ አጭር ጽሁፍ ይሞክሩ — ለምሳሌ: <code>{html.escape(fit_exc.suggestion)}</code>"
                    if prefs.lang == "am"
                    else f"⚠️ That text is too long for this luxury 3D badge!\n"
                    f"Try something shorter, e.g.: <code>{html.escape(fit_exc.suggestion)}</code>"
                )
                await message.answer(tip, reply_markup=cancel_kb(prefs.lang))
                return
            cap = await _vip_nano_caption(prefs.lang, meta, opts)
            sent = await message.answer_photo(
                BufferedInputFile(prev, filename=f"vipnb_{meta.key}_custom.png"),
                caption=cap,
                reply_markup=vip_nano_detail_kb(prefs.lang, meta.key, draft=opts),
            )
            new_mid = sent.message_id if sent else None
            db.bind_draft_mem(uid, new_mid, opts)
            try:
                await db.save_draft(uid, opts, sync=True, msg_id=new_mid)
            except Exception as exc:
                logger.warning("Failed to save VIP Nano draft for %d: %s", uid, exc)
                await message.answer(tr(prefs.lang, "error_generic", err="Could not save draft — please try again."))
                return
            await db.set_pending_action(uid, None)
            return

        if pending and pending.startswith("gb_text:"):
            await db.set_pending_action(uid, None)
            _, is_vip, _, _, _, _ = await _tier_info(db, settings, uid)
            bcfg = await db.get_bot_settings()
            await message.answer(
                "✨ አዳዲስ ንጹሕና አኒሜትድ ቴምፕሌቶች ተሻሽለዋል — ከታች አንዱን ይምረጡ!"
                if prefs.lang == "am"
                else "✨ Pick any of our upgraded animated editable templates below!",
                reply_markup=templates_kb(prefs.lang, is_vip=is_vip, stars_price=int(bcfg["stars_price"]), show_premium=False),
            )
            return

        if pending and (pending == "hex" or pending.startswith("hex:")):
            parsed = parse_custom_color(raw)
            if not parsed:
                await message.answer(tr(prefs.lang, "invalid_hex"), reply_markup=cancel_kb(prefs.lang))
                return
            t_mid = int(pending.split(":", 1)[1]) if ":" in pending and pending.split(":", 1)[1].isdigit() else None
            draft = await db.get_draft(uid, msg_id=t_mid)
            if not draft:
                await db.set_pending_action(uid, None)
                await message.answer(tr(prefs.lang, "no_active_draft"), reply_markup=main_menu_kb(prefs.lang))
                return
            updated = RenderOptions(**{**draft.__dict__, "color": parsed.key})
            sent = await _send_or_update_preview(message, renderer, prefs.lang, updated, edit_existing=False)
            new_mid = sent.message_id if sent else t_mid
            db.bind_draft_mem(uid, new_mid, updated)
            try:
                await db.save_draft(uid, updated, sync=True, msg_id=new_mid)
            except Exception as exc:
                logger.warning("Failed to save updated draft for %d: %s", uid, exc)
                await message.answer(tr(prefs.lang, "error_generic", err="Could not save draft — please try again."))
                return
            await db.set_pending_action(uid, None)
            return

        if pending and pending.startswith("img_caption:"):
            if raw not in ("-", "clear", "none", "0") and not is_text_allowed(raw):
                await message.answer(tr(prefs.lang, "moderation_blocked"))
                return
            opts = ImageDraftOptions.from_json(pending.split(":", 1)[1])
            opts.caption = "" if raw in ("-", "clear", "none", "0") else raw[:40]
            await db.set_pending_action(uid, f"img_studio:{opts.to_json()}")
            wait_msg = await message.answer("⏳ Updating GIF…" if prefs.lang == "en" else "⏳ ምስሉ እየታደሰ ነው…")
            try:
                await _send_or_update_image_preview(message, bot, uid, prefs.lang, opts, edit_existing=False)
                await wait_msg.delete()
            except Exception as exc:
                await wait_msg.edit_text(tr(prefs.lang, "error_generic", err=html.escape(str(exc)[:180])))
            return

        # Auto-detect pasted t.me/addemoji/ link(s) anytime (even while editing a template)!
        if "t.me/addemoji/" in raw.lower() or "t.me/addstickers/" in raw.lower() or "tg://addemoji" in raw.lower():
            names = parse_multiple_pack_short_names(raw)
            await db.set_pending_action(uid, None)
            if len(names) >= 2:
                await _run_merge_packs(message, bot, db, settings, bot_username, uid, prefs.lang, names)
            elif len(names) == 1:
                await _run_import_pack(message, bot, db, uid, prefs.lang, names[0], bot_username)
            return

        if pending and (pending == "edit_text" or pending.startswith("edit_text:")):
            if not is_text_allowed(raw):
                await message.answer(tr(prefs.lang, "moderation_blocked"), reply_markup=cancel_kb(prefs.lang))
                return
            if len(raw) > settings.max_text_len:
                await message.answer(tr(prefs.lang, "text_too_long", max_len=settings.max_text_len), reply_markup=cancel_kb(prefs.lang))
                return
            t_mid = int(pending.split(":", 1)[1]) if ":" in pending and pending.split(":", 1)[1].isdigit() else None
            draft = await db.get_draft(uid, msg_id=t_mid)
            if not draft:
                await db.set_pending_action(uid, None)
                await message.answer(tr(prefs.lang, "no_active_draft"), reply_markup=reply_menu_kb(prefs.lang))
                return
            updated = RenderOptions(
                **{
                    **draft.__dict__,
                    "text": raw,
                    "font": default_font_for_text(raw, draft.font),
                    "lines": 2 if ("\n" in raw or "|" in raw) else 1,
                }
            )
            sent = await _send_or_update_preview(message, renderer, prefs.lang, updated, edit_existing=False)
            new_mid = sent.message_id if sent else t_mid
            db.bind_draft_mem(uid, new_mid, updated)
            try:
                await db.save_draft(uid, updated, sync=True, msg_id=new_mid)
            except Exception as exc:
                logger.warning("Failed to save updated draft for %d: %s", uid, exc)
                await message.answer(tr(prefs.lang, "error_generic", err="Could not save draft — please try again."))
                return
            # Stay ready for quick re-edits if user is customizing a template!
            await db.set_pending_action(
                uid,
                (f"edit_text:{new_mid}" if new_mid is not None else "edit_text") if updated.template_fx else None,
            )
            return

        if pending and pending.startswith("rename:"):
            if not is_text_allowed(raw):
                await message.answer(tr(prefs.lang, "moderation_blocked"), reply_markup=cancel_kb(prefs.lang))
                return
            try:
                pid = int(pending.split(":", 1)[1])
            except ValueError:
                await db.set_pending_action(uid, None)
                return
            pack = await db.get_pack_by_id(uid, pid)
            await db.set_pending_action(uid, None)
            if not pack:
                await message.answer(tr(prefs.lang, "no_active_draft"), reply_markup=reply_menu_kb(prefs.lang))
                return
            new_title = " ".join(raw.split()).strip()[:64]
            if not new_title:
                await message.answer("⚠️ Invalid title.", reply_markup=reply_menu_kb(prefs.lang))
                return
            try:
                await bot.set_sticker_set_title(name=pack.short_name, title=new_title)
            except Exception as exc:
                await message.answer(
                    f"⚠️ Could not rename pack: <code>{html.escape(str(exc)[:160])}</code>",
                    reply_markup=pack_detail_kb(prefs.lang, pack),
                )
                return
            await db.update_pack_title(uid, pack.id, new_title)
            pack.title = new_title
            ok_msg = (
                f"✅ <b>የፓኩ ስም ተቀይሯል!</b>\n\n🏷 አዲስ ስም: <b>{html.escape(new_title)}</b>"
                if prefs.lang == "am"
                else f"✅ <b>Pack renamed!</b>\n\n🏷 New title: <b>{html.escape(new_title)}</b>"
            )
            await send_with_effect(message, ok_msg, effect_id=EFFECT_CONFETTI, reply_markup=pack_detail_kb(prefs.lang, pack))
            return

        if pending and (pending == "title" or pending.startswith("title:")):
            if not is_text_allowed(raw):
                await message.answer(tr(prefs.lang, "moderation_blocked"))
                return
            t_mid = int(pending.split(":", 1)[1]) if ":" in pending and pending.split(":", 1)[1].isdigit() else None
            draft = await db.get_draft(uid, msg_id=t_mid)
            if not draft:
                await db.set_pending_action(uid, None)
                await message.answer(tr(prefs.lang, "no_active_draft"), reply_markup=main_menu_kb(prefs.lang))
                return
            updated = RenderOptions(**{**draft.__dict__, "pack_title": raw[:50], "append_pack_name": ""})
            sent = await _send_or_update_preview(message, renderer, prefs.lang, updated, edit_existing=False)
            new_mid = sent.message_id if sent else t_mid
            db.bind_draft_mem(uid, new_mid, updated)
            try:
                await db.save_draft(uid, updated, sync=True, msg_id=new_mid)
            except Exception as exc:
                logger.warning("Failed to save updated draft for %d: %s", uid, exc)
                await message.answer(tr(prefs.lang, "error_generic", err="Could not save draft — please try again."))
                return
            await db.set_pending_action(uid, None)
            return

        if not is_text_allowed(raw):
            await message.answer(tr(prefs.lang, "moderation_blocked"), reply_markup=reply_menu_kb(prefs.lang))
            return

        if len(raw) > settings.max_text_len:
            await message.answer(tr(prefs.lang, "text_too_long", max_len=settings.max_text_len), reply_markup=cancel_kb(prefs.lang))
            return

        await db.set_pending_action(uid, None)
        lines_mode = 2 if ("\n" in raw or "|" in raw) else 1
        saved_fmt = prefs.default_fmt if prefs.default_fmt in ("tgs", "static", "video") else "tgs"
        if saved_fmt == "video" and not renderer.video_available:
            saved_fmt = "tgs"
        fav = await db.get_favorite_style(uid)
        _, _, has_gold, _, _, _ = await _tier_info(db, settings, uid)
        def _valid_color_key(val: str | None) -> bool:
            return bool(val and (val in PALETTES or (val.startswith("custom:") and parse_custom_color(val) is not None)))

        raw_fav_style = fav.get("style") if fav and fav.get("style") in STYLES else None
        raw_fav_color = fav.get("color") if fav and _valid_color_key(fav.get("color")) else None
        if not has_gold:
            if raw_fav_style in GOLD_STYLE_KEYS:
                raw_fav_style = None
            if raw_fav_color in GOLD_COLOR_KEYS:
                raw_fav_color = None
        use_style = raw_fav_style or (prefs.default_style if prefs.default_style in STYLES else "pill")
        use_color = raw_fav_color or (prefs.default_color if _valid_color_key(prefs.default_color) else "diamond")
        if not has_gold:
            if use_style in GOLD_STYLE_KEYS:
                use_style = "pill"
            if use_color in GOLD_COLOR_KEYS:
                use_color = "diamond"
        use_anim = (fav.get("animation") if fav and fav.get("animation") in ANIMATIONS else None) or (prefs.default_anim if prefs.default_anim in ANIMATIONS else "none")
        use_font = default_font_for_text(raw, (fav.get("font") if fav and fav.get("font") in FONTS else None) or prefs.default_font)
        use_mode = fav.get("mode") if fav and fav.get("mode") in ("banner", "letters", "badge") else "banner"
        use_fmt = fav.get("fmt") if fav and fav.get("fmt") in ("tgs", "static", "video") else saved_fmt
        if use_fmt == "video" and not renderer.video_available:
            use_fmt = "tgs"
        opts = RenderOptions(
            text=raw,
            mode=use_mode,
            style=use_style,
            color=use_color,
            font=use_font,
            fmt=use_fmt,
            animation=use_anim,
            lines=lines_mode,
        )
        sent = await _send_or_update_preview(message, renderer, prefs.lang, opts, edit_existing=False)
        db.bind_draft_mem(uid, sent.message_id if sent else None, opts)
        await db.save_draft(uid, opts, msg_id=sent.message_id if sent else None)

    # ---------- Image-to-Sticker Studio callbacks ----------
    @router.callback_query(F.data.startswith("ist:"))
    async def cb_image_studio(callback: CallbackQuery, bot: Bot) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        lang = prefs.lang
        pending = await db.get_pending_action(uid)
        if pending and (pending.startswith("img_studio:") or pending.startswith("img_caption:")):
            opts = ImageDraftOptions.from_json(pending.split(":", 1)[1])
        else:
            raw_check = await ensure_user_image_bytes(bot, uid)
            if not raw_check:
                await callback.answer(
                    "Send an image first!" if lang == "en" else "መጀመሪያ ምስል ይላኩ!", show_alert=True
                )
                return
            opts = ImageDraftOptions()

        parts = callback.data.split(":")
        action = parts[1]

        if action in ("style", "border", "flt", "anim", "bg", "sh", "out"):
            if _limiter.check_cooldown("img_step", uid, 0.8) > 0:
                await callback.answer("⏳", show_alert=False)
                return

        def _step_key(keys: list[str], cur: str, direction: str) -> str:
            idx = keys.index(cur) if cur in keys else 0
            return keys[(idx + (1 if direction == "next" else -1)) % len(keys)]

        if action == "style":
            opts.style = _step_key(list(IMG_STYLES.keys()), opts.style, parts[2])
            await db.set_pending_action(uid, f"img_studio:{opts.to_json()}")
            await callback.answer()
            await _send_or_update_image_preview(callback.message, bot, uid, lang, opts, edit_existing=True)
            return

        if action == "border":
            opts.border = _step_key(list(IMG_BORDERS.keys()), opts.border, parts[2])
            await db.set_pending_action(uid, f"img_studio:{opts.to_json()}")
            await callback.answer()
            await _send_or_update_image_preview(callback.message, bot, uid, lang, opts, edit_existing=True)
            return

        if action == "flt":
            opts.flt = _step_key(list(IMG_FILTERS.keys()), opts.flt, parts[2])
            await db.set_pending_action(uid, f"img_studio:{opts.to_json()}")
            await callback.answer()
            await _send_or_update_image_preview(callback.message, bot, uid, lang, opts, edit_existing=True)
            return

        if action == "anim":
            opts.anim = _step_key(list(IMG_ANIMS.keys()), opts.anim, parts[2])
            await db.set_pending_action(uid, f"img_studio:{opts.to_json()}")
            await callback.answer()
            await _send_or_update_image_preview(callback.message, bot, uid, lang, opts, edit_existing=True)
            return

        if action == "bg":
            opts.bg_remove = not opts.bg_remove
            await db.set_pending_action(uid, f"img_studio:{opts.to_json()}")
            await callback.answer(
                ("ዳራው ጠፍቷል" if opts.bg_remove else "ዳራው ተመልሷል")
                if lang == "am"
                else ("BG Remove ON" if opts.bg_remove else "BG Remove OFF")
            )
            await _send_or_update_image_preview(callback.message, bot, uid, lang, opts, edit_existing=True)
            return

        if action == "sh":
            opts.shadow = not opts.shadow
            await db.set_pending_action(uid, f"img_studio:{opts.to_json()}")
            await callback.answer(
                ("ጥላው በርቷል" if opts.shadow else "ጥላው ጠፍቷል")
                if lang == "am"
                else ("Shadow ON" if opts.shadow else "Shadow OFF")
            )
            await _send_or_update_image_preview(callback.message, bot, uid, lang, opts, edit_existing=True)
            return

        if action == "cap" and len(parts) > 2 and parts[2] == "ask":
            await db.set_pending_action(uid, f"img_caption:{opts.to_json()}")
            await callback.answer()
            prompt = (
                "✍️ <b>Send caption text for your sticker</b> (English/Amharic, max 40 chars):\n<i>Send <code>-</code> to remove the caption.</i>"
                if lang == "en"
                else "✍️ <b>በስቲከርዎ ላይ እንዲጻፍ የሚፈልጉትን ጽሁፍ ይላኩ</b> (እስከ 40 ፊደል)፦\n<i>የተጻፈውን ለማጥፋት <code>-</code> ይላኩ።</i>"
            )
            await callback.message.answer(prompt, reply_markup=cancel_kb(lang))
            return

        if action == "em":
            if len(parts) > 2 and parts[2] == "pick":
                await callback.answer()
                await _safe_edit_markup(
                    callback.message,
                    "Choose trigger emoji:" if lang == "en" else "ለስቲከሩ የሚሆን ምልክት ይምረጡ፦",
                    image_emoji_picker_kb(lang, opts.emoji),
                )
                return
            if len(parts) > 3 and parts[2] == "set":
                em = parts[3]
                if em in EMOJI_CHOICES:
                    opts.emoji = em
                await db.set_pending_action(uid, f"img_studio:{opts.to_json()}")
                await callback.answer(opts.emoji)
                await _send_or_update_image_preview(
                    callback.message,
                    bot,
                    uid,
                    lang,
                    opts,
                    edit_existing=True,
                    caption_override="Choose trigger emoji:" if lang == "en" else "ለስቲከሩ የሚሆን ምልክት ይምረጡ፦",
                    reply_markup_override=image_emoji_picker_kb(lang, opts.emoji),
                )
                return

        if action == "out":
            opts.output = "emoji" if opts.output == "sticker" else "sticker"
            await db.set_pending_action(uid, f"img_studio:{opts.to_json()}")
            await callback.answer()
            await _send_or_update_image_preview(callback.message, bot, uid, lang, opts, edit_existing=True)
            return

        if action == "back":
            await db.set_pending_action(uid, f"img_studio:{opts.to_json()}")
            await callback.answer()
            is_anim_msg = bool(callback.message.animation or callback.message.photo or callback.message.document)
            await _send_or_update_image_preview(callback.message, bot, uid, lang, opts, edit_existing=is_anim_msg)
            return

        if action == "grid":
            await db.set_pending_action(uid, f"img_studio:{opts.to_json()}")
            await callback.answer()
            await callback.message.answer(tr(lang, "photo_menu"), reply_markup=photo_grid_kb(lang))
            return

        if action == "build":
            if _limiter.check_cooldown("build", uid, 12.0) > 0:
                await callback.answer(
                    "⏳ ትንሽ ጠብቀው ይሞክሩ!" if lang == "am" else "⏳ Please wait a few seconds before building another pack.",
                    show_alert=True,
                )
                return
            raw = await ensure_user_image_bytes(bot, uid, opts.photo_file_id)
            if not raw:
                await callback.answer("Send an image first!" if lang == "en" else "መጀመሪያ ምስል ይላኩ!", show_alert=True)
                return
            is_emoji = opts.output == "emoji"
            stype = "custom_emoji" if is_emoji else "regular"
            # For regular 1-sticker builds, reuse the user's existing sticker pack (saves 90%+ of createNewStickerSet calls!).
            fb_pack = await _find_fallback_pack(
                db, uid, sticker_type=stype, needs_repainting=False, needed_slots=1, preferred_format="static"
            )
            create_rem = get_create_cooldown_remaining()
            if create_rem > 25 and not (fb_pack and get_add_cooldown_remaining() <= 25):
                rl_txt, rl_kb = _format_rate_limit_msg(create_rem, lang, retry_cb="ist:build")
                await callback.answer("⏳", show_alert=False)
                await callback.message.answer(rl_txt, reply_markup=rl_kb)
                return

            if not await _ensure_joined_channel(bot, callback.message, uid, lang):
                await callback.answer()
                return
            await callback.answer("⏳")
            status_msg = await callback.message.answer(
                ("⏳ Creating Custom Emoji Pack…" if is_emoji else "⏳ Creating Sticker Pack…")
                if lang == "en"
                else ("⏳ የኢሞጂ ፓክ እያዘጋጀሁ ነው…" if is_emoji else "⏳ ስቲከርዎን እያዘጋጀሁ ነው…")
            )
            credit_reserved = False
            pack_created = False
            created_short_name = ""
            reused_note = ""
            def _mark_img_created(name: str) -> None:
                nonlocal pack_created, created_short_name
                pack_created = True
                created_short_name = name
            async def _on_img_flood(sec: int) -> None:
                try:
                    await status_msg.edit_text(tr(lang, "flood_wait", sec=sec))
                except Exception:
                    pass
            try:
                async with _limiter.render_semaphore:
                    tile = await asyncio.to_thread(build_image_pack_tile, raw, opts, renderer.fonts)
                st_name = IMG_STYLES[opts.style][1]
                used_existing = False
                short_name = ""
                count = 0
                items = []
                pack_title = ""
                wm_note = ""

                # Reuse existing regular sticker pack by default, or existing emoji pack when create is cooling down
                should_try_reuse = bool(fb_pack and (not is_emoji or create_rem > 25) and get_add_cooldown_remaining() <= 25)
                if should_try_reuse and fb_pack is not None:
                    added, total_count, need_new, all_items = await append_tiles_to_pack(
                        bot, uid, fb_pack.short_name, [tile], on_flood=_on_img_flood, sticker_type=stype
                    )
                    if not need_new:
                        await db.update_pack_count(fb_pack.short_name, total_count, [it.to_dict() for it in all_items] if all_items else None)
                        short_name = fb_pack.short_name
                        count = total_count
                        pack_title = fb_pack.title
                        used_existing = True
                        if is_emoji:
                            reused_note = (
                                "\nℹ️ <i>ሳይጠብቁ እንዲደርስዎት ባለው ፓክዎ ላይ ተጨምሯል!</i>"
                                if lang == "am"
                                else "\nℹ️ <i>Added to your existing pack so you didn't have to wait!</i>"
                            )

                if not used_existing:
                    pack_title, wm_note, credit_reserved = await _build_rewarded_pack_title(
                        db, settings, bot_username, uid, lang, f"{st_name} {'Emoji' if is_emoji else 'Sticker'}"
                    )
                    try:
                        short_name, count, items = await upload_new_emoji_pack(
                            bot=bot,
                            user_id=uid,
                            bot_username=bot_username,
                            title=pack_title,
                            tiles=[tile],
                            needs_repainting=False,
                            sticker_type=stype,
                            on_flood=_on_img_flood,
                            on_created=_mark_img_created,
                        )
                        pack_created = True
                    except PackRateLimitError as rl_exc:
                        if credit_reserved and not pack_created:
                            await asyncio.shield(db.release_no_wm_credit(uid))
                            credit_reserved = False
                        if rl_exc.phase == "create" and fb_pack and get_add_cooldown_remaining() <= 25:
                            added, total_count, need_new, all_items = await append_tiles_to_pack(
                                bot, uid, fb_pack.short_name, [tile], on_flood=_on_img_flood, sticker_type=stype
                            )
                            if not need_new:
                                await db.update_pack_count(fb_pack.short_name, total_count, [it.to_dict() for it in all_items] if all_items else None)
                                short_name = fb_pack.short_name
                                count = total_count
                                pack_title = fb_pack.title
                                wm_note = ""
                                used_existing = True
                                reused_note = (
                                    "\nℹ️ <i>ሳይጠብቁ እንዲደርስዎት ባለው ፓክዎ ላይ ተጨምሯል!</i>"
                                    if lang == "am"
                                    else "\nℹ️ <i>Added to your existing pack so you didn't have to wait!</i>"
                                )
                            else:
                                raise
                        else:
                            raise
                    if not used_existing:
                        await db.record_pack(
                            uid,
                            short_name,
                            pack_title,
                            "static",
                            count,
                            "created" if is_emoji else "sticker",
                            False,
                            [it.to_dict() for it in items],
                        )

                saved = await db.get_pack_by_short_name(uid, short_name)
                link_kind = "addemoji" if is_emoji else "addstickers"
                link = f"https://t.me/{link_kind}/{short_name}"
                try:
                    await status_msg.delete()
                except TelegramBadRequest:
                    pass
                kb = (
                    pack_done_kb(lang, short_name, pack_title, saved.id if saved else None, bot_username)
                    if is_emoji
                    else InlineKeyboardMarkup(
                        inline_keyboard=[
                            [
                                InlineKeyboardButton(
                                    text=tr(lang, "btn_add_emoji"),
                                    url=link,
                                ),
                                InlineKeyboardButton(
                                    text=tr(lang, "btn_new_one"),
                                    callback_data="nav:create",
                                ),
                            ]
                        ]
                    )
                )
                done_msg = (
                    f"✅ <b>{html.escape(pack_title)}</b> is ready!\n"
                    f"<blockquote>🎨 Style: <b>{st_name}</b> · {opts.emoji} "
                    f"({'Small Emoji' if is_emoji else 'Big Sticker'})\n"
                    f"🔗 {link}</blockquote>{wm_note}{reused_note}"
                    if lang == "en"
                    else f"✅ <b>{html.escape(pack_title)}</b> በስኬት ተዘጋጅቷል!\n"
                    f"<blockquote>🎨 ቅርጽ፦ <b>{IMG_STYLES[opts.style][2]}</b> · {opts.emoji} "
                    f"({'ኢሞጂ' if is_emoji else 'ስቲከር'})\n"
                    f"🔗 {link}</blockquote>{wm_note}{reused_note}"
                )
                await send_with_effect(
                    callback.message,
                    done_msg,
                    effect_id=EFFECT_CONFETTI,
                    reply_markup=kb,
                    disable_web_page_preview=True,
                )
            except PackRateLimitError as exc:
                if credit_reserved and not pack_created:
                    try:
                        await asyncio.shield(db.release_no_wm_credit(uid))
                    except Exception:
                        pass
                rl_txt, rl_kb = _format_rate_limit_msg(exc.retry_after, lang, retry_cb="ist:build")
                await _report_error(status_msg, callback.message, rl_txt, reply_markup=rl_kb)
            except BaseException as exc:
                if credit_reserved and not pack_created:
                    try:
                        await asyncio.shield(db.release_no_wm_credit(uid))
                    except Exception:
                        pass
                if not isinstance(exc, Exception):
                    raise
                logger.exception("Image sticker build failed for user %d", uid)
                await _report_error(status_msg, callback.message, tr(lang, "error_generic", err=html.escape(str(exc)[:220])))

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
            await send_alt_effect(callback.message, tr(lang, "ask_text", max_len=settings.max_text_len), reply_markup=cancel_kb(lang))
        elif action == "import":
            await db.set_pending_action(uid, "import")
            await send_alt_effect(callback.message, tr(lang, "ask_import"), reply_markup=cancel_kb(lang))
        elif action == "merge":
            packs = await db.list_packs(uid)
            await _set_merge_selection(uid, set())
            await _safe_edit_text(callback.message, tr(lang, "ask_merge_links"), reply_markup=merge_picker_kb(lang, packs, set()))
        elif action == "packs":
            packs = await db.list_packs(uid)
            if not packs:
                await _safe_edit_text(callback.message, tr(lang, "packs_empty"), reply_markup=back_menu_kb(lang))
            else:
                header = tr(lang, "packs_header", count=len(packs))
                if len(packs) >= 4:
                    items_txt = "\n".join(
                        f"• <a href='https://t.me/{'addstickers' if p.source == 'sticker' else 'addemoji'}/{p.short_name}'>{html.escape(p.title)}</a> ({p.emoji_count})"
                        for p in packs[:40]
                    )
                    if len(packs) > 40:
                        items_txt += f"\n… +{len(packs) - 40} more"
                    header += f"\n<blockquote expandable>{items_txt}</blockquote>"
                await _safe_edit_text(callback.message, header, reply_markup=packs_list_kb(lang, packs))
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
            if not await _ensure_joined_channel(bot, callback.message, uid, lang):
                await callback.answer()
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
            from .languages import LANG_PICKER_HEADER

            await callback.answer()
            await _safe_edit_text(callback.message, LANG_PICKER_HEADER, reply_markup=lang_picker_kb(prefs.lang))
            return
        elif what == "fmt":
            fmts = ["tgs", "static", "video"] if renderer.video_available else ["tgs", "static"]
            await db.update_pref(uid, "default_fmt", _cycle_key(fmts, prefs.default_fmt))
        elif what == "style":
            _, _, has_gold, _, _, _ = await _tier_info(db, settings, uid)
            allowed_styles = list(STYLES.keys()) if has_gold else [k for k in STYLES if k not in GOLD_STYLE_KEYS]
            await db.update_pref(uid, "default_style", _cycle_key(allowed_styles, prefs.default_style))
        elif what == "color":
            _, _, has_gold, _, _, _ = await _tier_info(db, settings, uid)
            allowed_colors = list(PALETTES.keys()) if has_gold else [k for k in PALETTES if k not in GOLD_COLOR_KEYS]
            await db.update_pref(uid, "default_color", _cycle_key(allowed_colors, prefs.default_color))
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
        draft = await db.get_draft(uid, msg_id=callback.message.message_id)
        if not draft:
            await callback.answer(tr(prefs.lang, "no_active_draft"), show_alert=True)
            return
        kind = callback.data.split(":", 1)[1]
        lang = prefs.lang
        await callback.answer()

        if kind == "style":
            _, _, has_gold, _, _, _ = await _tier_info(db, settings, uid)
            await _safe_edit_markup(callback.message, tr(lang, "pick_style"), style_picker_kb(lang, draft.style, has_gold=has_gold))
        elif kind == "color":
            _, _, has_gold, _, _, _ = await _tier_info(db, settings, uid)
            await _safe_edit_markup(callback.message, tr(lang, "pick_color"), color_picker_kb(lang, draft.color, has_gold=has_gold))
        elif kind == "font":
            await _safe_edit_markup(callback.message, tr(lang, "pick_font"), font_picker_kb(lang, draft.font, draft.text))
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
        mid = callback.message.message_id
        draft = await db.get_draft(uid, msg_id=mid)
        if not draft:
            await callback.answer(tr(prefs.lang, "no_active_draft"), show_alert=True)
            return
        if _limiter.check_cooldown("txt_step", uid, 0.45) > 0:
            await callback.answer("⏳", show_alert=False)
            return
        _, field, direction = callback.data.split(":", 2)
        delta = 1 if direction == "next" else -1
        d = dict(draft.__dict__)

        def _shift(keys: list[str], cur: str) -> str:
            idx = keys.index(cur) if cur in keys else 0
            return keys[(idx + delta) % len(keys)]

        if field == "font":
            d["font"] = _shift(font_keys_for_text(draft.text), draft.font)
        elif field == "color":
            _, _, has_gold, _, _, _ = await _tier_info(db, settings, uid)
            c_keys = list(PALETTES.keys()) if has_gold else [k for k in PALETTES if k not in GOLD_COLOR_KEYS]
            d["color"] = _shift(c_keys, draft.color)
        elif field == "style":
            _, _, has_gold, _, _, _ = await _tier_info(db, settings, uid)
            s_keys = list(STYLES.keys()) if has_gold else [k for k in STYLES if k not in GOLD_STYLE_KEYS]
            d["style"] = _shift(s_keys, draft.style)
        elif field == "anim":
            new_anim = _shift(list(ANIMATIONS.keys()), draft.animation)
            d["animation"] = new_anim
            # Instant automatic format selection: 🚫 None -> crisp Static PNG, any anim -> 60fps TGS!
            d["fmt"] = "static" if new_anim == "none" else "tgs"

        updated = RenderOptions(**d)
        await callback.answer()
        await db.save_draft(uid, updated, msg_id=mid)
        sent = await _send_or_update_preview(callback.message, renderer, prefs.lang, updated, edit_existing=True, uid=uid)
        if sent and sent.message_id != mid:
            db.bind_draft_mem(uid, sent.message_id, updated)
            await db.save_draft(uid, updated, msg_id=sent.message_id)
            await _migrate_pending_msg(uid, mid, sent.message_id)

    @router.callback_query(F.data.startswith("set:"))
    async def cb_set(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        mid = callback.message.message_id
        draft = await db.get_draft(uid, msg_id=mid)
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
        has_gold_flag = True
        if field == "style" and value in STYLES:
            if value in GOLD_STYLE_KEYS:
                _, _, has_gold_flag, _, _, _ = await _tier_info(db, settings, uid)
                if not has_gold_flag:
                    await callback.answer(
                        f"🔒 {GOLD_INVITES} ጓደኞችን ይጋብዙና ይህን ልዩ ቅርጽ ይክፈቱ! (/invite)"
                        if prefs.lang == "am"
                        else f"🔒 Invite {GOLD_INVITES} friends to unlock this exclusive style! (/invite)",
                        show_alert=True,
                    )
                    return
            d["style"] = value
        elif field == "color" and value in PALETTES:
            if value in GOLD_COLOR_KEYS:
                _, _, has_gold_flag, _, _, _ = await _tier_info(db, settings, uid)
                if not has_gold_flag:
                    await callback.answer(
                        f"🔒 {GOLD_INVITES} ጓደኞችን ይጋብዙና ይህን ልዩ ቀለም ይክፈቱ! (/invite)"
                        if prefs.lang == "am"
                        else f"🔒 Invite {GOLD_INVITES} friends to unlock this exclusive color! (/invite)",
                        show_alert=True,
                    )
                    return
            d["color"] = value
        elif field == "font" and value in FONTS:
            d["font"] = value
        elif field == "fmt" and value in ("tgs", "static", "video"):
            d["fmt"] = value
        elif field == "anim" and value in ANIMATIONS:
            d["animation"] = value
            d["fmt"] = "static" if value == "none" else "tgs"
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
        await db.save_draft(uid, updated, msg_id=mid)
        await callback.answer("✓")

        # Keep the current picker open so users can preview & compare options right in place!
        lang = prefs.lang
        keep_cap: str | None = None
        keep_kb = None
        if field == "style":
            _, _, has_gold_flag, _, _, _ = await _tier_info(db, settings, uid)
            keep_cap = tr(lang, "pick_style")
            keep_kb = style_picker_kb(lang, updated.style, has_gold=has_gold_flag)
        elif field == "color":
            _, _, has_gold_flag, _, _, _ = await _tier_info(db, settings, uid)
            keep_cap = tr(lang, "pick_color")
            keep_kb = color_picker_kb(lang, updated.color, has_gold=has_gold_flag)
        elif field == "font":
            keep_cap = tr(lang, "pick_font")
            keep_kb = font_picker_kb(lang, updated.font, updated.text)
        elif field == "fmt":
            keep_cap = tr(lang, "pick_fmt")
            keep_kb = fmt_picker_kb(lang, updated.fmt, renderer.video_available)
        elif field == "anim":
            keep_cap = tr(lang, "pick_anim")
            keep_kb = anim_picker_kb(lang, updated.animation)
        elif field == "mode":
            keep_cap = tr(lang, "pick_mode")
            keep_kb = mode_picker_kb(lang, updated.mode)
        elif field == "tiles":
            keep_cap = tr(lang, "pick_tiles")
            keep_kb = tiles_picker_kb(lang, updated.tiles, settings.max_tiles_banner)
        elif field == "append":
            packs = await db.list_packs(uid)
            keep_cap = tr(lang, "pick_append")
            keep_kb = append_picker_kb(lang, packs, updated.append_pack_name)

        sent = await _send_or_update_preview(
            callback.message,
            renderer,
            lang,
            updated,
            edit_existing=True,
            uid=uid,
            caption_override=keep_cap,
            reply_markup_override=keep_kb,
        )
        if sent and sent.message_id != mid:
            db.bind_draft_mem(uid, sent.message_id, updated)
            await db.save_draft(uid, updated, msg_id=sent.message_id)
            await _migrate_pending_msg(uid, mid, sent.message_id)

    @router.callback_query(F.data.startswith("tog:"))
    async def cb_toggle(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        mid = callback.message.message_id
        draft = await db.get_draft(uid, msg_id=mid)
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
        await db.save_draft(uid, updated, msg_id=mid)
        await callback.answer("✓")
        sent = await _send_or_update_preview(callback.message, renderer, prefs.lang, updated, edit_existing=True, uid=uid)
        if sent and sent.message_id != mid:
            db.bind_draft_mem(uid, sent.message_id, updated)
            await db.save_draft(uid, updated, msg_id=sent.message_id)
            await _migrate_pending_msg(uid, mid, sent.message_id)

    @router.callback_query(F.data.startswith("ask:"))
    async def cb_ask(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        mid = callback.message.message_id
        what = callback.data.split(":", 1)[1]
        await callback.answer()
        if what == "hex":
            await db.set_pending_action(uid, f"hex:{mid}")
            await send_alt_effect(callback.message, tr(prefs.lang, "ask_hex"), reply_markup=cancel_kb(prefs.lang))
        elif what == "text":
            await db.set_pending_action(uid, f"edit_text:{mid}")
            await send_alt_effect(callback.message, tr(prefs.lang, "ask_edit_text", max_len=settings.max_text_len), reply_markup=cancel_kb(prefs.lang))
        elif what == "title":
            await db.set_pending_action(uid, f"title:{mid}")
            await send_alt_effect(callback.message, tr(prefs.lang, "ask_pack_title"), reply_markup=cancel_kb(prefs.lang))

    @router.callback_query(F.data == "act:studio")
    async def cb_studio(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        draft = await db.get_draft(uid, msg_id=callback.message.message_id)
        if not draft:
            await callback.answer(tr(prefs.lang, "no_active_draft"), show_alert=True)
            return
        await callback.answer()
        await _safe_edit_markup(
            callback.message,
            _format_preview_caption(prefs.lang, draft, renderer.estimate_count(draft)),
            studio_kb(prefs.lang, draft, renderer.video_available),
        )

    # ---------- Coordinated 1-Tap Channel Pack (7 matching brand badges) ----------
    CHANNEL_PACK_WORDS = ("LIVE", "NEW", "SALE", "PRICE", "DM", "FREE", "VIP")

    def _render_channel_pack_assets(base_opts: RenderOptions):
        from .renderer import RenderResult

        tiles = []
        sticker_fmt = "static"
        needs_repaint = False
        for word in CHANNEL_PACK_WORDS:
            w_font = default_font_for_text(word, base_opts.font)
            w_opts = RenderOptions(
                **{
                    **base_opts.__dict__,
                    "text": word,
                    "mode": "badge",
                    "font": w_font,
                    "lines": 1,
                    "tiles": 1,
                    "unique_letters": False,
                    "template_fx": "",
                }
            )
            sub = renderer.render_pack_assets(w_opts)
            if sub.tiles:
                tiles.append(sub.tiles[0])
                sticker_fmt = sub.sticker_format
                needs_repaint = needs_repaint or sub.needs_repainting
        return RenderResult(
            tiles=tiles,
            preview_bytes=b"",
            preview_is_gif=False,
            needs_repainting=needs_repaint,
            sticker_format=sticker_fmt,
            tile_count=len(tiles),
            width_tiles=len(tiles),
            height_tiles=1,
        )

    @router.callback_query(F.data == "act:chpack")
    async def cb_channel_pack(callback: CallbackQuery, bot: Bot) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        lang = prefs.lang
        draft = await db.get_draft(uid, msg_id=callback.message.message_id)
        if not draft:
            await callback.answer(tr(lang, "no_active_draft"), show_alert=True)
            return

        wait_b = _limiter.check_cooldown("build", uid, 15.0)
        if wait_b > 0:
            await callback.answer(
                f"⏳ እባክዎ {wait_b:.0f} ሰከንድ ይጠብቁ!" if lang == "am" else f"⏳ Please wait {wait_b:.0f}s before building another pack.",
                show_alert=True,
            )
            return
        await callback.answer("🔥")
        if not await _ensure_joined_channel(bot, callback.message, uid, lang):
            return

        total_w = len(CHANNEL_PACK_WORDS)
        est_fmt = renderer.resolve_format(draft)
        est_repaint = bool(STYLES.get(draft.style, STYLES["pill"]).needs_repainting)
        fb_pre = None
        create_rem = get_create_cooldown_remaining()
        if create_rem > 25:
            fb_pre = await _find_fallback_pack(
                db, uid, sticker_type="custom_emoji", needs_repainting=est_repaint,
                needed_slots=total_w, preferred_format=est_fmt,
            )
            if not fb_pre or get_add_cooldown_remaining() > 25:
                rl_txt, rl_kb = _format_rate_limit_msg(create_rem, lang, retry_cb="act:chpack")
                rl_msg = await callback.message.answer(rl_txt, reply_markup=rl_kb)
                db.bind_draft_mem(uid, rl_msg.message_id, draft)
                await db.save_draft(uid, draft, msg_id=rl_msg.message_id)
                return

        status_msg = await callback.message.answer(
            tr(lang, "rendering", bar=_progress_bar(0, total_w), done=0, total=total_w)
        )
        credit_reserved = False
        pack_created = False
        created_short_name = ""
        res = None
        res_fmt = est_fmt
        res_repaint = est_repaint
        base_label = (draft.pack_title or "Channel Pack").strip()[:32]
        pack_title = f"{base_label} Pack" if base_label.lower() != "channel pack" else "Channel Pack"
        words_list = " · ".join(CHANNEL_PACK_WORDS)
        extra_note_words = (
            f"\n🔥 <b>የተካተቱት:</b> <code>{words_list}</code>"
            if lang == "am"
            else f"\n🔥 <b>Included:</b> <code>{words_list}</code>"
        )
        _refund_credit_once = _make_credit_refunder(db, uid, lambda: credit_reserved and not pack_created)

        try:
            async with _limiter.render_semaphore:
                res = await asyncio.to_thread(_render_channel_pack_assets, draft)
            if not res.tiles:
                raise RuntimeError("Could not render channel pack tiles.")
            res_fmt = res.sticker_format
            res_repaint = res.needs_repainting
            await status_msg.edit_text(
                tr(lang, "uploading", bar=_progress_bar(0, res.tile_count), done=0, total=res.tile_count)
            )
            on_prog = _make_throttled_progress(status_msg, lang, "uploading", min_interval=2.0)

            async def on_flood(sec: int) -> None:
                try:
                    await status_msg.edit_text(tr(lang, "flood_wait", sec=sec))
                except Exception:
                    pass

            async def _finish_cp_appended(target_short: str, added_n: int, total_n: int, all_items_list) -> None:
                await db.update_pack_count(target_short, total_n, [it.to_dict() for it in all_items_list] if all_items_list else None)
                existing_pk = await db.get_pack_by_short_name(uid, target_short)
                note = (
                    "\n\nℹ️ <i>ሳይጠብቁ ወዲያውኑ እንዲደርስዎት ባለው ፓክዎ ላይ ተጨምሯል!</i>"
                    if lang == "am"
                    else "\n\nℹ️ <i>Added to your existing pack so you didn't have to wait!</i>"
                )
                try:
                    await status_msg.delete()
                except TelegramBadRequest:
                    pass
                await send_with_effect(
                    callback.message,
                    tr(
                        lang,
                        "appended_ok",
                        added=added_n,
                        title=html.escape(existing_pk.title if existing_pk else target_short),
                        count=total_n,
                        link=f"https://t.me/addemoji/{target_short}",
                    )
                    + extra_note_words
                    + note,
                    effect_id=EFFECT_CONFETTI,
                    reply_markup=pack_done_kb(
                        lang,
                        target_short,
                        existing_pk.title if existing_pk else target_short,
                        existing_pk.id if existing_pk else None,
                        bot_username,
                    ),
                    disable_web_page_preview=True,
                )

            if get_create_cooldown_remaining() > 25:
                fb_pack = fb_pre or await _find_fallback_pack(
                    db, uid, sticker_type="custom_emoji", needs_repainting=res.needs_repainting,
                    needed_slots=len(res.tiles), preferred_format=res.sticker_format,
                )
                if fb_pack and get_add_cooldown_remaining() <= 25:
                    added, total_count, need_new, all_items = await append_tiles_to_pack(
                        bot, uid, fb_pack.short_name, res.tiles, on_progress=on_prog, on_flood=on_flood
                    )
                    if not need_new:
                        await _finish_cp_appended(fb_pack.short_name, added, total_count, all_items)
                        return
                raise PackRateLimitError(get_create_cooldown_remaining(), "create")

            def _mark_cp_created(name: str) -> None:
                nonlocal pack_created, created_short_name
                pack_created = True
                created_short_name = name

            pack_title, wm_note, credit_reserved = await _build_rewarded_pack_title(
                db, settings, bot_username, uid, lang, pack_title
            )
            try:
                short_name, count, items = await upload_new_emoji_pack(
                    bot=bot,
                    user_id=uid,
                    bot_username=bot_username,
                    title=pack_title,
                    tiles=res.tiles,
                    needs_repainting=res.needs_repainting,
                    on_progress=on_prog,
                    on_flood=on_flood,
                    on_created=_mark_cp_created,
                )
            except PackRateLimitError as rl_exc:
                await _refund_credit_once()
                if rl_exc.phase == "create" and get_add_cooldown_remaining() <= 25:
                    fb_pack = await _find_fallback_pack(
                        db, uid, sticker_type="custom_emoji", needs_repainting=res.needs_repainting,
                        needed_slots=len(res.tiles), preferred_format=res.sticker_format,
                    )
                    if fb_pack:
                        added, total_count, need_new, all_items = await append_tiles_to_pack(
                            bot, uid, fb_pack.short_name, res.tiles, on_progress=on_prog, on_flood=on_flood
                        )
                        if not need_new:
                            await _finish_cp_appended(fb_pack.short_name, added, total_count, all_items)
                            return
                raise
            pack_created = True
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
            fmt_label = _fmt_display(lang, "static" if res.sticker_format == "static" else ("video" if res.sticker_format == "video" else "tgs"))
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
                    repaint_tag="",
                    link=f"https://t.me/addemoji/{short_name}",
                )
                + extra_note_words
                + wm_note,
                effect_id=EFFECT_CONFETTI,
                reply_markup=pack_done_kb(lang, short_name, pack_title, saved.id if saved else None, bot_username),
                disable_web_page_preview=True,
            )
        except PackRateLimitError as exc:
            try:
                await _refund_credit_once()
            except Exception:
                pass
            if exc.phase == "add" and exc.short_name and exc.uploaded > 0 and not pack_created:
                try:
                    existing_fb = await db.get_pack_by_short_name(uid, exc.short_name)
                    new_cnt = (existing_fb.emoji_count if existing_fb else 0) + exc.uploaded
                    await db.update_pack_count(exc.short_name, new_cnt)
                except Exception:
                    pass
                partial_msg = (
                    f"✅ <b>{exc.uploaded} ኢሞጂዎች ወደ ፓክዎ ተጨምረዋል!</b>\n🔗 https://t.me/addemoji/{exc.short_name}\n\n"
                    if lang == "am"
                    else f"✅ <b>{exc.uploaded} emoji(s) added to your pack!</b>\n🔗 https://t.me/addemoji/{exc.short_name}\n\n"
                )
                rl_txt, rl_kb = _format_rate_limit_msg(exc.retry_after, lang)
                await _report_error(status_msg, callback.message, partial_msg + rl_txt, reply_markup=rl_kb)
                return
            if pack_created and created_short_name:
                saved_cnt = max(int(exc.uploaded or 0), min(len(res.tiles) if res else total_w, 50))
                try:
                    await db.record_pack(uid, created_short_name, pack_title, res_fmt, saved_cnt, "created", res_repaint, [])
                except Exception:
                    pass
                partial_msg = (
                    f"✅ <b>ፓኩ በከፊል ተፈጥሯል!</b>\n🔗 https://t.me/addemoji/{created_short_name}\n\n"
                    if lang == "am"
                    else f"✅ <b>Pack started!</b>\n🔗 https://t.me/addemoji/{created_short_name}\n\n"
                )
                rl_txt, rl_kb = _format_rate_limit_msg(exc.retry_after, lang)
                await _report_error(status_msg, callback.message, partial_msg + rl_txt, reply_markup=rl_kb)
                return
            rl_txt, rl_kb = _format_rate_limit_msg(exc.retry_after, lang, retry_cb="act:chpack")
            rl_msg = await _report_error(status_msg, callback.message, rl_txt, reply_markup=rl_kb)
            if rl_msg:
                db.bind_draft_mem(uid, rl_msg.message_id, draft)
                await db.save_draft(uid, draft, msg_id=rl_msg.message_id)
        except BaseException as exc:
            try:
                await _refund_credit_once()
            except Exception:
                pass
            if not isinstance(exc, Exception):
                raise
            logger.exception("Channel pack failed for user %d", uid)
            await _report_error(status_msg, callback.message, tr(lang, "error_generic", err=html.escape(str(exc)[:180])))

    # ---------- Build & Confirm Custom Emoji Pack ----------
    @router.callback_query(F.data == "act:build")
    async def cb_build(callback: CallbackQuery, bot: Bot) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        lang = prefs.lang
        draft = await db.get_draft(uid, msg_id=callback.message.message_id)
        if not draft:
            await callback.answer(tr(lang, "no_active_draft"), show_alert=True)
            return

        wait_b = _limiter.check_cooldown("build", uid, 15.0)
        if wait_b > 0:
            await callback.answer(
                f"⏳ እባክዎ {wait_b:.0f} ሰከንድ ይጠብቁ!" if lang == "am" else f"⏳ Please wait {wait_b:.0f}s before building another pack.",
                show_alert=True,
            )
            return
        await callback.answer("⏳")
        if not await _ensure_joined_channel(bot, callback.message, uid, lang):
            return
        est = renderer.estimate_count(draft)
        status_msg = await callback.message.answer(tr(lang, "rendering", bar=_progress_bar(0, est), done=0, total=est))

        credit_reserved = False
        pack_created = False
        created_short_name = ""
        pack_title = draft.pack_title or draft.text
        res_fmt = "static"
        res_repaint = False
        _refund_credit_once = _make_credit_refunder(db, uid, lambda: credit_reserved and not pack_created)
        try:
            async with _limiter.render_semaphore:
                res = await asyncio.to_thread(renderer.render_pack_assets, draft)
            res_fmt = res.sticker_format
            res_repaint = res.needs_repainting
            await status_msg.edit_text(tr(lang, "uploading", bar=_progress_bar(0, res.tile_count), done=0, total=res.tile_count))

            on_prog = _make_throttled_progress(status_msg, lang, "uploading", min_interval=2.0)

            async def on_flood(sec: int) -> None:
                try:
                    await status_msg.edit_text(tr(lang, "flood_wait", sec=sec))
                except Exception:
                    pass

            fmt_label = _fmt_display(lang, "static" if res.sticker_format == "static" else ("video" if res.sticker_format == "video" else "tgs"))

            async def _finish_appended(target_short: str, added_n: int, total_n: int, all_items_list, extra_note: str = "") -> None:
                await db.update_pack_count(target_short, total_n, [it.to_dict() for it in all_items_list] if all_items_list else None)
                existing_pk = await db.get_pack_by_short_name(uid, target_short)
                try:
                    await status_msg.delete()
                except TelegramBadRequest:
                    pass
                await send_with_effect(
                    callback.message,
                    tr(
                        lang,
                        "appended_ok",
                        added=added_n,
                        title=html.escape(existing_pk.title if existing_pk else target_short),
                        count=total_n,
                        link=f"https://t.me/addemoji/{target_short}",
                    )
                    + extra_note,
                    effect_id=EFFECT_CONFETTI,
                    reply_markup=pack_done_kb(
                        lang,
                        target_short,
                        existing_pk.title if existing_pk else target_short,
                        existing_pk.id if existing_pk else None,
                        bot_username,
                    ),
                    disable_web_page_preview=True,
                )

            if draft.append_pack_name:
                added, total_count, need_new, all_items = await append_tiles_to_pack(
                    bot, uid, draft.append_pack_name, res.tiles, on_progress=on_prog, on_flood=on_flood
                )
                if not need_new:
                    await _finish_appended(draft.append_pack_name, added, total_count, all_items)
                    return
                await status_msg.edit_text(tr(lang, "pack_full_new"))

            # If createNewStickerSet is currently cooling down, skip waiting by auto-appending to user's own compatible pack!
            create_rem = get_create_cooldown_remaining()
            if create_rem > 25:
                fb_pack = await _find_fallback_pack(
                    db, uid, sticker_type="custom_emoji", needs_repainting=res.needs_repainting,
                    needed_slots=len(res.tiles), preferred_format=res.sticker_format,
                )
                if fb_pack and get_add_cooldown_remaining() <= 25:
                    added, total_count, need_new, all_items = await append_tiles_to_pack(
                        bot, uid, fb_pack.short_name, res.tiles, on_progress=on_prog, on_flood=on_flood
                    )
                    if not need_new:
                        note = (
                            "\n\nℹ️ <i>ሳይጠብቁ ወዲያውኑ እንዲደርስዎት ባለው ፓክዎ ላይ ተጨምሯል!</i>"
                            if lang == "am"
                            else "\n\nℹ️ <i>Added to your existing pack so you didn't have to wait!</i>"
                        )
                        await _finish_appended(fb_pack.short_name, added, total_count, all_items, note)
                        return
                raise PackRateLimitError(create_rem, "create")

            def _mark_build_created(name: str) -> None:
                nonlocal pack_created, created_short_name
                pack_created = True
                created_short_name = name

            pack_title, wm_note, credit_reserved = await _build_rewarded_pack_title(
                db, settings, bot_username, uid, lang, draft.pack_title or draft.text
            )
            try:
                short_name, count, items = await upload_new_emoji_pack(
                    bot=bot,
                    user_id=uid,
                    bot_username=bot_username,
                    title=pack_title,
                    tiles=res.tiles,
                    needs_repainting=res.needs_repainting,
                    on_progress=on_prog,
                    on_flood=on_flood,
                    on_created=_mark_build_created,
                )
            except PackRateLimitError as rl_exc:
                await _refund_credit_once()
                if rl_exc.phase == "create" and get_add_cooldown_remaining() <= 25:
                    fb_pack = await _find_fallback_pack(
                        db, uid, sticker_type="custom_emoji", needs_repainting=res.needs_repainting,
                        needed_slots=len(res.tiles), preferred_format=res.sticker_format,
                    )
                    if fb_pack:
                        added, total_count, need_new, all_items = await append_tiles_to_pack(
                            bot, uid, fb_pack.short_name, res.tiles, on_progress=on_prog, on_flood=on_flood
                        )
                        if not need_new:
                            note = (
                                "\n\nℹ️ <i>ሳይጠብቁ ወዲያውኑ እንዲደርስዎት ባለው ፓክዎ ላይ ተጨምሯል!</i>"
                                if lang == "am"
                                else "\n\nℹ️ <i>Added to your existing pack so you didn't have to wait!</i>"
                            )
                            await _finish_appended(fb_pack.short_name, added, total_count, all_items, note)
                            return
                raise
            pack_created = True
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
                )
                + wm_note,
                effect_id=EFFECT_CONFETTI,
                reply_markup=pack_done_kb(lang, short_name, pack_title, saved.id if saved else None, bot_username),
                disable_web_page_preview=True,
            )
        except PackRateLimitError as exc:
            try:
                await _refund_credit_once()
            except Exception:
                pass
            if exc.phase == "add" and exc.short_name and exc.uploaded > 0 and not pack_created:
                try:
                    existing_fb = await db.get_pack_by_short_name(uid, exc.short_name)
                    new_cnt = (existing_fb.emoji_count if existing_fb else 0) + exc.uploaded
                    await db.update_pack_count(exc.short_name, new_cnt)
                except Exception:
                    pass
                partial_msg = (
                    f"✅ <b>{exc.uploaded} ኢሞጂዎች ወደ ፓክዎ ተጨምረዋል!</b>\n🔗 https://t.me/addemoji/{exc.short_name}\n\n"
                    if lang == "am"
                    else f"✅ <b>{exc.uploaded} emoji(s) added to your pack!</b>\n🔗 https://t.me/addemoji/{exc.short_name}\n\n"
                )
                rl_txt, rl_kb = _format_rate_limit_msg(exc.retry_after, lang)
                await _report_error(status_msg, callback.message, partial_msg + rl_txt, reply_markup=rl_kb)
                return
            if pack_created and created_short_name:
                saved_cnt = max(int(exc.uploaded or 0), min(len(res.tiles), 50))
                try:
                    await db.record_pack(uid, created_short_name, pack_title, res_fmt, saved_cnt, "created", res_repaint, [])
                except Exception:
                    pass
                partial_msg = (
                    f"✅ <b>ፓኩ በከፊል ተፈጥሯል!</b>\n🔗 https://t.me/addemoji/{created_short_name}\n\n"
                    if lang == "am"
                    else f"✅ <b>Pack started!</b>\n🔗 https://t.me/addemoji/{created_short_name}\n\n"
                )
                rl_txt, rl_kb = _format_rate_limit_msg(exc.retry_after, lang)
                await _report_error(status_msg, callback.message, partial_msg + rl_txt, reply_markup=rl_kb)
                return
            rl_txt, rl_kb = _format_rate_limit_msg(exc.retry_after, lang, retry_cb="act:build")
            await _report_error(status_msg, callback.message, rl_txt, reply_markup=rl_kb)
        except BaseException as exc:
            try:
                await _refund_credit_once()
            except Exception:
                pass
            if not isinstance(exc, Exception):
                raise
            logger.exception("Pack build failed for user %d", uid)
            await _report_error(
                status_msg,
                callback.message,
                tr(lang, "error_generic", err=html.escape(str(exc)[:220])),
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
        pending_img = await db.get_pending_action(uid)
        fid = (
            ImageDraftOptions.from_json(pending_img.split(":", 1)[1]).photo_file_id
            if (pending_img and (pending_img.startswith("img_studio:") or pending_img.startswith("img_caption:")))
            else ""
        )
        raw_bytes = await ensure_user_image_bytes(bot, uid, fid)
        if not raw_bytes:
            await callback.answer(tr(lang, "no_active_draft"), show_alert=True)
            return

        if _limiter.check_cooldown("build", uid, 15.0) > 0:
            await callback.answer(
                "⏳ ትንሽ ጠብቀው ይሞክሩ!" if lang == "am" else "⏳ Please wait a few seconds before building another pack.",
                show_alert=True,
            )
            return
        if not await _ensure_joined_channel(bot, callback.message, uid, lang):
            await callback.answer()
            return
        _, cols_s, rows_s = callback.data.split(":")
        cols, rows = int(cols_s), int(rows_s)
        retry_cb = f"img:{cols}:{rows}"
        await callback.answer("⏳")

        status_msg = await callback.message.answer(tr(lang, "photo_splitting", cols=cols, rows=rows))
        credit_reserved = False
        pack_created = False
        created_short_name = ""
        pack_title = f"Photo Grid {cols}x{rows}"
        _refund_credit_once = _make_credit_refunder(db, uid, lambda: credit_reserved and not pack_created)
        try:
            async with _limiter.render_semaphore:
                res = await asyncio.to_thread(renderer.split_image_to_tiles, raw_bytes, cols, rows)

            on_prog = _make_throttled_progress(status_msg, lang, "uploading", min_interval=2.0)

            async def on_flood(sec: int) -> None:
                try:
                    await status_msg.edit_text(tr(lang, "flood_wait", sec=sec))
                except Exception:
                    pass

            fb_pack = await _find_fallback_pack(
                db, uid, sticker_type="custom_emoji", needs_repainting=False,
                needed_slots=len(res.tiles), preferred_format="static",
            )
            create_rem = get_create_cooldown_remaining()
            if create_rem > 25:
                if fb_pack and get_add_cooldown_remaining() <= 25:
                    added, total_count, need_new, all_items = await append_tiles_to_pack(
                        bot, uid, fb_pack.short_name, res.tiles, on_progress=on_prog, on_flood=on_flood
                    )
                    if not need_new:
                        await db.update_pack_count(fb_pack.short_name, total_count, [it.to_dict() for it in all_items] if all_items else None)
                        await db.set_pending_action(uid, None)
                        try:
                            await status_msg.delete()
                        except TelegramBadRequest:
                            pass
                        note = (
                            "\n\nℹ️ <i>ሳይጠብቁ ወዲያውኑ እንዲደርስዎት ባለው ፓክዎ ላይ ተጨምሯል!</i>"
                            if lang == "am"
                            else "\n\nℹ️ <i>Added to your existing pack so you didn't have to wait!</i>"
                        )
                        await send_with_effect(
                            callback.message,
                            tr(lang, "appended_ok", added=added, title=html.escape(fb_pack.title), count=total_count, link=f"https://t.me/addemoji/{fb_pack.short_name}") + note,
                            effect_id=EFFECT_CONFETTI,
                            reply_markup=pack_done_kb(lang, fb_pack.short_name, fb_pack.title, fb_pack.id, bot_username),
                            disable_web_page_preview=True,
                        )
                        return
                raise PackRateLimitError(create_rem, "create")

            def _mark_split_created(name: str) -> None:
                nonlocal pack_created, created_short_name
                pack_created = True
                created_short_name = name

            pack_title, wm_note, credit_reserved = await _build_rewarded_pack_title(
                db, settings, bot_username, uid, lang, f"Photo Grid {cols}x{rows}"
            )
            try:
                short_name, count, items = await upload_new_emoji_pack(
                    bot=bot,
                    user_id=uid,
                    bot_username=bot_username,
                    title=pack_title,
                    tiles=res.tiles,
                    needs_repainting=False,
                    on_progress=on_prog,
                    on_flood=on_flood,
                    on_created=_mark_split_created,
                )
            except PackRateLimitError as rl_exc:
                await _refund_credit_once()
                if rl_exc.phase == "create" and fb_pack and get_add_cooldown_remaining() <= 25:
                    added, total_count, need_new, all_items = await append_tiles_to_pack(
                        bot, uid, fb_pack.short_name, res.tiles, on_progress=on_prog, on_flood=on_flood
                    )
                    if not need_new:
                        await db.update_pack_count(fb_pack.short_name, total_count, [it.to_dict() for it in all_items] if all_items else None)
                        await db.set_pending_action(uid, None)
                        try:
                            await status_msg.delete()
                        except TelegramBadRequest:
                            pass
                        note = (
                            "\n\nℹ️ <i>ሳይጠብቁ ወዲያውኑ እንዲደርስዎት ባለው ፓክዎ ላይ ተጨምሯል!</i>"
                            if lang == "am"
                            else "\n\nℹ️ <i>Added to your existing pack so you didn't have to wait!</i>"
                        )
                        await send_with_effect(
                            callback.message,
                            tr(lang, "appended_ok", added=added, title=html.escape(fb_pack.title), count=total_count, link=f"https://t.me/addemoji/{fb_pack.short_name}") + note,
                            effect_id=EFFECT_CONFETTI,
                            reply_markup=pack_done_kb(lang, fb_pack.short_name, fb_pack.title, fb_pack.id, bot_username),
                            disable_web_page_preview=True,
                        )
                        return
                raise
            pack_created = True
            await db.record_pack(uid, short_name, pack_title, "static", count, "created", False, [it.to_dict() for it in items])
            await db.set_pending_action(uid, None)
            saved = await db.get_pack_by_short_name(uid, short_name)
            try:
                await status_msg.delete()
            except TelegramBadRequest:
                pass
            await send_with_effect(
                callback.message,
                tr(lang, "created_ok", title=html.escape(pack_title), count=count, fmt=tr(lang, "fmt_static"), repaint_tag="", link=f"https://t.me/addemoji/{short_name}") + wm_note,
                effect_id=EFFECT_CONFETTI,
                reply_markup=pack_done_kb(lang, short_name, pack_title, saved.id if saved else None, bot_username),
                disable_web_page_preview=True,
            )
        except PackRateLimitError as exc:
            try:
                await _refund_credit_once()
            except Exception:
                pass
            if exc.phase == "add" and exc.short_name and exc.uploaded > 0 and not pack_created:
                try:
                    existing_fb = await db.get_pack_by_short_name(uid, exc.short_name)
                    new_cnt = (existing_fb.emoji_count if existing_fb else 0) + exc.uploaded
                    await db.update_pack_count(exc.short_name, new_cnt)
                except Exception:
                    pass
                partial_msg = (
                    f"✅ <b>{exc.uploaded} ኢሞጂዎች ወደ ፓክዎ ተጨምረዋል!</b>\n🔗 https://t.me/addemoji/{exc.short_name}\n\n"
                    if lang == "am"
                    else f"✅ <b>{exc.uploaded} emoji(s) added to your pack!</b>\n🔗 https://t.me/addemoji/{exc.short_name}\n\n"
                )
                rl_txt, rl_kb = _format_rate_limit_msg(exc.retry_after, lang)
                await _report_error(status_msg, callback.message, partial_msg + rl_txt, reply_markup=rl_kb)
                return
            if pack_created and created_short_name:
                saved_cnt = max(int(exc.uploaded or 0), min(len(res.tiles), 50))
                try:
                    await db.record_pack(uid, created_short_name, pack_title, "static", saved_cnt, "created", False, [])
                except Exception:
                    pass
                partial_msg = (
                    f"✅ <b>ፓኩ በከፊል ተፈጥሯል!</b>\n🔗 https://t.me/addemoji/{created_short_name}\n\n"
                    if lang == "am"
                    else f"✅ <b>Pack started!</b>\n🔗 https://t.me/addemoji/{created_short_name}\n\n"
                )
                rl_txt, rl_kb = _format_rate_limit_msg(exc.retry_after, lang)
                await _report_error(status_msg, callback.message, partial_msg + rl_txt, reply_markup=rl_kb)
                return
            rl_txt, rl_kb = _format_rate_limit_msg(exc.retry_after, lang, retry_cb=retry_cb)
            await _report_error(status_msg, callback.message, rl_txt, reply_markup=rl_kb)
        except BaseException as exc:
            try:
                await _refund_credit_once()
            except Exception:
                pass
            if not isinstance(exc, Exception):
                raise
            logger.exception("Image split failed for user %d", uid)
            await _report_error(
                status_msg,
                callback.message,
                tr(lang, "error_generic", err=html.escape(str(exc)[:220])),
                reply_markup=back_menu_kb(lang),
            )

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
        link_kind = "addstickers" if pack.source == "sticker" else "addemoji"
        detail_txt = tr(
            prefs.lang,
            "pack_detail",
            title=html.escape(pack.title),
            short_name=pack.short_name,
            count=pack.emoji_count,
            fmt=pack.sticker_format,
            source=pack.source,
            repaint_tag=repaint_tag,
        ).replace("/addemoji/", f"/{link_kind}/")
        await _safe_edit_text(
            callback.message,
            detail_txt,
            reply_markup=pack_detail_kb(prefs.lang, pack),
        )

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
            sent_msg = await callback.message.answer(text, entities=entities, parse_mode=None)
            kept_custom = any(
                getattr(e, "type", "") == "custom_emoji"
                for e in (getattr(sent_msg, "entities", None) or ())
            )
            if not kept_custom:
                try:
                    await sent_msg.delete()
                except Exception:
                    pass
                pack_url = f"https://t.me/addemoji/{pack.short_name}"
                note_kb = InlineKeyboardMarkup(
                    inline_keyboard=[
                        [InlineKeyboardButton(text=tr(prefs.lang, "btn_add_emoji"), url=pack_url)]
                    ]
                )
                msg_txt = (
                    f"✨ <b>{html.escape(pack.title)}</b>\n"
                    "ትክክለኛዎቹን የሚንቀሳቀሱ ኢሞጂዎች ለማየት እና ለመጨመር ከታች ያለውን በተን ይንኩ 👇"
                    if prefs.lang == "am"
                    else f"✨ <b>{html.escape(pack.title)}</b>\n"
                    "Tap the button below to preview and add the real animated emojis 👇"
                )
                await callback.message.answer(msg_txt, reply_markup=note_kb, disable_web_page_preview=True)
        except Exception as exc:
            await callback.message.answer(tr(prefs.lang, "error_generic", err=html.escape(str(exc)[:180])))

    @router.callback_query(F.data.startswith("pk:ren:"))
    async def cb_pack_rename(callback: CallbackQuery) -> None:
        if not await guard_callback(callback):
            return
        uid = callback.from_user.id
        prefs = await db.ensure_user(uid)
        pack = await db.get_pack_by_id(uid, int(callback.data.split(":")[2]))
        if not pack:
            await callback.answer("Not found", show_alert=True)
            return
        if pack.source == "imported":
            await callback.answer(
                "Imported packs can only be renamed by their creator bot."
                if prefs.lang != "am"
                else "ከሌላ ቦት የመጡ ፓኮችን ስም መቀየር አይቻልም።",
                show_alert=True,
            )
            return
        count, _, has_gold, _, _, _ = await _tier_info(db, settings, uid)
        if not has_gold:
            await callback.answer(
                f"🔒 {GOLD_INVITES} ጓደኞችን ይጋብዙ ወይም /premium (Stars) ይጠቀሙ!"
                if prefs.lang == "am"
                else f"🔒 Invite {GOLD_INVITES} friends or unlock /premium (Stars) to rename packs!",
                show_alert=True,
            )
            return
        await db.set_pending_action(uid, f"rename:{pack.id}")
        await callback.answer("✏️")
        prompt = (
            f"✏️ <b>አዲስ የፓክ ስም ይላኩ</b> (እስከ 64 ፊደል):\n<i>የአሁኑ: {html.escape(pack.title)}</i>"
            if prefs.lang == "am"
            else f"✏️ <b>Send the new pack title</b> (up to 64 chars):\n<i>Current: {html.escape(pack.title)}</i>"
        )
        await callback.message.answer(prompt, reply_markup=cancel_kb(prefs.lang))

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

    return router
