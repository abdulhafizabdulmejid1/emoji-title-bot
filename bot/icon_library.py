"""Real-artwork icon & sticker pack library for Trading/P2P Exchangers, Bot Developers, Channel Owners & JOIN BIRR.

ZERO fake clip-art / letter-circle placeholders!
Sources (all open-source, MIT/official):
- User's real uploaded JOIN BIRR logo (assets/icons/joinbirr.png)
- spothq/cryptocurrency-icons (128x128 transparent PNG official crypto coin logos)
- trustwallet/assets (official TON & TRON transparent PNG logos)
- microsoft/fluentui-emoji (256x256 glossy 3D transparent PNG icons)

Fetched lazily over HTTPS & cached under data/icon_cache/ (< 5 MB RAM on AletCloud 256 MiB!).
"""
from __future__ import annotations

import asyncio
import io
import logging
import math
from dataclasses import dataclass
from pathlib import Path

import aiohttp
from PIL import Image, ImageDraw, ImageFilter

from .config import BASE_DIR
from .renderer import RenderedEmoji, _image_to_png_bytes

logger = logging.getLogger(__name__)

ASSETS_DIR = BASE_DIR / "assets" / "icons"
CACHE_DIR = BASE_DIR / "data" / "icon_cache"
SIZE = 512

CRYPTO_BASE = "https://raw.githubusercontent.com/spothq/cryptocurrency-icons/master/128/color"
TW_BASE = "https://raw.githubusercontent.com/trustwallet/assets/master/blockchains"
FLUENT_3D = "https://raw.githubusercontent.com/microsoft/fluentui-emoji/main/assets"


@dataclass(frozen=True)
class RemoteIcon:
    slug: str
    label: str
    emoji: str
    url: str


@dataclass(frozen=True)
class IconPackSpec:
    key: str
    title: str
    category: str          # "featured" | "trading" | "botdev" | "channel"
    emoji: str
    description: str
    items: tuple[RemoteIcon, ...] = ()
    local_logo: str = ""
    aliases: tuple[str, ...] = ()


CRYPTO_ICONS: tuple[RemoteIcon, ...] = (
    RemoteIcon("usdt", "USDT (Tether)", "💵", f"{CRYPTO_BASE}/usdt.png"),
    RemoteIcon("usdc", "USDC", "💲", f"{CRYPTO_BASE}/usdc.png"),
    RemoteIcon("btc", "Bitcoin (BTC)", "₿", f"{CRYPTO_BASE}/btc.png"),
    RemoteIcon("eth", "Ethereum (ETH)", "💎", f"{CRYPTO_BASE}/eth.png"),
    RemoteIcon("ton", "TON", "💎", f"{TW_BASE}/ton/info/logo.png"),
    RemoteIcon("bnb", "BNB", "🟡", f"{CRYPTO_BASE}/bnb.png"),
    RemoteIcon("trx", "TRON (TRC20)", "🔴", f"{TW_BASE}/tron/info/logo.png"),
    RemoteIcon("sol", "Solana (SOL)", "🟣", f"{CRYPTO_BASE}/sol.png"),
    RemoteIcon("ltc", "Litecoin (LTC)", "🪙", f"{CRYPTO_BASE}/ltc.png"),
    RemoteIcon("xrp", "XRP", "⚪", f"{CRYPTO_BASE}/xrp.png"),
    RemoteIcon("doge", "Dogecoin", "🐕", f"{CRYPTO_BASE}/doge.png"),
    RemoteIcon("dai", "DAI", "🟡", f"{CRYPTO_BASE}/dai.png"),
)

