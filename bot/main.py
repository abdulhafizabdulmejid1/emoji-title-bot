from __future__ import annotations

import asyncio
import html
import logging
import re
import socket
from typing import Any

import aiohttp
from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramNetworkError
from aiogram.methods import TelegramMethod
from aiogram.types import BotCommand

from .config import load_settings
from .db import create_database
from .fonts import FontManager
from .handlers import build_router
from .renderer import EmojiRenderer

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)

_FAST_TG_METHODS = frozenset(
    {
        "getMe",
        "sendMessage",
        "editMessageText",
        "editMessageCaption",
        "editMessageReplyMarkup",
        "answerCallbackQuery",
        "deleteMessage",
        "setMyCommands",
        "deleteWebhook",
    }
)
_IDEMPOTENT_TG_METHODS = frozenset(
    {
        "getMe",
        "getUpdates",
        "getFile",
        "getStickerSet",
        "getCustomEmojiStickers",
        "deleteWebhook",
        "setMyCommands",
    }
)
_TOKEN_RE = re.compile(r"\b\d{6,}:[A-Za-z0-9_-]{20,}\b")


def _safe_err(exc: BaseException, token: str) -> str:
    msg = f"{type(exc).__name__}: {exc}"
    if token:
        msg = msg.replace(token, "***")
    return _TOKEN_RE.sub("***", msg)


class ResilientAiohttpSession(AiohttpSession):
    """AiohttpSession tuned for container networks with intermittent IPv6/NAT hangs."""

    def __init__(self, timeout: float = 45.0, **kwargs: Any) -> None:
        super().__init__(timeout=timeout, **kwargs)
        self._connector_init.update(
            {
                "family": socket.AF_INET,
                "ttl_dns_cache": 300,
                "keepalive_timeout": 30,
                "limit": 20,
                "enable_cleanup_closed": True,
            }
        )

    async def make_request(
        self,
        bot: Bot,
        method: TelegramMethod[Any],
        timeout: int | None = None,
    ) -> Any:
        api_method = method.__api_method__
        base_total = float(self.timeout if timeout is None else timeout)
        if timeout is None and api_method in _FAST_TG_METHODS:
            base_total = min(base_total, 18.0)
        req_timeout = aiohttp.ClientTimeout(
            total=base_total,
            connect=10.0,
            sock_connect=10.0,
            sock_read=base_total,
        )
        url = self.api.api_url(token=bot.token, method=api_method)

        last_exc: Exception | None = None
        for attempt in range(2):
            session = await self.create_session()
            form = self.build_form_data(bot=bot, method=method)
            try:
                async with session.post(url, data=form, timeout=req_timeout) as resp:
                    raw_result = await resp.text()
                response = self.check_response(
                    bot=bot,
                    method=method,
                    status_code=resp.status,
                    content=raw_result,
                )
                return response.result
            except (
                aiohttp.ClientConnectorError,
                aiohttp.ConnectionTimeoutError,
            ) as exc:
                last_exc = exc
                if attempt == 0:
                    logger.warning(
                        "Telegram %s connect error (%s); retrying once",
                        api_method,
                        _safe_err(exc, bot.token),
                    )
                    await asyncio.sleep(0.6)
                    continue
                break
            except aiohttp.ServerDisconnectedError as exc:
                last_exc = exc
                if attempt == 0 and api_method in _IDEMPOTENT_TG_METHODS:
                    logger.warning(
                        "Telegram %s disconnected (%s); retrying replay-safe call once",
                        api_method,
                        _safe_err(exc, bot.token),
                    )
                    await asyncio.sleep(0.6)
                    continue
                break
            except (TimeoutError, aiohttp.ClientError) as exc:
                last_exc = exc
                break

        message = (
            "Request timeout error"
            if isinstance(last_exc, TimeoutError)
            else _safe_err(last_exc, bot.token)
            if last_exc is not None
            else "Unknown network error"
        )
        error = TelegramNetworkError(method=method, message=message)
        error.original = last_exc
        raise error from None


