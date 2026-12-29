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
            [
                InlineKeyboardButton(text="💎 Manage Premium", callback_data="adm:prem", style="success"),
                InlineKeyboardButton(text="🎁 Promo Codes", callback_data="adm:promo"),
            ],
            [
                InlineKeyboardButton(text="📢 Force-Join ON/OFF", callback_data="adm:fj:tog"),
                InlineKeyboardButton(text="⭐ Stars Price", callback_data="adm:stars:next"),
            ],
            [
                InlineKeyboardButton(text="📊 Daily Digest", callback_data="adm:digest"),
            ],
        ]
    )


def _premium_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="➕ Grant Premium", callback_data="adm:prem:add", style="success"),
                InlineKeyboardButton(text="🗑 Revoke Premium", callback_data="adm:prem:del"),
            ],
            [InlineKeyboardButton(text="⬅️ Admin Menu", callback_data="adm:menu")],
        ]
    )


async def _format_premium_panel(db: Database) -> str:
    items = await db.list_premium_users()
    if not items:
        body = "<i>No manual Full Premium grants yet.</i>"
    else:
        lines: list[str] = []
        for idx, it in enumerate(items, start=1):
            un = it.get("username") or ""
            uid_val = it.get("user_id")
            if un and uid_val:
                lines.append(f"{idx}. <b>@{html.escape(un)}</b> (<code>{uid_val}</code>) — Active")
            elif un:
                lines.append(f"{idx}. <b>@{html.escape(un)}</b> — Pending (activates on first /start)")
            else:
                lines.append(f"{idx}. <code>{uid_val}</code> — Active")
        body = "\n".join(lines[:40])
        if len(items) > 40:
            body += f"\n<i>…and {len(items) - 40} more</i>"
    return (
        f"💎 <b>Full Premium Users ({len(items)})</b>\n"
        "<i>Full VIP + Gold + Legend + unlimited No-Watermark perks (NO admin access).</i>\n\n"
        f"{body}\n\n"
        "<i>Quick commands:</i>\n"
        "<code>/premium @username</code> — grant\n"
        "<code>/unpremium @username</code> — revoke"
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


_COUNTRY_LABELS: dict[str, str] = {
    "ET": "🇪🇹 Ethiopia", "SA": "🇸🇦 Saudi", "AE": "🇦🇪 UAE", "EG": "🇪🇬 Egypt",
    "KE": "🇰🇪 Kenya", "NG": "🇳🇬 Nigeria", "TR": "🇹🇷 Turkey", "RU": "🇷🇺 Russia",
    "US": "🇺🇸 USA", "GB": "🇬🇧 UK", "DE": "🇩🇪 Germany", "FR": "🇫🇷 France",
    "IN": "🇮🇳 India", "PK": "🇵🇰 Pakistan", "CN": "🇨🇳 China", "IR": "🇮🇷 Iran",
    "ID": "🇮🇩 Indonesia", "BR": "🇧🇷 Brazil", "OTHER": "🌍 Other",
}


async def format_daily_digest(db: Database, main_bot_username: str, *, update_snapshot: bool = False) -> str:
    """Build a crisp daily growth digest with 24h deltas for @text2emojiadminbot."""
    from datetime import datetime, timedelta, timezone

    users, packs, emojis = await db.stats()
    refs = await db.total_referrals()
    stars_cnt, stars_sum = await db.stars_stats()
    prev = await db.get_digest_snapshot()

    def _d(cur: int, key: str) -> str:
        if not prev:
            return ""
        diff = cur - int(prev.get(key, cur))
        if diff > 0:
            return f" (<b>+{diff}</b>)"
        if diff < 0:
            return f" ({diff})"
        return " (+0)"

    tg_top = await db.tg_lang_breakdown()
    top_str = ", ".join(f"<code>{html.escape(lg)}</code>:{cnt}" for lg, cnt in tg_top[:5]) or "—"
    eat_now = datetime.now(timezone.utc) + timedelta(hours=3)
    date_lbl = eat_now.strftime("%Y-%m-%d %H:%M EAT")

    text = (
        f"📊 <b>Daily Growth Digest — @{html.escape(main_bot_username)}</b>\n"
        f"<i>{date_lbl}</i>\n\n"
        f"👥 Users: <b>{users}</b>{_d(users, 'users')}\n"
        f"📦 Packs: <b>{packs}</b>{_d(packs, 'packs')}\n"
        f"🧩 Emojis: <b>{emojis}</b>{_d(emojis, 'emojis')}\n"
        f"🎁 Referrals: <b>{refs}</b>{_d(refs, 'refs')}\n"
        f"⭐ Stars Sales: <b>{stars_cnt}</b>{_d(stars_cnt, 'stars_cnt')} · <b>{stars_sum} ⭐</b>{_d(stars_sum, 'stars_sum')}\n\n"
        f"📱 Top Telegram Apps: {top_str}"
    )
    if update_snapshot or prev is None:
        await db.save_digest_snapshot(
            {
                "users": users,
                "packs": packs,
                "emojis": emojis,
                "refs": refs,
                "stars_cnt": stars_cnt,
                "stars_sum": stars_sum,
            }
        )
    return text


async def daily_digest_loop(
    admin_bot: Bot,
    db: Database,
    settings: Settings,
    main_bot_username: str,
    send_hour_utc: int = 18,  # 21:00 Ethiopia Time (EAT / UTC+3)
) -> None:
    """Send a daily growth digest every evening at 21:00 EAT (18:00 UTC) to all admins."""
    from datetime import datetime, timedelta, timezone

    while True:
        now = datetime.now(timezone.utc)
        target = now.replace(hour=send_hour_utc, minute=0, second=0, microsecond=0)
        if target <= now:
            target += timedelta(days=1)
        wait_s = max(60.0, (target - now).total_seconds())
        await asyncio.sleep(wait_s)
        try:
            digest = await format_daily_digest(db, main_bot_username, update_snapshot=True)
            targets = set(settings.admin_ids)
            for aid in targets:
                try:
                    await admin_bot.send_message(aid, digest, parse_mode="HTML", disable_web_page_preview=True)
                except Exception as exc:
                    logger.warning("Daily digest send failed for admin %d: %s", aid, exc)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Daily digest generation failed: %s", exc)


async def _format_stats_text(db: Database, main_bot_username: str) -> str:
    users, packs, emojis = await db.stats()
    breakdown = await db.lang_breakdown()
    tg_breakdown = await db.tg_lang_breakdown()
    country_breakdown = await db.country_breakdown()
    total_refs = await db.total_referrals()
    bcfg = await db.get_bot_settings()
    stars_cnt, stars_sum = await db.stars_stats()
    fj_status = f"ON (@{html.escape(bcfg['force_join_channel'])})" if bcfg["force_join_enabled"] else "OFF"

    lang_lines = "\n".join(
        f"• {lang_label(lg)}: <b>{cnt}</b>" for lg, cnt in breakdown
    ) or "• —"
    tg_lines = "\n".join(
        f"• <code>{html.escape(lg)}</code>: <b>{cnt}</b>" for lg, cnt in tg_breakdown[:12]
    ) or "• —"
    country_lines = "\n".join(
        f"• {_COUNTRY_LABELS.get(cc, cc)}: <b>{cnt}</b>" for cc, cnt in country_breakdown[:12]
    ) or "• — <i>(users can set with /country)</i>"
    return (
        f"👑 <b>Admin Panel — @{html.escape(main_bot_username)}</b>\n\n"
        f"👥 Total Users: <b>{users}</b>\n"
        f"📦 Total Packs: <b>{packs}</b>\n"
        f"🧩 Total Emojis: <b>{emojis}</b>\n"
        f"🎁 Total Referrals: <b>{total_refs}</b>\n"
        f"⭐ Stars Sales: <b>{stars_cnt}</b> (<b>{stars_sum} ⭐</b> · price: <b>{bcfg['stars_price']} ⭐</b>)\n"
        f"📢 Force-Join: <b>{fj_status}</b>\n\n"
        f"<b>🌍 Users by Bot Language:</b>\n{lang_lines}\n\n"
        f"<b>📱 Telegram App Language (auto):</b>\n{tg_lines}\n\n"
        f"<b>🗺 Users by Country (/country):</b>\n{country_lines}"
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

    def _bc_confirm_kb(bc_id: str, lang_counts: list[tuple[str, int]], total: int) -> InlineKeyboardMarkup:
        rows: list[list[InlineKeyboardButton]] = [
            [InlineKeyboardButton(text=f"✅ Send to ALL ({total})", callback_data=f"adm:bcsend:{bc_id}:all", style="success")]
        ]
        # Top language segment buttons (up to 6) so admins can target e.g. only Amharic or English users
        top_langs = lang_counts[:6]
        for i in range(0, len(top_langs), 2):
            pair = []
            for lg, cnt in top_langs[i : i + 2]:
                flag, _ = LANG_META.get(lg, ("🌍", lg.upper()))
                pair.append(
                    InlineKeyboardButton(
                        text=f"{flag} {lg.upper()} ({cnt})",
                        callback_data=f"adm:bcsend:{bc_id}:{lg}",
                    )
                )
            rows.append(pair)
        rows.append([InlineKeyboardButton(text="❌ Cancel", callback_data="adm:menu")])
        return InlineKeyboardMarkup(inline_keyboard=rows)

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

    @router.message(Command("digest"))
    async def cmd_digest(message: Message) -> None:
        if not message.from_user or not await guard(message.from_user.id, lambda t: message.answer(t)):
            return
        digest = await format_daily_digest(db, main_bot_username, update_snapshot=False)
        await message.answer(digest + "\n\n<i>Auto-sends daily at 21:00 EAT (18:00 UTC).</i>", reply_markup=_admin_menu_kb(), disable_web_page_preview=True)

    @router.callback_query(F.data == "adm:digest")
    async def cb_digest(callback: CallbackQuery) -> None:
        if not callback.from_user or not await guard(callback.from_user.id, lambda t: callback.answer(t, show_alert=True)):
            return
        await callback.answer("📊")
        digest = await format_daily_digest(db, main_bot_username, update_snapshot=False)
        try:
            await callback.message.edit_text(digest + "\n\n<i>Auto-sends daily at 21:00 EAT (18:00 UTC).</i>", reply_markup=_back_admin_kb(), disable_web_page_preview=True)
        except TelegramBadRequest:
            await callback.message.answer(digest, reply_markup=_back_admin_kb(), disable_web_page_preview=True)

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

    @router.callback_query(F.data == "adm:promo")
    async def cb_promo_list(callback: CallbackQuery) -> None:
        if not callback.from_user or not await guard(callback.from_user.id, lambda t: callback.answer(t, show_alert=True)):
            return
        codes = await db.list_promo_codes()
        if not codes:
            body = "<i>No promo codes yet.</i>"
        else:
            body = "\n".join(
                f"• <code>{html.escape(c['code'])}</code> — <b>{c['used']} / {c['max_uses']}</b> used"
                for c in codes
            )
        txt = (
            f"🎁 <b>Promo / Redeem Codes (Full PRO)</b>\n\n{body}\n\n"
            f"• Create: <code>/newcode EID2026 10</code>\n"
            f"• Delete: <code>/delcode EID2026</code>\n"
            f"Users redeem with: <code>/redeem EID2026</code>"
        )
        await callback.answer()
        try:
            await callback.message.edit_text(txt, reply_markup=_back_admin_kb())
        except TelegramBadRequest:
            await callback.message.answer(txt, reply_markup=_back_admin_kb())

    @router.message(Command("newcode"))
    async def cmd_new_code(message: Message) -> None:
        if not message.from_user or not await guard(message.from_user.id, lambda t: message.answer(t)):
            return
        parts = (message.text or "").strip().split()
        if len(parts) < 2:
            await message.answer("Usage: <code>/newcode CODE USES</code>\nExample: <code>/newcode EID2026 10</code>", reply_markup=_back_admin_kb())
            return
        raw_code = parts[1]
        uses = int(parts[2]) if (len(parts) >= 3 and parts[2].isdigit()) else 10
        uses = max(1, min(uses, 10000))
        ok, res = await db.create_promo_code(raw_code, max_uses=uses, created_by=message.from_user.id)
        if not ok:
            await message.answer(f"⚠️ {html.escape(res)}", reply_markup=_back_admin_kb())
            return
        await message.answer(
            f"✅ Promo code <code>{html.escape(res)}</code> created for <b>{uses}</b> users!\n"
            f"Share on @tgbotdevelopement: <code>/redeem {html.escape(res)}</code>",
            reply_markup=_admin_menu_kb(),
        )

    @router.message(Command("delcode"))
    async def cmd_del_code(message: Message) -> None:
        if not message.from_user or not await guard(message.from_user.id, lambda t: message.answer(t)):
            return
        parts = (message.text or "").strip().split(maxsplit=1)
        if len(parts) < 2:
            await message.answer("Usage: <code>/delcode CODE</code>", reply_markup=_back_admin_kb())
            return
        ok = await db.delete_promo_code(parts[1])
        await message.answer(
            f"🗑 Deleted <code>{html.escape(parts[1].strip().upper())}</code>." if ok else "⚠️ Code not found.",
            reply_markup=_admin_menu_kb(),
        )

    @router.callback_query(F.data == "adm:fj:tog")
    async def cb_fj_toggle(callback: CallbackQuery) -> None:
        if not callback.from_user or not await guard(callback.from_user.id, lambda t: callback.answer(t, show_alert=True)):
            return
        cfg = await db.get_bot_settings()
        new_val = not bool(cfg["force_join_enabled"])
        await db.set_bot_setting("force_join_enabled", new_val)
        await callback.answer(f"📢 Force-Join: {'ON' if new_val else 'OFF'}")
        txt = await _format_stats_text(db, main_bot_username)
        try:
            await callback.message.edit_text(txt, reply_markup=_admin_menu_kb(), disable_web_page_preview=True)
        except TelegramBadRequest:
            pass

    @router.callback_query(F.data == "adm:stars:next")
    async def cb_stars_edit(callback: CallbackQuery) -> None:
        if not callback.from_user or not await guard(callback.from_user.id, lambda t: callback.answer(t, show_alert=True)):
            return
        cfg = await db.get_bot_settings()
        bc_state[callback.from_user.id] = "stars_price"
        await callback.answer()
        await callback.message.answer(
            f"⭐ <b>Edit Stars Price</b>\n\n"
            f"Current price: <b>{cfg['stars_price']} Stars</b>\n"
            f"Send any whole number (<b>1–100000</b>), e.g. <code>75</code> or <code>150</code>.\n"
            f"<i>Send /cancel to abort.</i>",
            reply_markup=_back_admin_kb(),
        )

    @router.message(Command("price"))
    async def cmd_set_price(message: Message) -> None:
        if not message.from_user or not await guard(message.from_user.id, lambda t: message.answer(t)):
            return
        parts = (message.text or "").strip().split(maxsplit=1)
        if len(parts) < 2 or not parts[1].strip().isdigit():
            cfg = await db.get_bot_settings()
            await message.answer(
                f"⭐ Current price: <b>{cfg['stars_price']} Stars</b>\n"
                f"Usage: <code>/price 150</code> (whole number 1–100000)",
                reply_markup=_admin_menu_kb(),
            )
            return
        val = int(parts[1].strip())
        if not (1 <= val <= 100000):
            await message.answer("⚠️ Enter a number between <b>1</b> and <b>100000</b>.", reply_markup=_back_admin_kb())
            return
        await db.set_bot_setting("stars_price", val)
        txt = await _format_stats_text(db, main_bot_username)
        await message.answer(f"✅ Stars price updated to <b>{val} ⭐</b>!\n\n{txt}", reply_markup=_admin_menu_kb(), disable_web_page_preview=True)

    @router.callback_query(F.data == "adm:prem")
    async def cb_prem_menu(callback: CallbackQuery) -> None:
        if not callback.from_user or not await guard(callback.from_user.id, lambda t: callback.answer(t, show_alert=True)):
            return
        bc_state.pop(callback.from_user.id, None)
        await callback.answer()
        txt = await _format_premium_panel(db)
        try:
            await callback.message.edit_text(txt, reply_markup=_premium_kb())
        except TelegramBadRequest:
            await callback.message.answer(txt, reply_markup=_premium_kb())

    @router.callback_query(F.data == "adm:prem:add")
    async def cb_prem_add(callback: CallbackQuery) -> None:
        if not callback.from_user or not await guard(callback.from_user.id, lambda t: callback.answer(t, show_alert=True)):
            return
        bc_state[callback.from_user.id] = "prem_add"
        await callback.answer()
        await callback.message.answer(
            "💎 <b>Grant Full Premium</b>\n\n"
            "Send the user's <b>@username</b> (works even before they start the bot!):\n"
            "<i>They get ALL VIP, Gold &amp; Legend features + unlimited No-Watermark — "
            "with NO admin access. Send /cancel to abort.</i>",
            reply_markup=_back_admin_kb(),
        )

    @router.callback_query(F.data == "adm:prem:del")
    async def cb_prem_del(callback: CallbackQuery) -> None:
        if not callback.from_user or not await guard(callback.from_user.id, lambda t: callback.answer(t, show_alert=True)):
            return
        bc_state[callback.from_user.id] = "prem_del"
        await callback.answer()
        await callback.message.answer(
            "🗑 <b>Revoke Full Premium</b>\n\n"
            "Send the <b>@username</b> (or numeric Telegram ID) to remove:\n"
            "<i>Send /cancel to abort.</i>",
            reply_markup=_back_admin_kb(),
        )

    async def _do_grant_premium(message: Message, raw_arg: str, admin_uid: int) -> None:
        ok, label, matched_id = await db.grant_premium(raw_arg, granted_by=admin_uid)
        if not ok:
            await message.answer(
                "⚠️ Invalid username. Send a valid Telegram <code>@username</code> (4–32 chars).",
                reply_markup=_premium_kb(),
            )
            return
        status_note = (
            f"Linked to ID <code>{matched_id}</code> — active right now!"
            if matched_id is not None
            else "Pending — activates automatically as soon as they open the bot!"
        )
        await message.answer(
            f"✅ <b>Full Premium Granted!</b>\n\n"
            f"👤 User: <b>{html.escape(label)}</b>\n"
            f"📌 Status: {status_note}\n"
            "🔓 Perks: All VIP/Gold/Legend templates, colors, styles, custom <code>/brand</code>, "
            "100/day AI &amp; unlimited No-Watermark.\n"
            "🛡 Admin access: <b>NO</b> (regular user only)",
            reply_markup=_premium_kb(),
        )

    async def _do_revoke_premium(message: Message, raw_arg: str) -> None:
        removed, label = await db.revoke_premium(raw_arg)
        if not label:
            await message.answer(
                "⚠️ Invalid username. Send a valid Telegram <code>@username</code> (or numeric ID).",
                reply_markup=_premium_kb(),
            )
            return
        if removed:
            await message.answer(f"🗑 Revoked Full Premium for <b>{html.escape(label)}</b>.", reply_markup=_premium_kb())
        else:
            await message.answer(f"ℹ️ <b>{html.escape(label)}</b> did not have a manual Full Premium grant.", reply_markup=_premium_kb())

    @router.message(Command("premium"))
    async def cmd_grant_premium(message: Message) -> None:
        if not message.from_user or not await guard(message.from_user.id, lambda t: message.answer(t)):
            return
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) < 2:
            bc_state[message.from_user.id] = "prem_add"
            await message.answer("Send <code>/premium @username</code> (or just type <code>@username</code> now):", reply_markup=_back_admin_kb())
            return
        bc_state.pop(message.from_user.id, None)
        await _do_grant_premium(message, parts[1], message.from_user.id)

    @router.message(Command("unpremium"))
    async def cmd_revoke_premium(message: Message) -> None:
        if not message.from_user or not await guard(message.from_user.id, lambda t: message.answer(t)):
            return
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) < 2:
            bc_state[message.from_user.id] = "prem_del"
            await message.answer("Send <code>/unpremium @username</code> (or just type <code>@username</code> now):", reply_markup=_back_admin_kb())
            return
        bc_state.pop(message.from_user.id, None)
        await _do_revoke_premium(message, parts[1])

    @router.message(Command("premiums"))
    async def cmd_list_premiums(message: Message) -> None:
        if not message.from_user or not await guard(message.from_user.id, lambda t: message.answer(t)):
            return
        bc_state.pop(message.from_user.id, None)
        await message.answer(await _format_premium_panel(db), reply_markup=_premium_kb())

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
        counts_map: dict[str, int] = {}
        for _, lg in users:
            counts_map[lg] = counts_map.get(lg, 0) + 1
        lang_counts = sorted(counts_map.items(), key=lambda kv: (-kv[1], kv[0]))
        bc_id = secrets.token_hex(4)
        bc_pending[uid] = {"id": bc_id, "mode": mode, "text": text, "photo_id": photo_id, "ts": time.time()}
        mode_lbl = "🌍 AI Auto-Translate" if mode == "ai" else "📢 Original"
        kind_lbl = "🖼 Photo + Caption" if photo_id else "📝 Text"
        preview = html.escape(text[:500]) if text else "<i>(no caption)</i>"
        await message.answer(
            f"⚠️ <b>Confirm Broadcast</b>\n\n"
            f"• Type: <b>{kind_lbl}</b>\n"
            f"• Mode: <b>{mode_lbl}</b>\n"
            f"• Recipients: <b>{len(users)}</b> total users\n\n"
            f"<blockquote>{preview}</blockquote>\n\n"
            "Pick an audience below (<b>All</b> or one language):",
            reply_markup=_bc_confirm_kb(bc_id, lang_counts, len(users)),
        )

    @router.message(F.photo)
    async def on_bc_photo(message: Message) -> None:
        if not message.from_user:
            return
        uid = message.from_user.id
        if not await guard(uid, lambda t: message.answer(t)):
            return
        state = bc_state.get(uid)
        if state in ("prem_add", "prem_del"):
            await message.answer(
                "⚠️ Send a text <b>@username</b> (not a photo), or /cancel to abort.",
                reply_markup=_back_admin_kb(),
            )
            return
        if state == "stars_price":
            await message.answer(
                "⚠️ Send a whole number of Stars (<b>1–100000</b>), not a photo, or /cancel to abort.",
                reply_markup=_back_admin_kb(),
            )
            return
        if state not in ("raw", "ai"):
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
        state = bc_state.get(uid)
        if state == "prem_add":
            bc_state.pop(uid, None)
            await _do_grant_premium(message, raw_text, uid)
            return
        if state == "prem_del":
            bc_state.pop(uid, None)
            await _do_revoke_premium(message, raw_text)
            return
        if state == "stars_price":
            if not raw_text.isdigit():
                await message.answer(
                    "⚠️ Please send a whole number only (<b>1–100000</b>), e.g. <code>100</code>, or /cancel to abort.",
                    reply_markup=_back_admin_kb(),
                )
                return
            val = int(raw_text)
            if not (1 <= val <= 100000):
                await message.answer(
                    "⚠️ Please enter a number between <b>1</b> and <b>100000</b>, or /cancel to abort.",
                    reply_markup=_back_admin_kb(),
                )
                return
            bc_state.pop(uid, None)
            await db.set_bot_setting("stars_price", val)
            txt = await _format_stats_text(db, main_bot_username)
            await message.answer(f"✅ Stars price updated to <b>{val} ⭐</b>!\n\n{txt}", reply_markup=_admin_menu_kb(), disable_web_page_preview=True)
            return
        await _stage_broadcast(message, uid, raw_text, None)

    @router.callback_query(F.data.startswith("adm:bcsend:"))
    async def cb_bc_confirm(callback: CallbackQuery) -> None:
        if not callback.from_user or not await guard(callback.from_user.id, lambda t: callback.answer(t, show_alert=True)):
            return
        uid = callback.from_user.id
        parts = callback.data.split(":")
        req_id = parts[2] if len(parts) > 2 else ""
        target_lang = parts[3] if len(parts) > 3 else "all"
        cur = bc_pending.get(uid)
        if not cur or cur.get("id") != req_id or (time.time() - float(cur.get("ts") or 0)) > 1800:
            await callback.answer("Expired or superseded confirmation button. Start Broadcast again.", show_alert=True)
            return
        staged = bc_pending.pop(uid)
        mode = str(staged["mode"])
        raw_text = str(staged["text"])
        photo_id = staged["photo_id"]
        await callback.answer("🚀 Sending…")

        all_users = await db.list_all_users()
        users = all_users if target_lang == "all" else [(u, lg) for u, lg in all_users if lg == target_lang]
        aud_lbl = "ALL" if target_lang == "all" else target_lang.upper()
        status = await callback.message.edit_text(
            f"⏳ Broadcasting to <b>{len(users)}</b> users ({aud_lbl} · {mode})…"
        )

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

        for idx, (target_uid, lg) in enumerate(users, start=1):
            body = translations.get(lg, raw_text) if mode == "ai" else raw_text
            try:
                await _deliver_one(target_uid, body)
                sent += 1
            except (TelegramForbiddenError, TelegramBadRequest):
                failed += 1
            except Exception as exc:
                logger.debug("Broadcast error to %d: %s", target_uid, exc)
                failed += 1
            if idx % 25 == 0 and idx < len(users):
                try:
                    await status.edit_text(
                        f"⏳ Broadcasting ({aud_lbl}): <b>{idx}/{len(users)}</b>\n"
                        f"📨 Sent: <b>{sent}</b> · ⚠️ Failed: <b>{failed}</b>"
                    )
                except Exception:
                    pass
            await asyncio.sleep(0.05)

        await status.edit_text(
            f"✅ <b>Broadcast Finished!</b>\n\n"
            f"🎯 Audience: <b>{aud_lbl}</b> ({len(users)} users)\n"
            f"📨 Delivered: <b>{sent}</b>\n"
            f"⚠️ Failed / Blocked: <b>{failed}</b>\n"
            f"🌍 Languages translated: <b>{len(translations) if (mode == 'ai' and raw_text) else 0}</b>",
            reply_markup=_admin_menu_kb(),
        )

    return router
