from __future__ import annotations

import asyncio
import json
import logging
import re
import socket
import time
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import aiohttp
import aiosqlite

from .presets import RenderOptions

logger = logging.getLogger(__name__)


class RefundPreWriteError(RuntimeError):
    """Raised when release_no_wm_credit fails before attempting any DB write."""


_TG_USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{5,32}$")


def normalize_channel_username(raw: Any, default: str = "tgbotdevelopement") -> str:
    """Normalize a Telegram channel reference (URL, @handle, or bare name) to bare username."""
    s = str(raw or "").strip()
    s = re.sub(r"^https?://(?:www\.)?(?:t\.me|telegram\.me)/", "", s, flags=re.IGNORECASE)
    s = re.sub(r"^(?:t\.me|telegram\.me)/", "", s, flags=re.IGNORECASE)
    s = s.split("?", 1)[0].split("#", 1)[0].strip("/")
    if "/" in s:
        s = s.split("/", 1)[0]
    s = s.lstrip("@").strip()
    return s if _TG_USERNAME_RE.fullmatch(s) else default


@dataclass
class UserPrefs:
    user_id: int
    lang: str
    default_style: str
    default_color: str
    default_font: str
    default_fmt: str
    default_anim: str


@dataclass
class PackRecord:
    id: int
    user_id: int
    short_name: str
    title: str
    sticker_format: str
    emoji_count: int
    created_at: int
    source: str = "created"           # "created" | "imported" | "merged"
    needs_repainting: bool = False
    emoji_items: list[dict[str, Any]] = field(default_factory=list)


_USERNAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{3,31}$")