async def _start_health_server(port: int, bot_info: dict[str, str]) -> web.AppRunner:
    app = web.Application()

    async def index(_request: web.Request) -> web.Response:
        username = bot_info.get("username") or "starting"
        safe_username = html.escape(username)
        link_html = (
            f"<p><a href='https://t.me/{safe_username}'>Open @{safe_username} on Telegram →</a></p>"
            if username != "starting"
            else "<p>Connecting to Telegram…</p>"
        )
        html_page = (
            "<!doctype html><html><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>EmojiTitle Studio Bot</title>"
            "<style>body{margin:0;min-height:100vh;display:grid;place-items:center;"
            "background:#0b0f19;color:#f8fafc;font-family:system-ui,sans-serif}"
            ".card{padding:28px 34px;border-radius:16px;background:#111827;"
            "border:1px solid #10b98155;text-align:center;max-width:420px}"
            "a{color:#34d399;text-decoration:none;font-weight:600}</style></head>"
            f"<body><div class='card'><h2>✨ EmojiTitle Studio Bot</h2>"
            f"<p>Status: <b style='color:#34d399'>Online</b></p>"
            f"{link_html}"
            "</div></body></html>"
        )
        return web.Response(text=html_page, content_type="text/html")

    async def health(_request: web.Request) -> web.Response:
        from .mp4_preview import MP4_AVAILABLE

        return web.json_response(
            {
                "ok": True,
                "service": "emoji-title-bot",
                "bot": bot_info.get("username") or "starting",
                "db": bot_info.get("db") or "sqlite",
                "mp4_preview": MP4_AVAILABLE,
            }
        )

    app.router.add_get("/", index)
    app.router.add_get("/health", health)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logger.info("Health server listening on port %d", port)
    return runner