TRADING_3D_ICONS: tuple[RemoteIcon, ...] = (
    RemoteIcon("chart_up", "Chart Up", "📈", f"{FLUENT_3D}/Chart%20increasing/3D/chart_increasing_3d.png"),
    RemoteIcon("chart_down", "Chart Down", "📉", f"{FLUENT_3D}/Chart%20decreasing/3D/chart_decreasing_3d.png"),
    RemoteIcon("money_bag", "Money Bag", "💰", f"{FLUENT_3D}/Money%20bag/3D/money_bag_3d.png"),
    RemoteIcon("dollar", "Dollar Cash", "💵", f"{FLUENT_3D}/Dollar%20banknote/3D/dollar_banknote_3d.png"),
    RemoteIcon("credit_card", "Card", "💳", f"{FLUENT_3D}/Credit%20card/3D/credit_card_3d.png"),
    RemoteIcon("bank", "Bank", "🏦", f"{FLUENT_3D}/Bank/3D/bank_3d.png"),
    RemoteIcon("handshake", "P2P Deal", "🤝", f"{FLUENT_3D}/Handshake/3D/handshake_3d.png"),
    RemoteIcon("shield", "Escrow Shield", "🛡️", f"{FLUENT_3D}/Shield/3D/shield_3d.png"),
    RemoteIcon("locked", "Secure Lock", "🔒", f"{FLUENT_3D}/Locked/3D/locked_3d.png"),
    RemoteIcon("exchange", "Swap", "💱", f"{FLUENT_3D}/Currency%20exchange/3D/currency_exchange_3d.png"),
    RemoteIcon("check", "Verified", "✅", f"{FLUENT_3D}/Check%20mark%20button/3D/check_mark_button_3d.png"),
    RemoteIcon("hourglass", "Pending", "⏳", f"{FLUENT_3D}/Hourglass%20not%20done/3D/hourglass_not_done_3d.png"),
)

BOTDEV_3D_ICONS: tuple[RemoteIcon, ...] = (
    RemoteIcon("robot", "Bot", "🤖", f"{FLUENT_3D}/Robot/3D/robot_3d.png"),
    RemoteIcon("gear", "Settings", "⚙️", f"{FLUENT_3D}/Gear/3D/gear_3d.png"),
    RemoteIcon("laptop", "Code", "💻", f"{FLUENT_3D}/Laptop/3D/laptop_3d.png"),
    RemoteIcon("wrench", "Tools", "🔧", f"{FLUENT_3D}/Wrench/3D/wrench_3d.png"),
    RemoteIcon("zap", "Fast API", "⚡", f"{FLUENT_3D}/High%20voltage/3D/high_voltage_3d.png"),
    RemoteIcon("key", "Token / Key", "🔑", f"{FLUENT_3D}/Key/3D/key_3d.png"),
    RemoteIcon("link", "Webhook / Link", "🔗", f"{FLUENT_3D}/Link/3D/link_3d.png"),
    RemoteIcon("package", "Deploy Pkg", "📦", f"{FLUENT_3D}/Package/3D/package_3d.png"),
    RemoteIcon("rocket", "Launch", "🚀", f"{FLUENT_3D}/Rocket/3D/rocket_3d.png"),
    RemoteIcon("bug", "Bug / Debug", "🐛", f"{FLUENT_3D}/Bug/3D/bug_3d.png"),
    RemoteIcon("cloud", "Cloud Host", "☁️", f"{FLUENT_3D}/Cloud/3D/cloud_3d.png"),
    RemoteIcon("plug", "Integration", "🔌", f"{FLUENT_3D}/Electric%20plug/3D/electric_plug_3d.png"),
)

CHANNEL_3D_ICONS: tuple[RemoteIcon, ...] = (
    RemoteIcon("announce", "Announcement", "📢", f"{FLUENT_3D}/Loudspeaker/3D/loudspeaker_3d.png"),
    RemoteIcon("bell", "Alerts", "🔔", f"{FLUENT_3D}/Bell/3D/bell_3d.png"),
    RemoteIcon("pin", "Pinned", "📌", f"{FLUENT_3D}/Pushpin/3D/pushpin_3d.png"),
    RemoteIcon("crown", "Admin / VIP", "👑", f"{FLUENT_3D}/Crown/3D/crown_3d.png"),
    RemoteIcon("gem", "Diamond", "💎", f"{FLUENT_3D}/Gem%20stone/3D/gem_stone_3d.png"),
    RemoteIcon("fire", "Trending", "🔥", f"{FLUENT_3D}/Fire/3D/fire_3d.png"),
    RemoteIcon("star", "Featured", "⭐", f"{FLUENT_3D}/Star/3D/star_3d.png"),
    RemoteIcon("gift", "Giveaway", "🎁", f"{FLUENT_3D}/Wrapped%20gift/3D/wrapped_gift_3d.png"),
    RemoteIcon("trophy", "Winner", "🏆", f"{FLUENT_3D}/Trophy/3D/trophy_3d.png"),
    RemoteIcon("ticket", "Promo / Pass", "🎟️", f"{FLUENT_3D}/Admission%20tickets/3D/admission_tickets_3d.png"),
    RemoteIcon("money_wings", "Earnings", "💸", f"{FLUENT_3D}/Money%20with%20wings/3D/money_with_wings_3d.png"),
    RemoteIcon("sparkles", "New / Shine", "✨", f"{FLUENT_3D}/Sparkles/3D/sparkles_3d.png"),
)

