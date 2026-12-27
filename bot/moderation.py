"""Lightweight content moderation filter for public Telegram pack names & banners.

Uses strict word-boundary checks so ordinary words (e.g. 'class', 'hello') are never false-flagged.
"""
from __future__ import annotations

import re

# Focused list of severe slurs / phishing / explicit spam terms stamped on public pack titles
_BLOCKED_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(cp|csam|child\s*porn|rape|kill\s*yourself|kys)\b", re.IGNORECASE),
    re.compile(r"\b(free\s*crypto\s*giveaway|double\s*your\s*btc|seed\s*phrase)\b", re.IGNORECASE),
    re.compile(r"\b(pornhub|xvideos|xnxx|nude\s*leak)\b", re.IGNORECASE),
)


def is_text_allowed(text: str) -> bool:
    if not text:
        return True
    cleaned = " ".join(text.split())
    for pat in _BLOCKED_PATTERNS:
        if pat.search(cleaned):
            return False
    return True