async def run_bot() -> None:
    settings = load_settings(require_token=True)
    db = create_database(
        settings.db_path,
        default_lang=settings.default_lang,
        supabase_url=settings.supabase_url,
        supabase_service_key=settings.supabase_service_key,
    )
    db_mode = getattr(db, "backend", "sqlite")
    bot_info: dict[str, str] = {"username": "starting", "db": db_mode}
    health_runner: web.AppRunner | None = None
    if settings.health_port > 0:
        health_runner = await _start_health_server(settings.health_port, bot_info)

    await db.connect()

    fonts = FontManager(settings.fonts_dir)
    await asyncio.to_thread(fonts.ensure_cloud_fonts)
    renderer = EmojiRenderer(fonts, max_tiles_banner=settings.max_tiles_banner)

    bot = Bot(
        token=settings.bot_token,
        session=ResilientAiohttpSession(timeout=45.0),
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )

    me = None
    for attempt in range(1, 7):
        try:
            me = await bot.get_me()
            break
        except Exception as exc:
            wait = min(30, 2**attempt)
            logger.warning("get_me attempt %d failed (%s); retrying in %ds", attempt, exc, wait)
            await asyncio.sleep(wait)
    if me is None:
        raise RuntimeError("Could not connect to Telegram API after 6 attempts.")

    bot_username = me.username or "EmojiTitleBot"
    bot_info["username"] = bot_username
    logger.info("Starting @%s (%s) — free & unlimited mode", bot_username, me.full_name)

    try:
        await bot.set_my_commands(
            [
                BotCommand(command="start", description="Start bot & choose language"),
                BotCommand(command="create", description="Create custom emoji"),
                BotCommand(command="templates", description="1-tap ready templates"),
                BotCommand(command="invite", description="Invite friends & unlock VIP"),
                BotCommand(command="import", description="Import emoji pack"),
                BotCommand(command="merge", description="Merge emoji packs"),
                BotCommand(command="my_emoji", description="My emoji packs"),
                BotCommand(command="support", description="AI Support"),
                BotCommand(command="settings", description="Language & settings"),
                BotCommand(command="help", description="How to use"),
            ]
        )
    except Exception as exc:
        logger.warning("set_my_commands warning (continuing): %s", exc)

    admin_bot: Bot | None = None
    admin_dp: Dispatcher | None = None
    if settings.admin_bot_token:
        from .admin_bot import build_admin_router

        admin_bot = Bot(
            token=settings.admin_bot_token,
            session=ResilientAiohttpSession(timeout=45.0),
            default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        )
        admin_dp = Dispatcher()
        admin_dp.include_router(build_admin_router(db, bot, settings, bot_username))
        adm_me = None
        for attempt in range(1, 7):
            try:
                adm_me = await admin_bot.me()
                break
            except Exception as exc:
                wait = min(20, 2**attempt)
                logger.warning("Admin bot me() attempt %d failed (%s); retrying in %ds", attempt, exc, wait)
                await asyncio.sleep(wait)
        if adm_me is not None:
            logger.info("Admin panel bot ready: @%s (id=%d)", adm_me.username, adm_me.id)
            try:
                await admin_bot.delete_webhook(drop_pending_updates=True)
            except Exception as exc:
                logger.warning("Admin bot delete_webhook warning: %s", exc)
        else:
            logger.warning("Admin bot unavailable after retries (continuing with main bot only)")
            await admin_bot.session.close()
            admin_bot = None
            admin_dp = None

    dp = Dispatcher()
    dp.include_router(build_router(db, renderer, settings, bot_username, admin_bot=admin_bot))

    async def _verify_force_join_admin() -> None:
        from .db import normalize_channel_username

        try:
            bcfg = await db.get_bot_settings()
            if not bcfg["force_join_enabled"]:
                logger.info("Force-Join is currently DISABLED in bot_settings.")
                return
            channel = normalize_channel_username(bcfg["force_join_channel"])
            member = await bot.get_chat_member(f"@{channel}", me.id)
            raw_status = getattr(member, "status", None)
            status = str(getattr(raw_status, "value", raw_status) or "").strip().lower()
            if status in ("administrator", "creator"):
                logger.info("Force-Join startup check OK: @%s is %s in @%s", bot_username, status, channel)
            else:
                logger.error(
                    "Force-Join startup check FAILED: @%s status is '%s' in @%s — add bot as Administrator! (fail-closed active)",
                    bot_username,
                    status,
                    channel,
                )
                if admin_bot is not None and settings.admin_ids:
                    warn = (
                        f"🚨 <b>Force-Join Startup Check Failed</b>\n\n"
                        f"@{html.escape(bot_username)} is currently <code>{html.escape(status or 'unknown')}</code> "
                        f"in <b>@{html.escape(channel)}</b>.\n"
                        f"Please add <b>@{html.escape(bot_username)}</b> as an <b>Administrator</b> in "
                        f"<b>@{html.escape(channel)}</b> so members can be verified.\n"
                        f"<i>Access is blocked fail-closed until fixed.</i>"
                    )
                    for aid in settings.admin_ids:
                        try:
                            await admin_bot.send_message(aid, warn)
                        except Exception:
                            pass
        except Exception as exc:
            logger.error(
                "Force-Join startup check ERROR for @%s: %s (fail-closed active)",
                bot_username,
                _safe_err(exc, bot.token),
            )
            if admin_bot is not None and settings.admin_ids:
                warn = (
                    f"🚨 <b>Force-Join Startup Check Failed</b>\n\n"
                    f"@{html.escape(bot_username)} could not verify membership in the Force-Join channel.\n"
                    f"Error: <code>{html.escape(_safe_err(exc, bot.token)[:180])}</code>\n"
                    f"Please add <b>@{html.escape(bot_username)}</b> as an <b>Administrator</b> in your channel.\n"
                    f"<i>Access is blocked fail-closed until fixed.</i>"
                )
                for aid in settings.admin_ids:
                    try:
                        await admin_bot.send_message(aid, warn)
                    except Exception:
                        pass

    try:
        await _verify_force_join_admin()
        try:
            await bot.delete_webhook(drop_pending_updates=True)
        except Exception as exc:
            logger.warning("delete_webhook warning (continuing): %s", exc)
        allowed_updates = dp.resolve_used_update_types()
        logger.info("Polling allowed_updates: %s", allowed_updates)
        if admin_dp is not None and admin_bot is not None:
            async def _supervise_admin() -> None:
                backoff = 2
                while True:
                    try:
                        await admin_bot.me()
                        await admin_dp.start_polling(admin_bot, handle_signals=False)
                        return
                    except asyncio.CancelledError:
                        raise
                    except Exception as exc:
                        logger.warning(
                            "Admin polling crashed (%s); restarting in %ds",
                            _safe_err(exc, admin_bot.token),
                            backoff,
                        )
                        await asyncio.sleep(backoff)
                        backoff = min(60, backoff * 2)

            async def _run_both() -> None:
                from .admin_bot import daily_digest_loop

                adm_task = asyncio.create_task(_supervise_admin())
                digest_task = asyncio.create_task(daily_digest_loop(admin_bot, db, settings, bot_username))
                try:
                    await dp.start_polling(bot, handle_signals=True, allowed_updates=allowed_updates)
                finally:
                    try:
                        await admin_dp.stop_polling()
                    except Exception:
                        pass
                    for t in (adm_task, digest_task):
                        t.cancel()
                        try:
                            await t
                        except asyncio.CancelledError:
                            pass

            await _run_both()
        else:
            await dp.start_polling(bot, allowed_updates=allowed_updates)
    finally:
        if health_runner is not None:
            await health_runner.cleanup()
        if admin_bot is not None:
            await admin_bot.session.close()
        await db.close()
        await bot.session.close()


def main() -> None:
    try:
        asyncio.run(run_bot())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Bot stopped cleanly.")


if __name__ == "__main__":
    main()