ICON_PACKS: dict[str, IconPackSpec] = {
    "joinbirr": IconPackSpec(
        key="joinbirr",
        title="JOIN BIRR Official",
        category="featured",
        emoji="💰",
        description="Official transparent JOIN BIRR logo (6 styles: Clean, Glow, Gold, White, Dark, Badge)",
        local_logo="joinbirr.png",
        aliases=("join birr", "join_birr", "jb", "joinbirr bot"),
    ),
    "crypto": IconPackSpec(
        key="crypto",
        title="Crypto & Exchanger Pack",
        category="trading",
        emoji="💱",
        description="Real official logos: USDT, USDC, BTC, ETH, TON, BNB, TRX, SOL, LTC, XRP, DOGE, DAI",
        items=CRYPTO_ICONS,
        aliases=("exchanger", "exchangers", "coins", "usdt", "btc", "eth", "ton", "bnb", "trx", "sol", "p2p crypto"),
    ),
    "trading": IconPackSpec(
        key="trading",
        title="P2P Trading & Escrow 3D",
        category="trading",
        emoji="📈",
        description="Charts, Money Bag, Cash, Card, Bank, Handshake, Escrow Shield, Lock, Swap, Verified, Pending",
        items=TRADING_3D_ICONS,
        aliases=("p2p", "escrow", "trade", "trader", "exchange", "finance", "signals"),
    ),
    "botdev": IconPackSpec(
        key="botdev",
        title="Bot Developer 3D",
        category="botdev",
        emoji="🤖",
        description="Bot, Settings, Laptop, Tools, Fast API, Token Key, Webhook Link, Package, Rocket, Bug, Cloud, Plug",
        items=BOTDEV_3D_ICONS,
        aliases=("bot dev", "botdev", "dev", "developer", "coding", "api"),
    ),
    "channel": IconPackSpec(
        key="channel",
        title="Channel Owner 3D",
        category="channel",
        emoji="📢",
        description="Announcement, Bell, Pin, Crown VIP, Diamond, Fire, Star, Giveaway Gift, Trophy, Ticket, Earnings, Sparkles",
        items=CHANNEL_3D_ICONS,
        aliases=("channel", "owner", "channel owner", "admin", "promo", "vip"),
    ),
}


def find_icon_pack_key(raw: str) -> str | None:
    q = " ".join((raw or "").strip().lower().split())
    if not q:
        return None
    if q in ICON_PACKS:
        return q
    for key, spec in ICON_PACKS.items():
        if q == spec.title.lower() or q in spec.aliases:
            return key
    return None


def _render_joinbirr_variants(as_sticker: bool) -> tuple[list[RenderedEmoji], list[Image.Image]]:
    jb_path = ASSETS_DIR / "joinbirr.png"
    if not jb_path.exists():
        raise FileNotFoundError("assets/icons/joinbirr.png is missing.")
    logo = Image.open(jb_path).convert("RGBA")
    variants = ["clean", "glow", "gold", "white", "dark", "badge"]
    target = 512 if as_sticker else 100
    tiles: list[RenderedEmoji] = []
    thumbs: list[Image.Image] = []

    for v in variants:
        canvas = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        if v == "clean":
            canvas.alpha_composite(logo.resize((468, 468), Image.Resampling.LANCZOS), (22, 22))
        elif v == "glow":
            g = Image.new("L", (SIZE, SIZE), 0)
            ImageDraw.Draw(g).ellipse((28, 28, 484, 484), fill=220)
            g_img = Image.new("RGBA", (SIZE, SIZE), (34, 197, 94, 255))
            g_img.putalpha(g.filter(ImageFilter.GaussianBlur(18)))
            canvas.alpha_composite(g_img)
            canvas.alpha_composite(logo.resize((440, 440), Image.Resampling.LANCZOS), (36, 36))
        elif v == "gold":
            ImageDraw.Draw(canvas).ellipse((14, 14, 498, 498), fill=(15, 23, 42, 255), outline=(250, 204, 21, 255), width=20)
            canvas.alpha_composite(logo.resize((436, 436), Image.Resampling.LANCZOS), (38, 38))
        elif v == "white":
            ImageDraw.Draw(canvas).rounded_rectangle((20, 20, 492, 492), radius=100, fill=(255, 255, 255, 255), outline=(22, 163, 74, 255), width=14)
            canvas.alpha_composite(logo.resize((420, 420), Image.Resampling.LANCZOS), (46, 46))
        elif v == "dark":
            ImageDraw.Draw(canvas).rounded_rectangle((20, 20, 492, 492), radius=100, fill=(11, 18, 32, 255), outline=(34, 197, 94, 255), width=14)
            canvas.alpha_composite(logo.resize((420, 420), Image.Resampling.LANCZOS), (46, 46))
        else:
            ImageDraw.Draw(canvas).ellipse((16, 16, 496, 496), fill=(22, 163, 74, 255))
            canvas.alpha_composite(logo.resize((444, 444), Image.Resampling.LANCZOS), (34, 34))

        final = canvas if target == SIZE else canvas.resize((target, target), Image.Resampling.LANCZOS)
        tiles.append(RenderedEmoji(f"joinbirr_{v}.png", _image_to_png_bytes(final), "static", "💰", f"JOIN BIRR ({v})"))
        thumbs.append(canvas.resize((160, 160), Image.Resampling.LANCZOS))
    return tiles, thumbs


