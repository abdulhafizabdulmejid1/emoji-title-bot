"""Lightweight in-memory rate limiter & concurrency guard (256 MiB RAM safe).

Prevents Gemini quota exhaustion, Telegram FloodWait spam, and OOM restarts from
concurrent ffmpeg/Pillow bursts on free containers.
"""
from __future__ import annotations

import asyncio
import time
from collections import OrderedDict


class RateLimiter:
    def __init__(self, max_users: int = 1000) -> None:
        self._max_users = max_users
        # key -> last timestamp
        self._last: OrderedDict[tuple[str, int], float] = OrderedDict()
        # (bucket, user_id) -> (day_int, count)
        self._daily: OrderedDict[tuple[str, int], tuple[int, int]] = OrderedDict()
        self._last_day: int = -1
        # Hard cap: at most 2 heavy render/ffmpeg tasks at the exact same moment!
        self.render_semaphore = asyncio.Semaphore(2)

    def _evict(self, mapping: OrderedDict) -> None:
        while len(mapping) > self._max_users:
            mapping.popitem(last=False)

    def _prune_stale_daily(self, today: int) -> None:
        stale = [k for k, (d, _) in self._daily.items() if d != today]
        for k in stale:
            self._daily.pop(k, None)

    def check_cooldown(self, bucket: str, user_id: int, min_interval_sec: float) -> float:
        """Return 0.0 if allowed (and record hit), else remaining seconds to wait."""
        now = time.monotonic()
        key = (bucket, int(user_id))
        last = self._last.get(key)
        if last is not None:
            elapsed = now - last
            if elapsed < min_interval_sec:
                return min_interval_sec - elapsed
        self._last[key] = now
        self._last.move_to_end(key)
        self._evict(self._last)
        return 0.0

    def check_daily(self, bucket: str, user_id: int, limit: int) -> bool:
        """Return True if under daily quota (and increment), False if exceeded.

        Never evicts active current-day counters so busy days cannot reset a user's quota.
        """
        day = int(time.time() // 86400)
        if day != self._last_day:
            self._prune_stale_daily(day)
            self._last_day = day
        key = (bucket, int(user_id))
        cur_day, cur_cnt = self._daily.get(key, (day, 0))
        if cur_day != day:
            cur_day, cur_cnt = day, 0
        if cur_cnt >= limit:
            return False
        self._daily[key] = (cur_day, cur_cnt + 1)
        self._daily.move_to_end(key)
        return True