class _PremiumMetaMixin:
    """Username- and ID-based Full Premium grants (strictly separate from ADMIN_IDS)."""

    _meta_lock: asyncio.Lock
    _seen_usernames: dict[int, str]
    _seen_tg_langs: dict[int, str]
    _prem_cache: tuple[float, dict[str, Any]] | None

    def _init_premium_cache(self) -> None:
        self._seen_usernames = {}
        self._seen_tg_langs = {}
        self._prem_cache = None

    async def _get_meta_cached(self, ttl: float = 10.0) -> dict[str, Any]:
        now = time.monotonic()
        if self._prem_cache is not None and (now - self._prem_cache[0]) < ttl:
            return self._prem_cache[1]
        meta = await self._load_meta()  # type: ignore[attr-defined]
        self._prem_cache = (now, meta)
        return meta

    def _invalidate_meta_cache(self) -> None:
        self._prem_cache = None

    @staticmethod
    def _parse_premium_target(raw: str) -> tuple[str | None, int | None]:
        cleaned = (raw or "").strip().split()[0] if (raw or "").strip() else ""
        if cleaned.startswith("@"):
            cleaned = cleaned[1:]
        if not cleaned:
            return None, None
        if cleaned.isdigit() and int(cleaned) > 0:
            return None, int(cleaned)
        if _USERNAME_RE.match(cleaned):
            return cleaned.lower(), None
        return None, None

    async def remember_username(self, user_id: int, username: str) -> None:
        uid = int(user_id)
        if uid <= 0:
            return
        norm = (username or "").strip().lstrip("@").lower()
        if uid in self._seen_usernames and self._seen_usernames[uid] == norm:
            return
        async with self._meta_lock:
            meta = await self._load_meta()  # type: ignore[attr-defined]
            unames: dict[str, str] = meta.setdefault("usernames", {})
            k = str(uid)
            changed = False
            if norm:
                if unames.get(k) != norm:
                    unames[k] = norm
                    changed = True
                # Bind a pending username grant to this numeric ID ONCE; never transfer a linked grant!
                prem = meta.setdefault("premium", {})
                by_user: dict[str, Any] = prem.setdefault("by_username", {})
                if norm in by_user:
                    entry = by_user[norm]
                    linked_id = entry.get("user_id")
                    if linked_id is None:
                        entry["user_id"] = uid
                        changed = True
                        by_id: dict[str, Any] = prem.setdefault("by_id", {})
                        if k not in by_id:
                            by_id[k] = {
                                "username": norm,
                                "granted_by": entry.get("granted_by", 0),
                                "ts": entry.get("ts", int(time.time())),
                            }
                            changed = True
            elif k in unames:
                unames.pop(k, None)
                changed = True
            if changed:
                await self._save_meta(meta)  # type: ignore[attr-defined]
                self._invalidate_meta_cache()
        if len(self._seen_usernames) > 2000:
            self._seen_usernames.clear()
        self._seen_usernames[uid] = norm

    async def remember_tg_lang(self, user_id: int, language_code: str | None) -> None:
        """Record Telegram's automatic user.language_code (separate from chosen bot UI language)."""
        uid = int(user_id)
        if uid <= 0 or not language_code:
            return
        norm = language_code.strip().lower().replace("_", "-")[:12]
        if not norm:
            return
        if self._seen_tg_langs.get(uid) == norm:
            return
        async with self._meta_lock:
            meta = await self._load_meta()  # type: ignore[attr-defined]
            tg_langs: dict[str, str] = meta.setdefault("tg_langs", {})
            if tg_langs.get(str(uid)) != norm:
                tg_langs[str(uid)] = norm
                await self._save_meta(meta)  # type: ignore[attr-defined]
                self._invalidate_meta_cache()
        if len(self._seen_tg_langs) > 2000:
            self._seen_tg_langs.clear()
        self._seen_tg_langs[uid] = norm

    async def set_user_country(self, user_id: int, country_code: str) -> None:
        uid = int(user_id)
        if uid <= 0:
            return
        code = (country_code or "").strip().upper()[:8]
        if not code:
            return
        async with self._meta_lock:
            meta = await self._load_meta()  # type: ignore[attr-defined]
            countries: dict[str, str] = meta.setdefault("countries", {})
            countries[str(uid)] = code
            await self._save_meta(meta)  # type: ignore[attr-defined]
            self._invalidate_meta_cache()

    async def tg_lang_breakdown(self) -> list[tuple[str, int]]:
        meta = await self._get_meta_cached(ttl=15.0)
        counts: dict[str, int] = {}
        for lg in (meta.get("tg_langs") or {}).values():
            key = str(lg or "unknown").lower()
            counts[key] = counts.get(key, 0) + 1
        return sorted(counts.items(), key=lambda x: (-x[1], x[0]))

    async def country_breakdown(self) -> list[tuple[str, int]]:
        meta = await self._get_meta_cached(ttl=15.0)
        counts: dict[str, int] = {}
        for cc in (meta.get("countries") or {}).values():
            key = str(cc or "OTHER").upper()
            counts[key] = counts.get(key, 0) + 1
        return sorted(counts.items(), key=lambda x: (-x[1], x[0]))

    async def grant_premium(self, raw_target: str, granted_by: int = 0) -> tuple[bool, str, int | None]:
        uname, uid = self._parse_premium_target(raw_target)
        if uname is None and uid is None:
            return False, "", None
        now = int(time.time())
        async with self._meta_lock:
            meta = await self._load_meta()  # type: ignore[attr-defined]
            prem = meta.setdefault("premium", {})
            by_user: dict[str, Any] = prem.setdefault("by_username", {})
            by_id: dict[str, Any] = prem.setdefault("by_id", {})
            unames: dict[str, str] = meta.get("usernames") or {}
            matched_id: int | None = uid
            if uname is not None:
                # Find any known user_id matching this username (case-insensitive)
                for k_id, k_un in unames.items():
                    if str(k_un).lower() == uname and str(k_id).isdigit():
                        matched_id = int(k_id)
                        break
                by_user[uname] = {"granted_by": int(granted_by), "ts": now, "user_id": matched_id}
                if matched_id is not None:
                    by_id[str(matched_id)] = {"username": uname, "granted_by": int(granted_by), "ts": now}
                label = f"@{uname}"
            else:
                assert uid is not None
                known_un = str(unames.get(str(uid)) or "")
                by_id[str(uid)] = {"username": known_un, "granted_by": int(granted_by), "ts": now}
                label = f"@{known_un}" if known_un else str(uid)
            await self._save_meta(meta)  # type: ignore[attr-defined]
            self._invalidate_meta_cache()
        return True, label, matched_id

    async def revoke_premium(self, raw_target: str) -> tuple[bool, str]:
        uname, uid = self._parse_premium_target(raw_target)
        if uname is None and uid is None:
            return False, ""
        removed = False
        async with self._meta_lock:
            meta = await self._load_meta()  # type: ignore[attr-defined]
            prem = meta.get("premium") or {}
            by_user: dict[str, Any] = prem.get("by_username") or {}
            by_id: dict[str, Any] = prem.get("by_id") or {}
            unames: dict[str, str] = meta.get("usernames") or {}
            if uname is not None:
                entry = by_user.pop(uname, None)
                if entry is not None:
                    removed = True
                    linked_id = entry.get("user_id")
                    if linked_id is not None and by_id.pop(str(linked_id), None) is not None:
                        removed = True
                for k_id in list(by_id.keys()):
                    rec_un = str((by_id.get(k_id) or {}).get("username") or "").lower()
                    cur_un = str(unames.get(k_id) or "").lower()
                    if rec_un == uname or cur_un == uname:
                        by_id.pop(k_id, None)
                        removed = True
                label = f"@{uname}"
            else:
                assert uid is not None
                entry = by_id.pop(str(uid), None)
                if entry is not None:
                    removed = True
                    linked_un = str(entry.get("username") or "").lower()
                    if linked_un and by_user.pop(linked_un, None) is not None:
                        removed = True
                known_un = str(unames.get(str(uid)) or "").lower()
                if known_un and by_user.pop(known_un, None) is not None:
                    removed = True
                label = f"@{known_un}" if known_un else str(uid)
            if removed:
                await self._save_meta(meta)  # type: ignore[attr-defined]
                self._invalidate_meta_cache()
        return removed, label

    async def is_premium_user(self, user_id: int, username: str = "") -> bool:
        meta = await self._get_meta_cached(ttl=10.0)
        prem = meta.get("premium") or {}
        if not prem:
            return False
        by_id: dict[str, Any] = prem.get("by_id") or {}
        by_user: dict[str, Any] = prem.get("by_username") or {}
        uid = int(user_id)
        if str(uid) in by_id:
            return True
        un = (username or "").strip().lstrip("@").lower()
        if not un:
            un = str((meta.get("usernames") or {}).get(str(uid)) or "").lower()
        if un and un in by_user:
            linked_id = (by_user[un] or {}).get("user_id")
            return linked_id is None or int(linked_id) == uid
        return False

    async def list_premium_users(self) -> list[dict[str, Any]]:
        meta = await self._get_meta_cached(ttl=5.0)
        prem = meta.get("premium") or {}
        by_user: dict[str, Any] = prem.get("by_username") or {}
        by_id: dict[str, Any] = prem.get("by_id") or {}
        unames: dict[str, str] = meta.get("usernames") or {}
        out: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for uname, info in sorted(by_user.items()):
            linked_id = info.get("user_id")
            if linked_id is not None:
                seen_ids.add(str(linked_id))
            out.append({"username": uname, "user_id": linked_id, "ts": int(info.get("ts") or 0)})
        for k_id, info in sorted(by_id.items()):
            if k_id in seen_ids:
                continue
            un = str((info or {}).get("username") or unames.get(k_id) or "")
            out.append({"username": un, "user_id": int(k_id) if k_id.isdigit() else None, "ts": int((info or {}).get("ts") or 0)})
        return out

    async def get_bot_settings(self) -> dict[str, Any]:
        """Runtime bot settings stored in -999 meta JSON (no schema migration required)."""
        meta = await self._get_meta_cached(ttl=10.0)
        cfg = meta.get("bot_settings") or {}
        return {
            "force_join_enabled": bool(cfg.get("force_join_enabled", True)),
            "force_join_channel": normalize_channel_username(cfg.get("force_join_channel")),
            "stars_price": max(1, int(cfg.get("stars_price") or 100)),
        }

    async def set_bot_setting(self, key: str, value: Any) -> dict[str, Any]:
        if key not in ("force_join_enabled", "force_join_channel", "stars_price"):
            raise ValueError(f"Unsupported setting: {key}")
        if key == "force_join_channel":
            value = normalize_channel_username(value)
        async with self._meta_lock:
            meta = await self._load_meta()  # type: ignore[attr-defined]
            cfg = meta.setdefault("bot_settings", {})
            cfg[key] = value
            await self._save_meta(meta)  # type: ignore[attr-defined]
            self._invalidate_meta_cache()
        return await self.get_bot_settings()

    async def record_stars_payment(self, user_id: int, charge_id: str, amount: int) -> bool:
        """Idempotently record a Telegram Stars (XTR) payment and return True if newly recorded."""
        cid = (charge_id or "").strip()
        if not cid:
            return False
        async with self._meta_lock:
            meta = await self._load_meta()  # type: ignore[attr-defined]
            pays: dict[str, Any] = meta.setdefault("stars_payments", {})
            if cid in pays:
                return False
            pays[cid] = {"user_id": int(user_id), "amount": int(amount), "ts": int(time.time())}
            await self._save_meta(meta)  # type: ignore[attr-defined]
            self._invalidate_meta_cache()
        return True

    async def stars_stats(self) -> tuple[int, int]:
        """Return (total_payments_count, total_stars_earned)."""
        meta = await self._get_meta_cached(ttl=15.0)
        pays = meta.get("stars_payments") or {}
        total_cnt = len(pays)
        total_stars = sum(int((v or {}).get("amount") or 0) for v in pays.values())
        return total_cnt, total_stars

    # ---------- Promo / Redeem Codes ----------
    async def create_promo_code(self, code: str, max_uses: int = 10, created_by: int = 0) -> tuple[bool, str]:
        norm = re.sub(r"[^A-Za-z0-9_-]", "", (code or "").strip()).upper()[:24]
        if len(norm) < 3:
            return False, "Code must be 3–24 letters/numbers."
        uses = max(1, min(int(max_uses), 10000))
        async with self._meta_lock:
            meta = await self._load_meta()  # type: ignore[attr-defined]
            promos: dict[str, Any] = meta.setdefault("promo_codes", {})
            if norm in promos:
                return False, f"Code {norm} already exists. Delete it first with /delcode {norm}."
            promos[norm] = {
                "max_uses": uses,
                "used_by": [],
                "created_by": int(created_by),
                "ts": int(time.time()),
            }
            await self._save_meta(meta)  # type: ignore[attr-defined]
            self._invalidate_meta_cache()
        return True, norm

    async def delete_promo_code(self, code: str) -> bool:
        norm = (code or "").strip().upper()
        async with self._meta_lock:
            meta = await self._load_meta()  # type: ignore[attr-defined]
            promos: dict[str, Any] = meta.get("promo_codes") or {}
            if norm not in promos:
                return False
            promos.pop(norm, None)
            await self._save_meta(meta)  # type: ignore[attr-defined]
            self._invalidate_meta_cache()
        return True

    async def list_promo_codes(self) -> list[dict[str, Any]]:
        meta = await self._get_meta_cached(ttl=5.0)
        promos: dict[str, Any] = meta.get("promo_codes") or {}
        return [
            {
                "code": code,
                "used": len(info.get("used_by") or []),
                "max_uses": int(info.get("max_uses") or 1),
            }
            for code, info in sorted(promos.items())
        ]

    async def redeem_promo_code(self, code: str, user_id: int) -> tuple[bool, str]:
        norm = (code or "").strip().upper()
        uid = int(user_id)
        if not norm or uid <= 0:
            return False, "invalid"
        async with self._meta_lock:
            meta = await self._load_meta()  # type: ignore[attr-defined]
            promos: dict[str, Any] = meta.get("promo_codes") or {}
            info = promos.get(norm)
            if not info:
                return False, "not_found"
            used_by: list[int] = [int(x) for x in (info.get("used_by") or [])]
            if uid in used_by:
                return False, "already_used"
            max_uses = int(info.get("max_uses") or 1)
            if len(used_by) >= max_uses:
                return False, "exhausted"
            used_by.append(uid)
            info["used_by"] = used_by
            # Grant Full PRO immediately by numeric ID
            prem = meta.setdefault("premium", {})
            by_id: dict[str, Any] = prem.setdefault("by_id", {})
            unames: dict[str, str] = meta.get("usernames") or {}
            by_id[str(uid)] = {
                "username": str(unames.get(str(uid)) or ""),
                "granted_by": 0,
                "promo": norm,
                "ts": int(time.time()),
            }
            await self._save_meta(meta)  # type: ignore[attr-defined]
            self._invalidate_meta_cache()
        return True, "ok"

    # ---------- User Favorite Style Preset ----------
    async def save_favorite_style(self, user_id: int, style_data: dict[str, Any]) -> None:
        uid = int(user_id)
        if uid <= 0:
            return
        allowed = ("font", "color", "style", "animation", "mode", "lines", "fmt")
        clean = {k: style_data[k] for k in allowed if k in style_data}
        async with self._meta_lock:
            meta = await self._load_meta()  # type: ignore[attr-defined]
            favs: dict[str, Any] = meta.setdefault("fav_styles", {})
            favs[str(uid)] = clean
            await self._save_meta(meta)  # type: ignore[attr-defined]
            self._invalidate_meta_cache()

    async def get_favorite_style(self, user_id: int) -> dict[str, Any] | None:
        meta = await self._get_meta_cached(ttl=15.0)
        fav = (meta.get("fav_styles") or {}).get(str(int(user_id)))
        return dict(fav) if isinstance(fav, dict) else None

    # ---------- Daily Growth Digest Snapshot ----------
    async def get_digest_snapshot(self) -> dict[str, int] | None:
        meta = await self._get_meta_cached(ttl=15.0)
        snap = meta.get("digest_snapshot")
        return dict(snap) if isinstance(snap, dict) else None

    async def save_digest_snapshot(self, snapshot: dict[str, int]) -> None:
        async with self._meta_lock:
            meta = await self._load_meta()  # type: ignore[attr-defined]
            meta["digest_snapshot"] = {
                "users": int(snapshot.get("users", 0)),
                "packs": int(snapshot.get("packs", 0)),
                "emojis": int(snapshot.get("emojis", 0)),
                "refs": int(snapshot.get("refs", 0)),
                "stars_cnt": int(snapshot.get("stars_cnt", 0)),
                "stars_sum": int(snapshot.get("stars_sum", 0)),
                "ts": int(time.time()),
            }
            await self._save_meta(meta)  # type: ignore[attr-defined]
            self._invalidate_meta_cache()


