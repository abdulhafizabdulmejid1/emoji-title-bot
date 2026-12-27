"""Separate Admin Control Panel Bot (runs alongside main bot in the same lightweight loop).

Features:
- Strict admin_ids guard (only owner IDs allowed).
- Live Supabase stats + per-language breakdown (🇪🇹 AM, 🇸🇦 AR, 🇨🇳 ZH…).
- Top Referrers leaderboard & reward tiers.
- Broadcast announcements to all users (optional natural AI auto-translation per user language!).
- Receives instant 🚨 escalated AI Support alerts whenever the main bot flags a serious issue.
"""
from __future__ import annotations

import asyncio
import html
import logging
import secrets
import time

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from .config import Settings
from .db import Database
from .languages import LANG_META, lang_label
from .support_ai import translate_text_ai
from .templates import referral_badge

logger = logging.getLogger(__name__)


def _admin_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📊 Stats & Languages", callback_data="adm:stats"),
                InlineKeyboardButton(text="🏆 Top Referrers", callback_data="adm:refs"),
            ],
            [
                InlineKeyboardButton(text="📢 Broadcast (Original)", callback_data="adm:bc:raw"),
                InlineKeyboardButton(text="🌍 Broadcast (AI Translate)", callback_data="adm:bc:ai"),
            ],
        ]
    )


def _back_admin_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="⬅️ Admin Menu", callback_data="adm:menu")]]
    )


def _is_admin(settings: Settings, uid: int) -> bool:
    return bool(settings.admin_ids) and uid in settings.admin_ids


async def forward_escalation_to_admins(
    admin_bot: Bot | None,
    db: Database,
    settings: Settings,
    *,
    user_id: int,
    username: str,
    full_name: str,
    lang: str,
    user_message: str,
    ai_reply: str,
    priority: bool = False,
) -> None:
    """Push a clean alert card to every admin via the Admin Bot when AI Support escalates."""
    if admin_bot is None:
        return
    targets = set(settings.admin_ids)
    try:
        stored = await db.get_admin_chat_ids()
        targets.update(aid for aid in stored if aid in settings.admin_ids)
    except Exception:
        pass
    if not targets:
        return

    uname = f"@{html.escape(username)}" if username else "—"
    prio = "🚀 <b>[LEGEND PRIORITY]</b>\n" if priority else ""
    alert = (
        f"{prio}🚨 <b>AI Support Escalation</b>\n\n"
        f"👤 User: <b>{html.escape(full_name or 'Unknown')}</b> ({uname})\n"
        f"🆔 ID: <code>{user_id}</code> | 🌐 Lang: <b>{lang_label(lang)}</b>\n\n"
        f"💬 <b>Message:</b>\n<blockquote>{html.escape(user_message[:900])}</blockquote>\n\n"
        f"🤖 <b>AI Reply:</b>\n<blockquote>{html.escape(ai_reply[:600])}</blockquote>"
    )
    for aid in targets:
        try:
            await admin_bot.send_message(aid, alert, parse_mode="HTML", disable_web_page_preview=True)
        except Exception as exc:
            logger.warning("Could not deliver escalation alert to admin %d: %s", aid, exc)


async def _format_stats_text(db: Database, main_bot_username: str) -> str:
    users, packs, emojis = await db.stats()
    breakdown = await db.lang_breakdown()
    total_refs = await db.total_referrals()

    lang_lines = "\n".join(
        f"• {lang_label(lg)}: <b>{cnt}</b>" for lg, cnt in breakdown
    ) or "• —"
    return (
        f"👑 <b>Admin Panel — @{html.escape(main_bot_username)}</b>\n\n"
        f"👥 Total Users: <b>{users}</b>\n"
        f"📦 Total Packs: <b>{packs}</b>\n"
        f"🧩 Total Emojis: <b>{emojis}</b>\n"
        f"🎁 Total Referrals: <b>{total_refs}</b>\n\n"
        f"<b>🌍 Users by Language:</b>\n{lang_lines}"
    )


