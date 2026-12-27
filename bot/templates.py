"""1-Tap ready-made channel & shop emoji templates (plus exclusive VIP Referral Reward templates)."""
from __future__ import annotations

from dataclasses import dataclass

from .presets import RenderOptions


@dataclass(frozen=True)
class EmojiTemplate:
    key: str
    label: str
    emoji: str
    text: str
    style: str
    color: str
    animation: str
    font: str
    vip_only: bool = False

    def to_options(self) -> RenderOptions:
        return RenderOptions(
            text=self.text,
            mode="banner",
            style=self.style,
            color=self.color,
            animation=self.animation,
            font=self.font,
            fmt="tgs",
            lines=1,
        )


TEMPLATES: tuple[EmojiTemplate, ...] = (
    # Free templates (8)
    EmojiTemplate("vip", "VIP", "👑", "VIP", "luxury", "gold", "glow", "akira"),
    EmojiTemplate("live", "LIVE", "🔴", "LIVE", "pill", "red", "pulse", "impact"),
    EmojiTemplate("sale", "SALE -50%", "🏷️", "SALE -50%", "banner3d", "crimson", "sheen", "impact"),
    EmojiTemplate("open", "OPEN", "🟢", "OPEN", "rounded", "emerald", "breathe", "bold"),
    EmojiTemplate("new", "NEW", "🆕", "NEW", "chatbubble", "cyber", "drift", "bold"),
    EmojiTemplate("breaking", "BREAKING", "⚡", "BREAKING", "stripe", "orange", "shimmer", "impact"),
    EmojiTemplate("selam", "ሰላም", "🇪🇹", "ሰላም", "pill", "diamond", "shimmer", "geez_futura"),
    EmojiTemplate("addis", "አዲስ", "✨", "አዲስ", "shield", "aurora", "glow", "nokia_bold"),
    # Exclusive VIP Referral Reward templates (unlocked after 1+ invite!)
    EmojiTemplate("official", "OFFICIAL", "💎", "★ OFFICIAL ★", "luxury", "diamond", "glow", "akira", vip_only=True),
    EmojiTemplate("pro", "PRO", "💠", "PRO", "double", "cyber", "sheen", "akira", vip_only=True),
    EmojiTemplate("king", "ንጉሥ", "👑", "ንጉሥ", "luxury", "champagne", "breathe", "benaiah", vip_only=True),
    EmojiTemplate("limited", "LIMITED", "🌹", "LIMITED", "neon", "rose", "fade", "akira", vip_only=True),
)

TEMPLATE_MAP: dict[str, EmojiTemplate] = {t.key: t for t in TEMPLATES}


def referral_badge(count: int, lang: str = "en") -> str:
    if lang == "am":
        if count >= 10:
            return "🚀 Legend ፈጣሪ"
        if count >= 3:
            return "✨ ወርቅ ፈጣሪ (Gold)"
        if count >= 1:
            return "👑 VIP አባል"
        return "🌱 ጀማሪ"
    if count >= 10:
        return "🚀 Legend Creator"
    if count >= 3:
        return "✨ Gold Creator"
    if count >= 1:
        return "👑 VIP Member"
    return "🌱 Starter"