class Database(_PremiumMetaMixin):
    def __init__(self, path: Path, default_lang: str = "en") -> None:
        self.path = path
        self.default_lang = default_lang
        self._conn: aiosqlite.Connection | None = None
        self._meta_lock = asyncio.Lock()
        self._user_locks: dict[int, asyncio.Lock] = {}
        self._draft_mem: dict[tuple[int, int], RenderOptions] = {}
        self._init_premium_cache()

    def _user_lock(self, uid: int) -> asyncio.Lock:
        if len(self._user_locks) > 1000:
            idle = [k for k, lk in self._user_locks.items() if k != uid and not lk.locked() and not getattr(lk, "_waiters", None)]
            for k in idle[:500]:
                self._user_locks.pop(k, None)
        lock = self._user_locks.get(uid)
        if lock is None:
            lock = asyncio.Lock()
            self._user_locks[uid] = lock
        return lock

    def bind_draft_mem(self, user_id: int, msg_id: int | None, opts: RenderOptions) -> None:
        if msg_id is None:
            return
        if len(self._draft_mem) > 2000:
            for k in list(self._draft_mem.keys())[:500]:
                self._draft_mem.pop(k, None)
        self._draft_mem[(int(user_id), int(msg_id))] = opts

    async def connect(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(str(self.path))
        self._conn.row_factory = aiosqlite.Row
        await self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                lang TEXT NOT NULL DEFAULT 'am',
                default_style TEXT NOT NULL DEFAULT 'pill',
                default_color TEXT NOT NULL DEFAULT 'diamond',
                default_font TEXT NOT NULL DEFAULT 'bold',
                default_fmt TEXT NOT NULL DEFAULT 'tgs',
                default_anim TEXT NOT NULL DEFAULT 'shimmer',
                draft_json TEXT,
                pending_action TEXT,
                created_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS packs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                short_name TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                sticker_format TEXT NOT NULL,
                emoji_count INTEGER NOT NULL DEFAULT 0,
                source TEXT NOT NULL DEFAULT 'created',
                needs_repainting INTEGER NOT NULL DEFAULT 0,
                emoji_items_json TEXT,
                created_at INTEGER NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            );

            CREATE INDEX IF NOT EXISTS idx_packs_user ON packs (user_id, created_at DESC);
            """
        )
        cur = await self._conn.execute("PRAGMA table_info(packs)")
        cols = {row["name"] for row in await cur.fetchall()}
        if "source" not in cols:
            await self._conn.execute("ALTER TABLE packs ADD COLUMN source TEXT NOT NULL DEFAULT 'created'")
        if "needs_repainting" not in cols:
            await self._conn.execute("ALTER TABLE packs ADD COLUMN needs_repainting INTEGER NOT NULL DEFAULT 0")
        if "emoji_items_json" not in cols:
            await self._conn.execute("ALTER TABLE packs ADD COLUMN emoji_items_json TEXT")
        await self._conn.commit()

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    @property
    def conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Database not connected")
        return self._conn

    @staticmethod
    def _row_to_pack(r: aiosqlite.Row) -> PackRecord:
        items_raw = r["emoji_items_json"] if "emoji_items_json" in r.keys() else None
        try:
            items = json.loads(items_raw) if items_raw else []
        except json.JSONDecodeError:
            items = []
        return PackRecord(
            id=r["id"],
            user_id=r["user_id"],
            short_name=r["short_name"],
            title=r["title"],
            sticker_format=r["sticker_format"],
            emoji_count=r["emoji_count"],
            created_at=r["created_at"],
            source=r["source"] if "source" in r.keys() else "created",
            needs_repainting=bool(r["needs_repainting"]) if "needs_repainting" in r.keys() else False,
            emoji_items=items if isinstance(items, list) else [],
        )

    async def ensure_user(self, user_id: int) -> UserPrefs:
        now = int(time.time())
        await self.conn.execute(
            """
            INSERT OR IGNORE INTO users
                (user_id, lang, default_style, default_color, default_font, default_fmt, default_anim, created_at)
            VALUES (?, ?, 'pill', 'diamond', 'bold', 'tgs', 'shimmer', ?)
            """,
            (user_id, self.default_lang, now),
        )
        await self.conn.commit()
        cur = await self.conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        assert row is not None
        return UserPrefs(
            user_id=row["user_id"],
            lang=row["lang"],
            default_style=row["default_style"],
            default_color=row["default_color"],
            default_font=row["default_font"],
            default_fmt=row["default_fmt"],
            default_anim=row["default_anim"],
        )

    async def update_pref(self, user_id: int, field: str, value: str) -> None:
        allowed = {"lang", "default_style", "default_color", "default_font", "default_fmt", "default_anim"}
        if field not in allowed:
            raise ValueError(f"Disallowed preference field: {field}")
        await self.ensure_user(user_id)
        await self.conn.execute(f"UPDATE users SET {field} = ? WHERE user_id = ?", (value, user_id))
        await self.conn.commit()

    async def set_pending_action(self, user_id: int, action: str | None) -> None:
        uid = int(user_id)
        async with self._user_lock(uid):
            await self.ensure_user(uid)
            await self.conn.execute("UPDATE users SET pending_action = ? WHERE user_id = ?", (action, uid))
            await self.conn.commit()

    async def replace_pending_action_if_eq(self, user_id: int, expected: str, new_value: str) -> bool:
        uid = int(user_id)
        async with self._user_lock(uid):
            await self.ensure_user(uid)
            cur = await self.conn.execute(
                "UPDATE users SET pending_action = ? WHERE user_id = ? AND pending_action = ?",
                (new_value, uid, expected),
            )
            await self.conn.commit()
            return (cur.rowcount or 0) > 0

    async def get_pending_action(self, user_id: int) -> str | None:
        await self.ensure_user(user_id)
        cur = await self.conn.execute("SELECT pending_action FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        return row["pending_action"] if row else None

    async def save_draft(
        self,
        user_id: int,
        opts: RenderOptions,
        sync: bool = False,
        msg_id: int | None = None,
    ) -> None:
        uid = int(user_id)
        if msg_id is not None:
            self.bind_draft_mem(uid, msg_id, opts)
        async with self._user_lock(uid):
            await self.ensure_user(uid)
            msgs: dict[str, dict[str, Any]] = {}
            cur = await self.conn.execute("SELECT draft_json FROM users WHERE user_id = ?", (uid,))
            row = await cur.fetchone()
            if row and row["draft_json"]:
                try:
                    old = json.loads(row["draft_json"])
                    if isinstance(old.get("_msgs"), dict):
                        msgs = dict(old["_msgs"])
                except Exception:
                    pass
            if msg_id is not None:
                mk = str(int(msg_id))
                msgs.pop(mk, None)
                msgs[mk] = dict(opts.__dict__)
                while len(msgs) > 12:
                    msgs.pop(next(iter(msgs)))
            body: dict[str, Any] = dict(opts.__dict__)
            if msgs:
                body["_msgs"] = msgs
            payload = json.dumps(body, ensure_ascii=False)
            await self.conn.execute("UPDATE users SET draft_json = ? WHERE user_id = ?", (payload, uid))
            await self.conn.commit()

    async def get_draft(self, user_id: int, msg_id: int | None = None) -> RenderOptions | None:
        uid = int(user_id)
        if msg_id is not None:
            mem = self._draft_mem.get((uid, int(msg_id)))
            if mem is not None:
                return mem
        await self.ensure_user(uid)
        cur = await self.conn.execute("SELECT draft_json FROM users WHERE user_id = ?", (uid,))
        row = await cur.fetchone()
        if not row or not row["draft_json"]:
            return None
        data = json.loads(row["draft_json"])
        valid = set(RenderOptions.__dataclass_fields__.keys())
        if msg_id is not None and isinstance(data.get("_msgs"), dict):
            sub = data["_msgs"].get(str(int(msg_id)))
            if isinstance(sub, dict):
                return RenderOptions(**{k: v for k, v in sub.items() if k in valid})
        return RenderOptions(**{k: v for k, v in data.items() if k in valid})

    @staticmethod
    def _virt_pack_id(short_name: str) -> int:
        return -(int(zlib.crc32(short_name.encode("utf-8")) & 0x3FFFFFFF) + 1)

    @classmethod
    def _dict_to_pack(cls, user_id: int, short_name: str, data: dict[str, Any]) -> PackRecord:
        return PackRecord(
            id=cls._virt_pack_id(short_name),
            user_id=int(user_id),
            short_name=short_name,
            title=str(data.get("title") or short_name),
            sticker_format=str(data.get("sticker_format") or "static"),
            emoji_count=int(data.get("emoji_count") or 0),
            created_at=int(data.get("created_at") or 0),
            source=str(data.get("source") or "imported"),
            needs_repainting=bool(data.get("needs_repainting", False)),
            emoji_items=data.get("emoji_items") if isinstance(data.get("emoji_items"), list) else [],
        )

    async def record_pack(
        self,
        user_id: int,
        short_name: str,
        title: str,
        sticker_format: str,
        emoji_count: int,
        source: str = "created",
        needs_repainting: bool = False,
        emoji_items: list[dict[str, Any]] | None = None,
    ) -> None:
        await self.ensure_user(user_id)
        cur = await self.conn.execute(
            "SELECT user_id, source FROM packs WHERE short_name = ?",
            (short_name,),
        )
        existing = await cur.fetchone()
        if existing is not None and int(existing["user_id"]) != int(user_id):
            # Never steal another user's pack ownership — keep a per-user imported association in meta store!
            async with self._meta_lock:
                meta = await self._load_meta()
                imp_map = meta.setdefault("imported_packs", {})
                u_map = imp_map.setdefault(str(int(user_id)), {})
                prev = u_map.get(short_name) or {}
                eff_src = prev.get("source") if (source == "imported" and prev.get("source") in ("created", "merged", "sticker")) else source
                u_map[short_name] = {
                    "title": title,
                    "sticker_format": sticker_format,
                    "emoji_count": int(emoji_count),
                    "source": eff_src,
                    "needs_repainting": bool(needs_repainting),
                    "emoji_items": emoji_items or [],
                    "created_at": int(time.time()),
                }
                await self._save_meta(meta)
            return
        if existing is not None and source == "imported" and str(existing["source"]) in ("created", "merged", "sticker"):
            # Preserve creator management rights when a user re-imports their own pack
            source = str(existing["source"])
        items_json = json.dumps(emoji_items or [], ensure_ascii=False)
        cur_ins = await self.conn.execute(
            """
            INSERT INTO packs (user_id, short_name, title, sticker_format, emoji_count, source, needs_repainting, emoji_items_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(short_name) DO UPDATE SET
                emoji_count = excluded.emoji_count,
                title = excluded.title,
                sticker_format = excluded.sticker_format,
                source = excluded.source,
                needs_repainting = excluded.needs_repainting,
                emoji_items_json = excluded.emoji_items_json
            WHERE packs.user_id = excluded.user_id
            """,
            (
                user_id,
                short_name,
                title,
                sticker_format,
                emoji_count,
                source,
                1 if needs_repainting else 0,
                items_json,
                int(time.time()),
            ),
        )
        await self.conn.commit()
        if cur_ins.rowcount == 0:
            # Competing insert won by another user — record per-user imported association in meta store
            async with self._meta_lock:
                meta = await self._load_meta()
                u_map = meta.setdefault("imported_packs", {}).setdefault(str(int(user_id)), {})
                u_map[short_name] = {
                    "title": title,
                    "sticker_format": sticker_format,
                    "emoji_count": int(emoji_count),
                    "source": source,
                    "needs_repainting": bool(needs_repainting),
                    "emoji_items": emoji_items or [],
                    "created_at": int(time.time()),
                }
                await self._save_meta(meta)

    async def update_pack_count(
        self,
        short_name: str,
        emoji_count: int,
        emoji_items: list[dict[str, Any]] | None = None,
    ) -> None:
        if emoji_items is not None:
            await self.conn.execute(
                "UPDATE packs SET emoji_count = ?, emoji_items_json = ? WHERE short_name = ?",
                (emoji_count, json.dumps(emoji_items, ensure_ascii=False), short_name),
            )
        else:
            await self.conn.execute(
                "UPDATE packs SET emoji_count = ? WHERE short_name = ?",
                (emoji_count, short_name),
            )
        await self.conn.commit()

    async def update_pack_title(self, user_id: int, pack_id: int, new_title: str) -> None:
        await self.conn.execute(
            "UPDATE packs SET title = ? WHERE id = ? AND user_id = ?",
            (new_title[:64], int(pack_id), int(user_id)),
        )
        await self.conn.commit()

    async def list_packs(self, user_id: int, limit: int = 30) -> list[PackRecord]:
        cur = await self.conn.execute(
            "SELECT * FROM packs WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
            (user_id, limit),
        )
        packs = [self._row_to_pack(r) for r in await cur.fetchall()]
        meta = await self._load_meta()
        u_imp = (meta.get("imported_packs") or {}).get(str(int(user_id))) or {}
        seen = {p.short_name for p in packs}
        for sname, data in u_imp.items():
            if sname not in seen and isinstance(data, dict):
                packs.append(self._dict_to_pack(user_id, sname, data))
        packs.sort(key=lambda p: p.created_at, reverse=True)
        return packs[:limit]

    async def get_pack_by_id(self, user_id: int, pack_id: int) -> PackRecord | None:
        if int(pack_id) < 0:
            meta = await self._load_meta()
            u_imp = (meta.get("imported_packs") or {}).get(str(int(user_id))) or {}
            for sname, data in u_imp.items():
                if self._virt_pack_id(sname) == int(pack_id) and isinstance(data, dict):
                    return self._dict_to_pack(user_id, sname, data)
            return None
        cur = await self.conn.execute("SELECT * FROM packs WHERE id = ? AND user_id = ?", (pack_id, user_id))
        r = await cur.fetchone()
        return self._row_to_pack(r) if r else None

    async def get_pack_by_short_name(self, user_id: int, short_name: str) -> PackRecord | None:
        cur = await self.conn.execute(
            "SELECT * FROM packs WHERE short_name = ? AND user_id = ?",
            (short_name, user_id),
        )
        r = await cur.fetchone()
        if r:
            return self._row_to_pack(r)
        meta = await self._load_meta()
        data = ((meta.get("imported_packs") or {}).get(str(int(user_id))) or {}).get(short_name)
        return self._dict_to_pack(user_id, short_name, data) if isinstance(data, dict) else None

    async def delete_pack(self, user_id: int, pack_id: int) -> PackRecord | None:
        if int(pack_id) < 0:
            async with self._meta_lock:
                meta = await self._load_meta()
                u_imp = (meta.get("imported_packs") or {}).get(str(int(user_id))) or {}
                for sname in list(u_imp.keys()):
                    if self._virt_pack_id(sname) == int(pack_id):
                        data = u_imp.pop(sname)
                        await self._save_meta(meta)
                        return self._dict_to_pack(user_id, sname, data) if isinstance(data, dict) else None
            return None
        pack = await self.get_pack_by_id(user_id, pack_id)
        if not pack:
            return None
        await self.conn.execute("DELETE FROM packs WHERE id = ? AND user_id = ?", (pack_id, user_id))
        await self.conn.commit()
        async with self._meta_lock:
            meta = await self._load_meta()
            u_imp = (meta.get("imported_packs") or {}).get(str(int(user_id)))
            if isinstance(u_imp, dict) and u_imp.pop(pack.short_name, None) is not None:
                await self._save_meta(meta)
        return pack

    async def stats(self) -> tuple[int, int, int]:
        c1 = await self.conn.execute("SELECT COUNT(*) FROM users WHERE user_id > 0")
        users = (await c1.fetchone())[0]
        c2 = await self.conn.execute("SELECT COUNT(*), COALESCE(SUM(emoji_count), 0) FROM packs")
        packs, emojis = await c2.fetchone()
        return int(users), int(packs), int(emojis)

    async def _load_meta(self) -> dict[str, Any]:
        cur = await self.conn.execute("SELECT draft_json FROM users WHERE user_id = -999")
        row = await cur.fetchone()
        if not row or not row["draft_json"]:
            return {"refs": {}, "admins": []}
        try:
            d = json.loads(row["draft_json"])
            return d if isinstance(d, dict) else {"refs": {}, "admins": []}
        except Exception:
            return {"refs": {}, "admins": []}

    async def _save_meta(self, meta: dict[str, Any]) -> None:
        now = int(time.time())
        raw = json.dumps(meta, ensure_ascii=False, separators=(",", ":"))
        await self.conn.execute(
            """
            INSERT INTO users (user_id, lang, draft_json, created_at)
            VALUES (-999, 'en', ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET draft_json = excluded.draft_json
            """,
            (raw, now),
        )
        await self.conn.commit()

    async def record_referral(self, new_user_id: int, referrer_id: int) -> tuple[bool, int]:
        if new_user_id <= 0 or referrer_id <= 0 or new_user_id == referrer_id:
            return False, 0
        async with self._meta_lock:
            meta = await self._load_meta()
            refs: dict[str, int] = meta.setdefault("refs", {})
            uid_k = str(int(new_user_id))
            if uid_k in refs:
                cnt = sum(1 for v in refs.values() if int(v) == int(referrer_id))
                return False, cnt
            refs[uid_k] = int(referrer_id)
            await self._save_meta(meta)
            cnt = sum(1 for v in refs.values() if int(v) == int(referrer_id))
            return True, cnt

    async def get_referral_info(self, user_id: int) -> tuple[int, int | None, bool]:
        meta = await self._load_meta()
        refs: dict[str, int] = meta.get("refs", {})
        uid = int(user_id)
        count = sum(1 for v in refs.values() if int(v) == uid)
        referred_by = refs.get(str(uid))
        return count, (int(referred_by) if referred_by is not None else None), count >= 3

    async def get_reward_state(self, user_id: int) -> tuple[int, str]:
        meta = await self._load_meta()
        st = (meta.get("rewards") or {}).get(str(int(user_id))) or {}
        return max(0, int(st.get("no_wm_used") or 0)), str(st.get("custom_brand") or "")

    async def reserve_no_wm_credit(self, user_id: int, invite_count: int, min_invites: int = 5) -> tuple[bool, int]:
        if invite_count < min_invites:
            return False, 0
        async with self._meta_lock:
            meta = await self._load_meta()
            rewards = meta.setdefault("rewards", {})
            k = str(int(user_id))
            st = rewards.setdefault(k, {})
            used = max(0, int(st.get("no_wm_used") or 0))
            if used >= invite_count:
                return False, 0
            st["no_wm_used"] = used + 1
            await self._save_meta(meta)
            return True, max(0, invite_count - (used + 1))

    async def release_no_wm_credit(self, user_id: int) -> None:
        async with self._meta_lock:
            try:
                meta = await self._load_meta()
            except Exception as exc:
                raise RefundPreWriteError(str(exc)) from exc
            rewards = meta.setdefault("rewards", {})
            k = str(int(user_id))
            st = rewards.get(k)
            if not st:
                return
            used = max(0, int(st.get("no_wm_used") or 0))
            if used > 0:
                st["no_wm_used"] = used - 1
                await self._save_meta(meta)

    async def consume_no_wm_credit(self, user_id: int) -> int:
        async with self._meta_lock:
            meta = await self._load_meta()
            rewards = meta.setdefault("rewards", {})
            k = str(int(user_id))
            st = rewards.setdefault(k, {})
            used = max(0, int(st.get("no_wm_used") or 0)) + 1
            st["no_wm_used"] = used
            await self._save_meta(meta)
            return used

    async def total_referrals(self) -> int:
        meta = await self._load_meta()
        return len(meta.get("refs", {}))

    async def set_custom_brand(self, user_id: int, brand: str) -> None:
        async with self._meta_lock:
            meta = await self._load_meta()
            rewards = meta.setdefault("rewards", {})
            k = str(int(user_id))
            st = rewards.setdefault(k, {})
            st["custom_brand"] = brand
            await self._save_meta(meta)

    async def top_referrers(self, limit: int = 10) -> list[tuple[int, int]]:
        meta = await self._load_meta()
        counts: dict[int, int] = {}
        for ref_id in meta.get("refs", {}).values():
            rid = int(ref_id)
            counts[rid] = counts.get(rid, 0) + 1
        return sorted(counts.items(), key=lambda x: x[1], reverse=True)[:limit]

    async def list_all_users(self) -> list[tuple[int, str]]:
        cur = await self.conn.execute("SELECT user_id, lang FROM users WHERE user_id > 0")
        return [(int(r["user_id"]), str(r["lang"])) for r in await cur.fetchall()]

    async def lang_breakdown(self) -> list[tuple[str, int]]:
        cur = await self.conn.execute(
            "SELECT lang, COUNT(*) AS cnt FROM users WHERE user_id > 0 GROUP BY lang ORDER BY cnt DESC"
        )
        return [(str(r["lang"]), int(r["cnt"])) for r in await cur.fetchall()]

    async def get_admin_chat_ids(self) -> set[int]:
        meta = await self._load_meta()
        return {int(x) for x in meta.get("admins", []) if str(x).isdigit()}

    async def add_admin_chat_id(self, user_id: int) -> None:
        async with self._meta_lock:
            meta = await self._load_meta()
            admins = {int(x) for x in meta.get("admins", []) if str(x).isdigit()}
            admins.add(int(user_id))
            meta["admins"] = sorted(admins)
            await self._save_meta(meta)


class SupabaseDatabase(_PremiumMetaMixin):
    """Lightweight persistent Supabase Postgres backend via PostgREST + aiohttp.

    - Zero extra C dependencies (safe for 256 MiB RAM free tiers).
    - Works over IPv4 HTTPS everywhere (avoids IPv6-only direct Postgres issues).
    - Requires a server-side `service_role` / `sb_secret_...` key so RLS stays strictly locked down.
    """

    backend = "supabase"

    def __init__(self, url: str, service_key: str, default_lang: str = "en") -> None:
        self.url = url.rstrip("/")
        self.service_key = service_key.strip()
        self.default_lang = default_lang
        self._rest = f"{self.url}/rest/v1"
        self._session: aiohttp.ClientSession | None = None
        self._meta_lock = asyncio.Lock()
        self._init_premium_cache()
        self._has_referrals_table = False
        # High-speed write-through caches cut cross-continent Supabase RTTs dramatically!
        self._prefs_cache: dict[int, tuple[float, UserPrefs]] = {}
        self._prefs_ttl = 300.0
        self._pending_cache: dict[int, tuple[float, str | None]] = {}
        self._draft_cache: dict[int, tuple[float, RenderOptions | None]] = {}
        self._draft_msgs_cache: dict[int, dict[str, RenderOptions]] = {}
        self._draft_mem: dict[tuple[int, int], RenderOptions] = {}
        self._ref_cache: dict[int, tuple[float, tuple[int, int | None, bool]]] = {}
        self._state_ttl = 120.0
        self._ref_ttl = 60.0
        self._bg_tasks: set[asyncio.Task[Any]] = set()
        self._user_flush_locks: dict[int, asyncio.Lock] = {}
        self._pending_ver: dict[int, int] = {}
        self._pending_flushed_ver: dict[int, int] = {}
        self._draft_ver: dict[int, int] = {}
        self._draft_flushed_ver: dict[int, int] = {}

    def _has_unflushed_pending(self, uid: int) -> bool:
        return self._pending_flushed_ver.get(uid, 0) < self._pending_ver.get(uid, 0)

    def _has_unflushed_draft(self, uid: int) -> bool:
        return self._draft_flushed_ver.get(uid, 0) < self._draft_ver.get(uid, 0)

    def _spawn_bg(self, coro) -> None:
        task = asyncio.create_task(coro)
        self._bg_tasks.add(task)
        task.add_done_callback(self._bg_tasks.discard)

    def _user_lock(self, uid: int) -> asyncio.Lock:
        if len(self._user_flush_locks) > 1000:
            # Only evict idle unlocked locks; never replace a lock held by an in-flight PATCH!
            idle = [k for k, lk in self._user_flush_locks.items() if k != uid and not lk.locked() and not getattr(lk, "_waiters", None)]
            for k in idle[:500]:
                self._user_flush_locks.pop(k, None)
        lock = self._user_flush_locks.get(uid)
        if lock is None:
            lock = asyncio.Lock()
            self._user_flush_locks[uid] = lock
        return lock

    def _headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers = {
            "apikey": self.service_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        # Legacy JWT service_role keys require Bearer header; new sb_secret_ keys work with apikey (and Bearer).
        if self.service_key.startswith("eyJ"):
            headers["Authorization"] = f"Bearer {self.service_key}"
        if extra:
            headers.update(extra)
        return headers

    async def connect(self) -> None:
        connector = aiohttp.TCPConnector(
            family=socket.AF_INET,
            ttl_dns_cache=300,
            keepalive_timeout=30,
            enable_cleanup_closed=True,
            limit=20,
        )
        timeout = aiohttp.ClientTimeout(total=15, connect=8, sock_connect=8, sock_read=12)
        self._session = aiohttp.ClientSession(connector=connector, timeout=timeout)
        # Verify connectivity & schema immediately on startup
        async with self._session.get(
            f"{self._rest}/users",
            headers=self._headers(),
            params={"select": "user_id", "limit": "1"},
        ) as resp:
            if resp.status >= 400:
                body = (await resp.text())[:240]
                raise RuntimeError(f"Supabase health check failed (HTTP {resp.status}): {body}")
        # Auto-detect dedicated atomic public.referrals table.
        # Only fall back to legacy metadata when Postgres explicitly reports the table is absent (404 / PGRST205 / 42P01).
        self._has_referrals_table = False
        last_ref_err: Exception | None = None
        for attempt in range(1, 4):
            try:
                async with self._session.get(
                    f"{self._rest}/referrals",
                    headers=self._headers(),
                    params={"select": "new_user_id", "limit": "1"},
                ) as r_ref:
                    if r_ref.status == 200:
                        self._has_referrals_table = True
                        last_ref_err = None
                        break
                    body = (await r_ref.text())[:240]
                    if r_ref.status == 404 or "PGRST205" in body or "42P01" in body:
                        self._has_referrals_table = False
                        last_ref_err = None
                        break
                    last_ref_err = RuntimeError(f"Supabase referrals probe HTTP {r_ref.status}: {body}")
            except Exception as exc:
                last_ref_err = exc
            if attempt < 3:
                await asyncio.sleep(1.0 * attempt)
        if last_ref_err is not None:
            raise RuntimeError(f"Could not determine Supabase referrals store after retries: {last_ref_err}") from last_ref_err
        logger.info(
            "Connected to Supabase Postgres (%s, referrals_table=%s)",
            self.url,
            self._has_referrals_table,
        )

    async def close(self) -> None:
        if self._bg_tasks:
            pending = list(self._bg_tasks)
            await asyncio.gather(*pending, return_exceptions=True)
        if self._session is not None:
            await self._session.close()
            self._session = None

    @property
    def session(self) -> aiohttp.ClientSession:
        if self._session is None:
            raise RuntimeError("SupabaseDatabase not connected")
        return self._session

    async def _req(
        self,
        method: str,
        table: str,
        *,
        params: dict[str, str] | None = None,
        json_body: Any = None,
        extra_headers: dict[str, str] | None = None,
    ) -> tuple[Any, aiohttp.CIMultiDictProxy[str]]:
        async with self.session.request(
            method,
            f"{self._rest}/{table}",
            headers=self._headers(extra_headers),
            params=params,
            json=json_body,
        ) as resp:
            if resp.status >= 400:
                body = (await resp.text())[:300]
                raise RuntimeError(f"Supabase {method} {table} failed (HTTP {resp.status}): {body}")
            if resp.status == 204:
                return None, resp.headers
            text = await resp.text()
            return (json.loads(text) if text else None), resp.headers

    @staticmethod
    def _row_to_pack(r: dict[str, Any]) -> PackRecord:
        items_raw = r.get("emoji_items_json")
        try:
            items = json.loads(items_raw) if items_raw else []
        except json.JSONDecodeError:
            items = []
        return PackRecord(
            id=int(r["id"]),
            user_id=int(r["user_id"]),
            short_name=str(r["short_name"]),
            title=str(r["title"]),
            sticker_format=str(r["sticker_format"]),
            emoji_count=int(r.get("emoji_count") or 0),
            created_at=int(r.get("created_at") or 0),
            source=str(r.get("source") or "created"),
            needs_repainting=bool(r.get("needs_repainting", False)),
            emoji_items=items if isinstance(items, list) else [],
        )

    async def ensure_user(self, user_id: int) -> UserPrefs:
        uid = int(user_id)
        now_m = time.monotonic()
        cached = self._prefs_cache.get(uid)
        if cached and (now_m - cached[0]) < self._prefs_ttl:
            return cached[1]
        rows, _ = await self._req(
            "GET",
            "users",
            params={"user_id": f"eq.{uid}", "select": "*", "limit": "1"},
        )
        if not rows:
            now = int(time.time())
            inserted, _ = await self._req(
                "POST",
                "users",
                params={"on_conflict": "user_id"},
                json_body={
                    "user_id": uid,
                    "lang": self.default_lang,
                    "created_at": now,
                },
                extra_headers={"Prefer": "resolution=ignore-duplicates,return=representation"},
            )
            if inserted:
                rows = inserted
            else:
                rows, _ = await self._req(
                    "GET",
                    "users",
                    params={"user_id": f"eq.{uid}", "select": "*", "limit": "1"},
                )
        row = rows[0]
        prefs = UserPrefs(
            user_id=int(row["user_id"]),
            lang=str(row["lang"]),
            default_style=str(row["default_style"]),
            default_color=str(row["default_color"]),
            default_font=str(row["default_font"]),
            default_fmt=str(row["default_fmt"]),
            default_anim=str(row["default_anim"]),
        )
        if len(self._prefs_cache) > 1000:
            self._prefs_cache.clear()
        self._prefs_cache[uid] = (now_m, prefs)
        # Warm pending_action & draft caches from the exact same GET only if not already dirty in RAM
        if len(self._pending_cache) > 1000:
            for k in [u for u in list(self._pending_cache.keys()) if not self._has_unflushed_pending(u)]:
                self._pending_cache.pop(k, None)
        if uid not in self._pending_cache and not self._has_unflushed_pending(uid):
            self._pending_cache[uid] = (now_m, row.get("pending_action"))
        if len(self._draft_cache) > 1000:
            for k in [u for u in list(self._draft_cache.keys()) if not self._has_unflushed_draft(u)]:
                self._draft_cache.pop(k, None)
                self._draft_msgs_cache.pop(k, None)
        if uid not in self._draft_cache and not self._has_unflushed_draft(uid):
            dj = row.get("draft_json")
            if dj:
                try:
                    data = json.loads(dj)
                    valid = set(RenderOptions.__dataclass_fields__.keys())
                    msgs_parsed: dict[str, RenderOptions] = {}
                    if isinstance(data.get("_msgs"), dict):
                        for mk, sub in list(data["_msgs"].items())[-12:]:
                            if isinstance(sub, dict):
                                msgs_parsed[str(mk)] = RenderOptions(**{k: v for k, v in sub.items() if k in valid})
                    self._draft_msgs_cache[uid] = msgs_parsed
                    self._draft_cache[uid] = (now_m, RenderOptions(**{k: v for k, v in data.items() if k in valid}))
                except Exception:
                    self._draft_cache[uid] = (now_m, None)
                    self._draft_msgs_cache[uid] = {}
            else:
                self._draft_cache[uid] = (now_m, None)
                self._draft_msgs_cache[uid] = {}
        return prefs

    async def update_pref(self, user_id: int, field: str, value: str) -> None:
        allowed = {"lang", "default_style", "default_color", "default_font", "default_fmt", "default_anim"}
        if field not in allowed:
            raise ValueError(f"Disallowed preference field: {field}")
        uid = int(user_id)
        await self.ensure_user(uid)
        async with self._user_lock(uid):
            await self._req(
                "PATCH",
                "users",
                params={"user_id": f"eq.{uid}"},
                json_body={field: value},
                extra_headers={"Prefer": "return=minimal"},
            )
            cached = self._prefs_cache.get(uid)
            if cached:
                updated_dict = cached[1].__dict__.copy()
                updated_dict[field] = value
                self._prefs_cache[uid] = (time.monotonic(), UserPrefs(**updated_dict))
            else:
                self._prefs_cache.pop(uid, None)

    async def _flush_pending(self, uid: int, ver: int, action: str | None) -> None:
        try:
            async with self._user_lock(uid):
                if self._pending_ver.get(uid) != ver:
                    return  # Superseded by a newer tap!
                await self._req(
                    "PATCH",
                    "users",
                    params={"user_id": f"eq.{uid}"},
                    json_body={"pending_action": action},
                    extra_headers={"Prefer": "return=minimal"},
                )
                if ver > self._pending_flushed_ver.get(uid, 0):
                    self._pending_flushed_ver[uid] = ver
        except Exception as exc:
            logger.warning("Background pending patch failed for %d: %s", uid, exc)
            if self._pending_ver.get(uid) == ver:
                # Don't leave a failed write looking saved in cache; allow retry & DB reload
                self._pending_cache.pop(uid, None)
                if ver > self._pending_flushed_ver.get(uid, 0):
                    self._pending_flushed_ver[uid] = ver

    async def _flush_draft(self, uid: int, ver: int, payload: str, *, raise_on_error: bool = False) -> None:
        try:
            async with self._user_lock(uid):
                if self._draft_ver.get(uid) != ver:
                    return  # Superseded by a newer tap!
                await self._req(
                    "PATCH",
                    "users",
                    params={"user_id": f"eq.{uid}"},
                    json_body={"draft_json": payload},
                    extra_headers={"Prefer": "return=minimal"},
                )
                if ver > self._draft_flushed_ver.get(uid, 0):
                    self._draft_flushed_ver[uid] = ver
        except Exception as exc:
            logger.warning("Background draft patch failed for %d: %s", uid, exc)
            if self._draft_ver.get(uid) == ver:
                self._draft_cache.pop(uid, None)
                if ver > self._draft_flushed_ver.get(uid, 0):
                    self._draft_flushed_ver[uid] = ver
            if raise_on_error:
                raise

    async def set_pending_action(self, user_id: int, action: str | None) -> None:
        uid = int(user_id)
        async with self._user_lock(uid):
            now_m = time.monotonic()
            cached = self._pending_cache.get(uid)
            if cached and cached[1] == action and ((now_m - cached[0]) < self._state_ttl or self._has_unflushed_pending(uid)):
                return  # Already matches — skip redundant cross-continent PATCH!
            await self.ensure_user(uid)
            self._pending_cache[uid] = (time.monotonic(), action)
            ver = self._pending_ver.get(uid, 0) + 1
            self._pending_ver[uid] = ver
        self._spawn_bg(self._flush_pending(uid, ver, action))

    async def replace_pending_action_if_eq(self, user_id: int, expected: str, new_value: str) -> bool:
        uid = int(user_id)
        async with self._user_lock(uid):
            await self.get_pending_action(uid)
            cached = self._pending_cache.get(uid)
            if not cached or cached[1] != expected:
                return False
            self._pending_cache[uid] = (time.monotonic(), new_value)
            ver = self._pending_ver.get(uid, 0) + 1
            self._pending_ver[uid] = ver
        self._spawn_bg(self._flush_pending(uid, ver, new_value))
        return True

    async def get_pending_action(self, user_id: int) -> str | None:
        uid = int(user_id)
        now_m = time.monotonic()
        cached = self._pending_cache.get(uid)
        if cached and ((now_m - cached[0]) < self._state_ttl or self._has_unflushed_pending(uid)):
            return cached[1]
        await self.ensure_user(uid)
        now_m = time.monotonic()
        cached = self._pending_cache.get(uid)
        if cached and ((now_m - cached[0]) < self._state_ttl or self._has_unflushed_pending(uid)):
            return cached[1]
        rows, _ = await self._req(
            "GET",
            "users",
            params={"user_id": f"eq.{uid}", "select": "pending_action", "limit": "1"},
        )
        if self._has_unflushed_pending(uid) and uid in self._pending_cache:
            return self._pending_cache[uid][1]
        val = rows[0].get("pending_action") if rows else None
        self._pending_cache[uid] = (now_m, val)
        return val

    def bind_draft_mem(self, user_id: int, msg_id: int | None, opts: RenderOptions) -> None:
        if msg_id is None:
            return
        if len(self._draft_mem) > 2000:
            for k in list(self._draft_mem.keys())[:500]:
                self._draft_mem.pop(k, None)
        self._draft_mem[(int(user_id), int(msg_id))] = opts

    async def save_draft(
        self,
        user_id: int,
        opts: RenderOptions,
        sync: bool = False,
        msg_id: int | None = None,
    ) -> None:
        uid = int(user_id)
        if msg_id is not None:
            self.bind_draft_mem(uid, msg_id, opts)
        async with self._user_lock(uid):
            await self.ensure_user(uid)
            # Hydrate persisted _msgs once before merging if cold!
            msgs_map = self._draft_msgs_cache.get(uid)
            if msgs_map is None:
                await self.get_draft(uid)
                msgs_map = self._draft_msgs_cache.get(uid)
            if msgs_map is None:
                msgs_map = {}
                self._draft_msgs_cache[uid] = msgs_map
            if msg_id is not None:
                mk = str(int(msg_id))
                msgs_map.pop(mk, None)
                msgs_map[mk] = opts
                while len(msgs_map) > 12:
                    msgs_map.pop(next(iter(msgs_map)))
            self._draft_cache[uid] = (time.monotonic(), opts)
            ver = self._draft_ver.get(uid, 0) + 1
            self._draft_ver[uid] = ver
            body: dict[str, Any] = dict(opts.__dict__)
            if msgs_map:
                body["_msgs"] = {k: dict(v.__dict__) for k, v in msgs_map.items()}
            payload = json.dumps(body, ensure_ascii=False)
        if sync:
            await self._flush_draft(uid, ver, payload, raise_on_error=True)
        else:
            self._spawn_bg(self._flush_draft(uid, ver, payload))

    async def get_draft(self, user_id: int, msg_id: int | None = None) -> RenderOptions | None:
        uid = int(user_id)
        if msg_id is not None:
            mem = self._draft_mem.get((uid, int(msg_id)))
            if mem is not None:
                return mem
        now_m = time.monotonic()
        cached = self._draft_cache.get(uid)
        if cached and ((now_m - cached[0]) < self._state_ttl or self._has_unflushed_draft(uid)) and uid in self._draft_msgs_cache:
            if msg_id is not None:
                found = self._draft_msgs_cache[uid].get(str(int(msg_id)))
                if found is not None:
                    return found
            return cached[1]
        await self.ensure_user(uid)
        now_m = time.monotonic()
        cached = self._draft_cache.get(uid)
        if cached and ((now_m - cached[0]) < self._state_ttl or self._has_unflushed_draft(uid)) and uid in self._draft_msgs_cache:
            if msg_id is not None:
                found = self._draft_msgs_cache[uid].get(str(int(msg_id)))
                if found is not None:
                    return found
            return cached[1]
        rows, _ = await self._req(
            "GET",
            "users",
            params={"user_id": f"eq.{uid}", "select": "draft_json", "limit": "1"},
        )
        if self._has_unflushed_draft(uid) and uid in self._draft_cache and uid in self._draft_msgs_cache:
            if msg_id is not None:
                found = self._draft_msgs_cache[uid].get(str(int(msg_id)))
                if found is not None:
                    return found
            return self._draft_cache[uid][1]
        if not rows or not rows[0].get("draft_json"):
            self._draft_cache[uid] = (now_m, None)
            self._draft_msgs_cache[uid] = {}
            return None
        data = json.loads(rows[0]["draft_json"])
        valid = set(RenderOptions.__dataclass_fields__.keys())
        msgs_parsed: dict[str, RenderOptions] = {}
        if isinstance(data.get("_msgs"), dict):
            for mk, sub in list(data["_msgs"].items())[-12:]:
                if isinstance(sub, dict):
                    msgs_parsed[str(mk)] = RenderOptions(**{k: v for k, v in sub.items() if k in valid})
        self._draft_msgs_cache[uid] = msgs_parsed
        opts = RenderOptions(**{k: v for k, v in data.items() if k in valid})
        self._draft_cache[uid] = (now_m, opts)
        if msg_id is not None and str(int(msg_id)) in msgs_parsed:
            return msgs_parsed[str(int(msg_id))]
        return opts

    async def record_pack(
        self,
        user_id: int,
        short_name: str,
        title: str,
        sticker_format: str,
        emoji_count: int,
        source: str = "created",
        needs_repainting: bool = False,
        emoji_items: list[dict[str, Any]] | None = None,
    ) -> None:
        await self.ensure_user(user_id)
        existing_rows, _ = await self._req(
            "GET",
            "packs",
            params={"short_name": f"eq.{short_name}", "select": "user_id,source", "limit": "1"},
        )
        if existing_rows and int(existing_rows[0]["user_id"]) != int(user_id):
            # Never steal another user's pack ownership — keep per-user imported association in meta store!
            async with self._meta_lock:
                meta = await self._load_meta()
                imp_map = meta.setdefault("imported_packs", {})
                u_map = imp_map.setdefault(str(int(user_id)), {})
                prev = u_map.get(short_name) or {}
                eff_src = prev.get("source") if (source == "imported" and prev.get("source") in ("created", "merged", "sticker")) else source
                u_map[short_name] = {
                    "title": title,
                    "sticker_format": sticker_format,
                    "emoji_count": int(emoji_count),
                    "source": eff_src,
                    "needs_repainting": bool(needs_repainting),
                    "emoji_items": emoji_items or [],
                    "created_at": int(time.time()),
                }
                await self._save_meta(meta)
            return
        if existing_rows:
            cur_src = str(existing_rows[0].get("source") or "created")
            if source == "imported" and cur_src in ("created", "merged", "sticker"):
                source = cur_src
            await self._req(
                "PATCH",
                "packs",
                params={"short_name": f"eq.{short_name}", "user_id": f"eq.{int(user_id)}"},
                json_body={
                    "title": title,
                    "sticker_format": sticker_format,
                    "emoji_count": int(emoji_count),
                    "source": source,
                    "needs_repainting": bool(needs_repainting),
                    "emoji_items_json": json.dumps(emoji_items or [], ensure_ascii=False),
                },
                extra_headers={"Prefer": "return=minimal"},
            )
            return
        await self._req(
            "POST",
            "packs",
            json_body={
                "user_id": int(user_id),
                "short_name": short_name,
                "title": title,
                "sticker_format": sticker_format,
                "emoji_count": int(emoji_count),
                "source": source,
                "needs_repainting": bool(needs_repainting),
                "emoji_items_json": json.dumps(emoji_items or [], ensure_ascii=False),
                "created_at": int(time.time()),
            },
            extra_headers={"Prefer": "return=minimal"},
        )

    async def update_pack_count(
        self,
        short_name: str,
        emoji_count: int,
        emoji_items: list[dict[str, Any]] | None = None,
    ) -> None:
        body: dict[str, Any] = {"emoji_count": int(emoji_count)}
        if emoji_items is not None:
            body["emoji_items_json"] = json.dumps(emoji_items, ensure_ascii=False)
        await self._req(
            "PATCH",
            "packs",
            params={"short_name": f"eq.{short_name}"},
            json_body=body,
            extra_headers={"Prefer": "return=minimal"},
        )

    async def update_pack_title(self, user_id: int, pack_id: int, new_title: str) -> None:
        await self._req(
            "PATCH",
            "packs",
            params={"id": f"eq.{int(pack_id)}", "user_id": f"eq.{int(user_id)}"},
            json_body={"title": new_title[:64]},
            extra_headers={"Prefer": "return=minimal"},
        )

    async def list_packs(self, user_id: int, limit: int = 30) -> list[PackRecord]:
        rows, _ = await self._req(
            "GET",
            "packs",
            params={
                "user_id": f"eq.{int(user_id)}",
                "select": "*",
                "order": "created_at.desc",
                "limit": str(int(limit)),
            },
        )
        packs = [self._row_to_pack(r) for r in (rows or [])]
        meta = await self._load_meta()
        u_imp = (meta.get("imported_packs") or {}).get(str(int(user_id))) or {}
        seen = {p.short_name for p in packs}
        for sname, data in u_imp.items():
            if sname not in seen and isinstance(data, dict):
                packs.append(Database._dict_to_pack(user_id, sname, data))
        packs.sort(key=lambda p: p.created_at, reverse=True)
        return packs[:limit]

    async def get_pack_by_id(self, user_id: int, pack_id: int) -> PackRecord | None:
        if int(pack_id) < 0:
            meta = await self._load_meta()
            u_imp = (meta.get("imported_packs") or {}).get(str(int(user_id))) or {}
            for sname, data in u_imp.items():
                if Database._virt_pack_id(sname) == int(pack_id) and isinstance(data, dict):
                    return Database._dict_to_pack(user_id, sname, data)
            return None
        rows, _ = await self._req(
            "GET",
            "packs",
            params={
                "id": f"eq.{int(pack_id)}",
                "user_id": f"eq.{int(user_id)}",
                "select": "*",
                "limit": "1",
            },
        )
        return self._row_to_pack(rows[0]) if rows else None

    async def get_pack_by_short_name(self, user_id: int, short_name: str) -> PackRecord | None:
        rows, _ = await self._req(
            "GET",
            "packs",
            params={
                "short_name": f"eq.{short_name}",
                "user_id": f"eq.{int(user_id)}",
                "select": "*",
                "limit": "1",
            },
        )
        if rows:
            return self._row_to_pack(rows[0])
        meta = await self._load_meta()
        data = ((meta.get("imported_packs") or {}).get(str(int(user_id))) or {}).get(short_name)
        return Database._dict_to_pack(user_id, short_name, data) if isinstance(data, dict) else None

    async def delete_pack(self, user_id: int, pack_id: int) -> PackRecord | None:
        if int(pack_id) < 0:
            async with self._meta_lock:
                meta = await self._load_meta()
                u_imp = (meta.get("imported_packs") or {}).get(str(int(user_id))) or {}
                for sname in list(u_imp.keys()):
                    if Database._virt_pack_id(sname) == int(pack_id):
                        data = u_imp.pop(sname)
                        await self._save_meta(meta)
                        return Database._dict_to_pack(user_id, sname, data) if isinstance(data, dict) else None
            return None
        pack = await self.get_pack_by_id(user_id, pack_id)
        if not pack:
            return None
        await self._req(
            "DELETE",
            "packs",
            params={"id": f"eq.{int(pack_id)}", "user_id": f"eq.{int(user_id)}"},
            extra_headers={"Prefer": "return=minimal"},
        )
        async with self._meta_lock:
            meta = await self._load_meta()
            u_imp = (meta.get("imported_packs") or {}).get(str(int(user_id)))
            if isinstance(u_imp, dict) and u_imp.pop(pack.short_name, None) is not None:
                await self._save_meta(meta)
        return pack

    async def stats(self) -> tuple[int, int, int]:
        _, u_headers = await self._req(
            "GET",
            "users",
            params={"select": "user_id", "user_id": "gt.0"},
            extra_headers={"Prefer": "count=exact", "Range": "0-0"},
        )
        u_range = u_headers.get("Content-Range", "*/0")
        users = int(u_range.split("/")[-1]) if "/" in u_range and u_range.split("/")[-1].isdigit() else 0

        packs = 0
        emojis = 0
        page_size = 1000
        offset = 0
        while True:
            rows, _ = await self._req(
                "GET",
                "packs",
                params={
                    "select": "emoji_count",
                    "order": "id.asc",
                    "limit": str(page_size),
                    "offset": str(offset),
                },
            )
            batch = rows or []
            packs += len(batch)
            emojis += sum(int(r.get("emoji_count") or 0) for r in batch)
            if len(batch) < page_size:
                break
            offset += page_size
        return users, packs, emojis

    async def _load_meta(self) -> dict[str, Any]:
        rows, _ = await self._req(
            "GET",
            "users",
            params={"user_id": "eq.-999", "select": "draft_json", "limit": "1"},
        )
        if not rows or not rows[0].get("draft_json"):
            return {"refs": {}, "admins": []}
        try:
            d = json.loads(rows[0]["draft_json"])
            return d if isinstance(d, dict) else {"refs": {}, "admins": []}
        except Exception:
            return {"refs": {}, "admins": []}

    async def _save_meta(self, meta: dict[str, Any]) -> None:
        await self._req(
            "POST",
            "users",
            params={"on_conflict": "user_id"},
            json_body={
                "user_id": -999,
                "lang": "en",
                "draft_json": json.dumps(meta, ensure_ascii=False, separators=(",", ":")),
                "created_at": int(time.time()),
            },
            extra_headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
        )
        # Update RAM cache immediately so repeated pack/metadata lookups cost 0ms
        self._prem_cache = (time.monotonic(), meta)

    async def record_referral(self, new_user_id: int, referrer_id: int) -> tuple[bool, int]:
        if new_user_id <= 0 or referrer_id <= 0 or new_user_id == referrer_id:
            return False, 0
        # Path A: atomic Postgres PRIMARY KEY table (zero race condition even across multiple replicas!)
        if self._has_referrals_table:
            rows, _ = await self._req(
                "POST",
                "referrals",
                params={"on_conflict": "new_user_id"},
                json_body={
                    "new_user_id": int(new_user_id),
                    "referrer_id": int(referrer_id),
                    "created_at": int(time.time()),
                },
                extra_headers={"Prefer": "resolution=ignore-duplicates,return=representation"},
            )
            is_new = bool(rows)
            self._ref_cache.pop(int(new_user_id), None)
            self._ref_cache.pop(int(referrer_id), None)
            cnt, _, _ = await self.get_referral_info(referrer_id)
            return is_new, cnt
        # Path B: single-pod asyncio.Lock-protected metadata store (zero race inside 1 replica!)
        async with self._meta_lock:
            meta = await self._load_meta()
            refs: dict[str, int] = meta.setdefault("refs", {})
            uid_k = str(int(new_user_id))
            if uid_k in refs:
                cnt = sum(1 for v in refs.values() if int(v) == int(referrer_id))
                return False, cnt
            refs[uid_k] = int(referrer_id)
            await self._save_meta(meta)
            self._ref_cache.pop(int(new_user_id), None)
            self._ref_cache.pop(int(referrer_id), None)
            cnt = sum(1 for v in refs.values() if int(v) == int(referrer_id))
            return True, cnt

    async def get_referral_info(self, user_id: int) -> tuple[int, int | None, bool]:
        uid = int(user_id)
        now_m = time.monotonic()
        cached = self._ref_cache.get(uid)
        if cached and (now_m - cached[0]) < self._ref_ttl:
            return cached[1]
        if self._has_referrals_table:
            cnt_res, ref_res = await asyncio.gather(
                self._req(
                    "GET",
                    "referrals",
                    params={"referrer_id": f"eq.{uid}", "select": "new_user_id"},
                    extra_headers={"Prefer": "count=exact", "Range": "0-0"},
                ),
                self._req(
                    "GET",
                    "referrals",
                    params={"new_user_id": f"eq.{uid}", "select": "referrer_id", "limit": "1"},
                ),
            )
            _, hdrs = cnt_res
            r_rows, _ = ref_res
            rng = hdrs.get("Content-Range", "*/0")
            count = int(rng.split("/")[-1]) if "/" in rng and rng.split("/")[-1].isdigit() else 0
            referred_by = int(r_rows[0]["referrer_id"]) if r_rows else None
            val = (count, referred_by, count >= 3)
        else:
            meta = await self._get_meta_cached(ttl=60.0)
            refs: dict[str, int] = meta.get("refs", {})
            count = sum(1 for v in refs.values() if int(v) == uid)
            referred_by = refs.get(str(uid))
            val = (count, (int(referred_by) if referred_by is not None else None), count >= 3)
        if len(self._ref_cache) > 1000:
            self._ref_cache.clear()
        self._ref_cache[uid] = (now_m, val)
        return val

    async def get_reward_state(self, user_id: int) -> tuple[int, str]:
        meta = await self._get_meta_cached(ttl=60.0)
        st = (meta.get("rewards") or {}).get(str(int(user_id))) or {}
        return max(0, int(st.get("no_wm_used") or 0)), str(st.get("custom_brand") or "")

    async def reserve_no_wm_credit(self, user_id: int, invite_count: int, min_invites: int = 5) -> tuple[bool, int]:
        if invite_count < min_invites:
            return False, 0
        async with self._meta_lock:
            meta = await self._load_meta()
            rewards = meta.setdefault("rewards", {})
            k = str(int(user_id))
            st = rewards.setdefault(k, {})
            used = max(0, int(st.get("no_wm_used") or 0))
            if used >= invite_count:
                return False, 0
            st["no_wm_used"] = used + 1
            await self._save_meta(meta)
            return True, max(0, invite_count - (used + 1))

    async def release_no_wm_credit(self, user_id: int) -> None:
        async with self._meta_lock:
            try:
                meta = await self._load_meta()
            except Exception as exc:
                raise RefundPreWriteError(str(exc)) from exc
            rewards = meta.setdefault("rewards", {})
            k = str(int(user_id))
            st = rewards.get(k)
            if not st:
                return
            used = max(0, int(st.get("no_wm_used") or 0))
            if used > 0:
                st["no_wm_used"] = used - 1
                await self._save_meta(meta)

    async def consume_no_wm_credit(self, user_id: int) -> int:
        async with self._meta_lock:
            meta = await self._load_meta()
            rewards = meta.setdefault("rewards", {})
            k = str(int(user_id))
            st = rewards.setdefault(k, {})
            used = max(0, int(st.get("no_wm_used") or 0)) + 1
            st["no_wm_used"] = used
            await self._save_meta(meta)
            return used

    async def total_referrals(self) -> int:
        if self._has_referrals_table:
            _, hdrs = await self._req(
                "GET",
                "referrals",
                params={"select": "new_user_id"},
                extra_headers={"Prefer": "count=exact", "Range": "0-0"},
            )
            rng = hdrs.get("Content-Range", "*/0")
            return int(rng.split("/")[-1]) if "/" in rng and rng.split("/")[-1].isdigit() else 0
        meta = await self._load_meta()
        return len(meta.get("refs", {}))

    async def set_custom_brand(self, user_id: int, brand: str) -> None:
        async with self._meta_lock:
            meta = await self._load_meta()
            rewards = meta.setdefault("rewards", {})
            k = str(int(user_id))
            st = rewards.setdefault(k, {})
            st["custom_brand"] = brand
            await self._save_meta(meta)

    async def top_referrers(self, limit: int = 10) -> list[tuple[int, int]]:
        if self._has_referrals_table:
            counts: dict[int, int] = {}
            page_size = 1000
            offset = 0
            while True:
                rows, _ = await self._req(
                    "GET",
                    "referrals",
                    params={
                        "select": "referrer_id",
                        "order": "new_user_id.asc",
                        "limit": str(page_size),
                        "offset": str(offset),
                    },
                )
                batch = rows or []
                for r in batch:
                    rid = int(r["referrer_id"])
                    counts[rid] = counts.get(rid, 0) + 1
                if len(batch) < page_size:
                    break
                offset += page_size
            return sorted(counts.items(), key=lambda x: x[1], reverse=True)[:limit]
        meta = await self._load_meta()
        counts = {}
        for ref_id in meta.get("refs", {}).values():
            rid = int(ref_id)
            counts[rid] = counts.get(rid, 0) + 1
        return sorted(counts.items(), key=lambda x: x[1], reverse=True)[:limit]

    async def list_all_users(self) -> list[tuple[int, str]]:
        """Paginate past PostgREST's 1000/5000 row caps so broadcasts & stats scale effortlessly."""
        out: list[tuple[int, str]] = []
        page_size = 1000
        offset = 0
        while True:
            rows, _ = await self._req(
                "GET",
                "users",
                params={
                    "user_id": "gt.0",
                    "select": "user_id,lang",
                    "order": "user_id.asc",
                    "limit": str(page_size),
                    "offset": str(offset),
                },
            )
            batch = rows or []
            out.extend((int(r["user_id"]), str(r.get("lang") or "en")) for r in batch)
            if len(batch) < page_size:
                break
            offset += page_size
        return out

    async def lang_breakdown(self) -> list[tuple[str, int]]:
        users = await self.list_all_users()
        counts: dict[str, int] = {}
        for _, lg in users:
            counts[lg] = counts.get(lg, 0) + 1
        return sorted(counts.items(), key=lambda x: x[1], reverse=True)

    async def get_admin_chat_ids(self) -> set[int]:
        meta = await self._load_meta()
        return {int(x) for x in meta.get("admins", []) if str(x).isdigit()}

    async def add_admin_chat_id(self, user_id: int) -> None:
        async with self._meta_lock:
            meta = await self._load_meta()
            admins = {int(x) for x in meta.get("admins", []) if str(x).isdigit()}
            admins.add(int(user_id))
            meta["admins"] = sorted(admins)
            await self._save_meta(meta)


def create_database(
    db_path: Path,
    default_lang: str = "en",
    supabase_url: str = "",
    supabase_service_key: str = "",
) -> Database | SupabaseDatabase:
    if supabase_url and supabase_service_key:
        return SupabaseDatabase(supabase_url, supabase_service_key, default_lang=default_lang)
    return Database(db_path, default_lang=default_lang)