async def _fetch_cached_png(session: aiohttp.ClientSession, pack_key: str, item: RemoteIcon) -> bytes | None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = CACHE_DIR / f"{pack_key}_{item.slug}.png"
    if cache_file.exists() and cache_file.stat().st_size > 200:
        return cache_file.read_bytes()
    try:
        async with session.get(item.url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
            if resp.status != 200:
                logger.warning("Icon download HTTP %d: %s", resp.status, item.url)
                return None
            data = await resp.read()
            if len(data) > 200:
                cache_file.write_bytes(data)
                return data
    except Exception as exc:
        logger.warning("Icon download error (%s): %s", item.slug, exc)
    return None


def _fit_centered_rgba(raw: bytes, size: int, pad_ratio: float = 0.08) -> Image.Image:
    src = Image.open(io.BytesIO(raw)).convert("RGBA")
    inner = max(1, int(round(size * (1.0 - pad_ratio * 2))))
    src.thumbnail((inner, inner), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.paste(src, ((size - src.width) // 2, (size - src.height) // 2), src)
    return canvas


def _compose_preview_sheet(thumbs: list[Image.Image]) -> bytes:
    cols = min(4, max(1, len(thumbs)))
    rows = math.ceil(len(thumbs) / cols)
    pad = 24
    cell = 160
    sheet = Image.new("RGBA", (cols * cell + (cols + 1) * pad, rows * cell + (rows + 1) * pad), (241, 245, 249, 255))
    for i, th in enumerate(thumbs):
        r, c = divmod(i, cols)
        sheet.alpha_composite(th, (pad + c * (cell + pad), pad + r * (cell + pad)))
    buf = io.BytesIO()
    sheet.convert("RGB").save(buf, format="PNG", optimize=True)
    return buf.getvalue()


async def build_icon_pack_assets(
    pack_key: str,
    as_sticker: bool = False,
) -> tuple[IconPackSpec, list[RenderedEmoji], bytes]:
    """Build real-artwork pack (100x100 custom_emoji OR 512x512 regular sticker). Never uses fake placeholders."""
    spec = ICON_PACKS[pack_key]
    if spec.local_logo:
        tiles, thumbs = _render_joinbirr_variants(as_sticker)
        return spec, tiles, _compose_preview_sheet(thumbs)

    target = 512 if as_sticker else 100
    async with aiohttp.ClientSession(headers={"User-Agent": "EmojiTitleBot/2.0"}) as session:
        raw_results = await asyncio.gather(*[_fetch_cached_png(session, pack_key, it) for it in spec.items])

    tiles = []
    thumbs = []
    for item, raw in zip(spec.items, raw_results):
        if not raw:
            continue
        im = _fit_centered_rgba(raw, target, pad_ratio=0.06)
        tiles.append(RenderedEmoji(f"{item.slug}.png", _image_to_png_bytes(im), "static", item.emoji, item.label))
        thumbs.append(_fit_centered_rgba(raw, 160, pad_ratio=0.08))

    if not tiles:
        raise RuntimeError(f"Could not download real artwork for '{spec.title}'. Please retry.")
    return spec, tiles, _compose_preview_sheet(thumbs)