def build_admin_router(
    db: Database,
    main_bot: Bot,
    settings: Settings,
    main_bot_username: str,
) -> Router:
    router = Router(name="admin_panel_bot")
    # admin_id -> "raw" | "ai"
    bc_state: dict[int, str] = {}
    # admin_id -> {"id": str, "mode": str, "text": str, "photo_id": str | None, "ts": float}
    bc_pending: dict[int, dict[str, object]] = {}

    def _bc_confirm_kb(bc_id: str) -> InlineKeyboardMarkup:
        return InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(text="✅ Send Now", callback_data=f"adm:bcsend:{bc_id}"),
                    InlineKeyboardButton(text="❌ Cancel", callback_data="adm:menu"),
                ]
            ]
        )

    async def guard(uid: int, reply_fn) -> bool:
        if not _is_admin(settings, uid):
            await reply_fn(f"⛔ Unauthorized.\nYour Telegram ID: <code>{uid}</code>")
            return False
        return True

    @router.message(CommandStart())
    @router.message(Command("admin"))
    async def cmd_admin(message: Message) -> None:
        if not message.from_user:
            return
        uid = message.from_user.id
        if not await guard(uid, lambda t: message.answer(t)):
            return
        bc_state.pop(uid, None)
        bc_pending.pop(uid, None)
        try:
            await db.add_admin_chat_id(uid)
        except Exception:
            pass
        txt = await _format_stats_text(db, main_bot_username)
        await message.answer(txt, reply_markup=_admin_menu_kb(), disable_web_page_preview=True)

    @router.callback_query(F.data == "adm:menu")
    async def cb_menu(callback: CallbackQuery) -> None:
        if not callback.from_user or not await guard(callback.from_user.id, lambda t: callback.answer(t, show_alert=True)):
            return
        bc_state.pop(callback.from_user.id, None)
        bc_pending.pop(callback.from_user.id, None)
        await callback.answer()
        txt = await _format_stats_text(db, main_bot_username)
        try:
            await callback.message.edit_text(txt, reply_markup=_admin_menu_kb(), disable_web_page_preview=True)
        except TelegramBadRequest:
            await callback.message.answer(txt, reply_markup=_admin_menu_kb(), disable_web_page_preview=True)

    @router.callback_query(F.data == "adm:stats")
    async def cb_stats(callback: CallbackQuery) -> None:
        if not callback.from_user or not await guard(callback.from_user.id, lambda t: callback.answer(t, show_alert=True)):
            return
        await callback.answer("🔄")
        txt = await _format_stats_text(db, main_bot_username)
        try:
            await callback.message.edit_text(txt, reply_markup=_admin_menu_kb(), disable_web_page_preview=True)
        except TelegramBadRequest:
            pass

    @router.callback_query(F.data == "adm:refs")
    async def cb_refs(callback: CallbackQuery) -> None:
        if not callback.from_user or not await guard(callback.from_user.id, lambda t: callback.answer(t, show_alert=True)):
            return
        await callback.answer()
        top = await db.top_referrers(limit=15)
        if not top:
            txt = "🏆 <b>Top Referrers</b>\n\n<i>No referrals recorded yet.</i>"
        else:
            lines = [
                f"{idx}. <code>{uid}</code> — <b>{cnt}</b> ({referral_badge(cnt, 'en')})"
                for idx, (uid, cnt) in enumerate(top, start=1)
            ]
            txt = "🏆 <b>Top Referrers</b>\n\n" + "\n".join(lines)
        try:
            await callback.message.edit_text(txt, reply_markup=_back_admin_kb())
        except TelegramBadRequest:
            await callback.message.answer(txt, reply_markup=_back_admin_kb())

    @router.callback_query(F.data.startswith("adm:bc:"))
    async def cb_bc_start(callback: CallbackQuery) -> None:
        if not callback.from_user or not await guard(callback.from_user.id, lambda t: callback.answer(t, show_alert=True)):
            return
        mode = callback.data.split(":")[2]
        bc_state[callback.from_user.id] = mode
        bc_pending.pop(callback.from_user.id, None)
        await callback.answer()
        mode_lbl = "🌍 AI Auto-Translate per User Language" if mode == "ai" else "📢 Original Text As-Is"
        await callback.message.answer(
            f"<b>Broadcast Mode:</b> {mode_lbl}\n\n"
            "Send a <b>text message</b> or a <b>photo with caption</b> to broadcast.\n"
            "You'll get a confirmation button before anything is sent!\n"
            "<i>Send /cancel to abort.</i>",
            reply_markup=_back_admin_kb(),
        )

    @router.message(Command("cancel"))
    async def cmd_cancel(message: Message) -> None:
        if message.from_user:
            bc_state.pop(message.from_user.id, None)
            bc_pending.pop(message.from_user.id, None)
        await message.answer("Cancelled.", reply_markup=_admin_menu_kb())

    async def _stage_broadcast(message: Message, uid: int, text: str, photo_id: str | None) -> None:
        mode = bc_state.pop(uid, None)
        if not mode:
            await message.answer("Use /admin to open the control panel.", reply_markup=_admin_menu_kb())
            return
        users = await db.list_all_users()
        bc_id = secrets.token_hex(4)
        bc_pending[uid] = {"id": bc_id, "mode": mode, "text": text, "photo_id": photo_id, "ts": time.time()}
        mode_lbl = "🌍 AI Auto-Translate" if mode == "ai" else "📢 Original"
        kind_lbl = "🖼 Photo + Caption" if photo_id else "📝 Text"
        preview = html.escape(text[:500]) if text else "<i>(no caption)</i>"
        await message.answer(
            f"⚠️ <b>Confirm Broadcast</b>\n\n"
            f"• Type: <b>{kind_lbl}</b>\n"
            f"• Mode: <b>{mode_lbl}</b>\n"
            f"• Recipients: <b>{len(users)}</b> users\n\n"
            f"<blockquote>{preview}</blockquote>\n\n"
            "Are you sure you want to send this now?",
            reply_markup=_bc_confirm_kb(bc_id),
        )

    @router.message(F.photo)
    async def on_bc_photo(message: Message) -> None:
        if not message.from_user:
            return
        uid = message.from_user.id
        if not await guard(uid, lambda t: message.answer(t)):
            return
        if uid not in bc_state:
            await message.answer("Tap Broadcast first in /admin.", reply_markup=_admin_menu_kb())
            return
        caption = (message.caption or "").strip()
        await _stage_broadcast(message, uid, caption, message.photo[-1].file_id)

    @router.message(F.text & ~F.text.startswith("/"))
    async def on_bc_text(message: Message) -> None:
        if not message.from_user:
            return
        uid = message.from_user.id
        if not await guard(uid, lambda t: message.answer(t)):
            return
        raw_text = (message.text or "").strip()
        if not raw_text:
            await message.answer("Empty message — cancelled.", reply_markup=_admin_menu_kb())
            return
        await _stage_broadcast(message, uid, raw_text, None)

    @router.callback_query(F.data.startswith("adm:bcsend:"))
    async def cb_bc_confirm(callback: CallbackQuery) -> None:
        if not callback.from_user or not await guard(callback.from_user.id, lambda t: callback.answer(t, show_alert=True)):
            return
        uid = callback.from_user.id
        req_id = callback.data.split(":", 2)[2]
        cur = bc_pending.get(uid)
        if not cur or cur.get("id") != req_id or (time.time() - float(cur.get("ts") or 0)) > 1800:
            await callback.answer("Expired or superseded confirmation button. Start Broadcast again.", show_alert=True)
            return
        staged = bc_pending.pop(uid)
        mode = str(staged["mode"])
        raw_text = str(staged["text"])
        photo_id = staged["photo_id"]
        await callback.answer("🚀 Sending…")

        users = await db.list_all_users()
        status = await callback.message.edit_text(f"⏳ Broadcasting to <b>{len(users)}</b> users ({mode})…")

        # Download photo bytes once if sending a photo from admin_bot -> main_bot!
        photo_bytes: bytes | None = None
        if photo_id:
            try:
                import io
                from aiogram.types import BufferedInputFile  # noqa: F401

                adm_file = await callback.bot.get_file(str(photo_id))
                buf = io.BytesIO()
                await callback.bot.download_file(adm_file.file_path, destination=buf)
                photo_bytes = buf.getvalue()
            except Exception as exc:
                await status.edit_text(f"❌ Could not read broadcast photo: <code>{html.escape(str(exc)[:180])}</code>", reply_markup=_admin_menu_kb())
                return

        # Translate into EVERY user language (do NOT assume source is English — admin may write in Amharic!)
        translations: dict[str, str] = {}
        if mode == "ai" and settings.gemini_api_key and raw_text:
            unique_langs = sorted({lg for _, lg in users})
            for lg in unique_langs:
                _, native_name = LANG_META.get(lg, ("", lg))
                translations[lg] = await translate_text_ai(settings.gemini_api_key, raw_text, native_name)

        from aiogram.types import BufferedInputFile

        cached_main_photo_id: str | None = None
        sent = 0
        failed = 0

        def _split_tg(text: str, limit: int) -> list[str]:
            if len(text) <= limit:
                return [text]
            parts: list[str] = []
            rem = text
            while rem:
                if len(rem) <= limit:
                    parts.append(rem)
                    break
                win = rem[:limit]
                cut = max(win.rfind("\n\n"), win.rfind("\n"), win.rfind(" "))
                if cut < limit // 2:
                    cut = limit
                parts.append(rem[:cut].rstrip())
                rem = rem[cut:].lstrip()
            return [p for p in parts if p]

        async def _send_with_retry(coro_fn):
            try:
                return await coro_fn()
            except TelegramRetryAfter as exc:
                await asyncio.sleep(float(exc.retry_after) + 0.5)
                return await coro_fn()

        async def _deliver_one(target_uid: int, body: str) -> None:
            nonlocal cached_main_photo_id
            if photo_bytes is not None:
                media_arg = cached_main_photo_id or BufferedInputFile(photo_bytes, filename="broadcast.jpg")
                if body and len(body) > 1024:
                    cap_parts = _split_tg(body, 1024)
                    caption_head, overflow_text = cap_parts[0], "\n\n".join(cap_parts[1:])
                else:
                    caption_head, overflow_text = (body or None), ""
                msg_sent = await _send_with_retry(
                    lambda: main_bot.send_photo(
                        target_uid,
                        media_arg,
                        caption=caption_head,
                        parse_mode=None,
                    )
                )
                # Reuse Telegram file_id for all remaining recipients (10x faster, zero repeated uploads!)
                if not cached_main_photo_id and getattr(msg_sent, "photo", None):
                    cached_main_photo_id = msg_sent.photo[-1].file_id
                if overflow_text:
                    for chunk in _split_tg(overflow_text, 4096):
                        await _send_with_retry(
                            lambda c=chunk: main_bot.send_message(target_uid, c, parse_mode=None, disable_web_page_preview=False)
                        )
            else:
                for chunk in _split_tg(body, 4096):
                    await _send_with_retry(
                        lambda c=chunk: main_bot.send_message(target_uid, c, parse_mode=None, disable_web_page_preview=False)
                    )

        for target_uid, lg in users:
            body = translations.get(lg, raw_text) if mode == "ai" else raw_text
            try:
                await _deliver_one(target_uid, body)
                sent += 1
            except (TelegramForbiddenError, TelegramBadRequest):
                failed += 1
            except Exception as exc:
                logger.debug("Broadcast error to %d: %s", target_uid, exc)
                failed += 1
            await asyncio.sleep(0.05)

        await status.edit_text(
            f"✅ <b>Broadcast Finished!</b>\n\n"
            f"📨 Delivered: <b>{sent}</b>\n"
            f"⚠️ Failed / Blocked: <b>{failed}</b>\n"
            f"🌍 Languages translated: <b>{len(translations) if (mode == 'ai' and raw_text) else 0}</b>",
            reply_markup=_admin_menu_kb(),
        )

    return router
