"""1-Tap signature studio templates with exclusive FX & natural 16-language localization.

Each template applies an exclusive vector ornament (`fx`) that users CANNOT recreate
manually in the studio — while remaining 100% editable (Text, Font, Color, Style, Animation)!
"""
from __future__ import annotations

from dataclasses import dataclass

from .presets import ETHIOPIC_FONT_KEYS, RenderOptions


@dataclass(frozen=True)
class EmojiTemplate:
    key: str
    emoji: str
    default_label: str
    default_text: str
    style: str
    color: str
    animation: str
    font: str
    fx: str
    vip_only: bool = False
    featured_blue: bool = False

    def label_for(self, lang: str) -> str:
        loc = TEMPLATE_LOCALIZATIONS.get(self.key, {})
        if lang in loc:
            return loc[lang][0]
        return self.default_label

    def text_for(self, lang: str) -> str:
        loc = TEMPLATE_LOCALIZATIONS.get(self.key, {})
        if lang in loc:
            return loc[lang][1]
        return self.default_text

    def to_options(self, lang: str = "en") -> RenderOptions:
        txt = self.text_for(lang)
        # Keep Ethiopic fonts strictly for Amharic/Tigrinya; otherwise use crisp universal bold/akira!
        if lang in ("am", "ti"):
            font = self.font if self.font in ETHIOPIC_FONT_KEYS else "geez_futura"
        elif lang in ("ar", "fa", "zh", "hi", "ru"):
            font = "bold"
        else:
            font = self.font if self.font not in ETHIOPIC_FONT_KEYS else "impact"
        return RenderOptions(
            text=txt,
            mode="banner",
            style=self.style,
            color=self.color,
            animation=self.animation,
            font=font,
            fmt="tgs",
            lines=1,
            template_fx=self.fx,
        )


# Natural everyday labels & canvas text across ALL 16 supported languages!
# Format: template_key -> lang -> (button_label, canvas_text)
TEMPLATE_LOCALIZATIONS: dict[str, dict[str, tuple[str, str]]] = {
    "vip": {
        "en": ("VIP", "VIP"), "am": ("VIP", "VIP"), "ar": ("VIP", "VIP"), "zh": ("VIP", "VIP"),
        "om": ("VIP", "VIP"), "ti": ("VIP", "VIP"), "fr": ("VIP", "VIP"), "es": ("VIP", "VIP"),
        "ru": ("VIP", "VIP"), "pt": ("VIP", "VIP"), "hi": ("VIP", "VIP"), "tr": ("VIP", "VIP"),
        "de": ("VIP", "VIP"), "it": ("VIP", "VIP"), "fa": ("VIP", "VIP"), "id": ("VIP", "VIP"),
    },
    "live": {
        "en": ("LIVE", "LIVE"), "am": ("ቀጥታ", "ቀጥታ"), "ar": ("مباشر", "مباشر"), "zh": ("直播中", "直播中"),
        "om": ("KALLATTII", "LIVE"), "ti": ("ቀጥታ", "ቀጥታ"), "fr": ("EN DIRECT", "DIRECT"), "es": ("EN VIVO", "EN VIVO"),
        "ru": ("ЭФИР", "ЭФИР"), "pt": ("AO VIVO", "AO VIVO"), "hi": ("लाइव", "लाइव"), "tr": ("CANLI", "CANLI"),
        "de": ("LIVE", "LIVE"), "it": ("LIVE", "LIVE"), "fa": ("زنده", "زنده"), "id": ("LIVE", "LIVE"),
    },
    "sale": {
        "en": ("SALE -50%", "SALE -50%"), "am": ("ቅናሽ -50%", "ቅናሽ -50%"), "ar": ("خصم -50%", "خصم -50%"), "zh": ("半价 -50%", "半价 -50%"),
        "om": ("GURGURTA", "SALE -50%"), "ti": ("ቅናሽ -50%", "ቅናሽ -50%"), "fr": ("PROMO -50%", "PROMO -50%"), "es": ("OFERTA -50%", "OFERTA -50%"),
        "ru": ("СКИДКА -50%", "СКИДКА"), "pt": ("OFERTA -50%", "OFERTA -50%"), "hi": ("छूट -50%", "छूट -50%"), "tr": ("İNDİRİM", "İNDİRİM"),
        "de": ("SALE -50%", "SALE -50%"), "it": ("SCONTI -50%", "SCONTI"), "fa": ("تخفیف ۵۰٪", "تخفیف"), "id": ("DISKON 50%", "DISKON 50%"),
    },
    "open": {
        "en": ("OPEN", "OPEN"), "am": ("ክፍት ነው", "ክፍት ነው"), "ar": ("مفتوح", "مفتوح"), "zh": ("营业中", "营业中"),
        "om": ("BANAA", "BANAA"), "ti": ("ክፉት", "ክፉት"), "fr": ("OUVERT", "OUVERT"), "es": ("ABIERTO", "ABIERTO"),
        "ru": ("ОТКРЫТО", "ОТКРЫТО"), "pt": ("ABERTO", "ABERTO"), "hi": ("खुला है", "खुला है"), "tr": ("AÇIK", "AÇIK"),
        "de": ("OFFEN", "OFFEN"), "it": ("APERTO", "APERTO"), "fa": ("باز است", "باز است"), "id": ("BUKA", "BUKA"),
    },
    "new": {
        "en": ("NEW", "NEW"), "am": ("አዲስ", "አዲስ"), "ar": ("جديد", "جديد"), "zh": ("新品", "新品"),
        "om": ("HAARAA", "HAARAA"), "ti": ("ሓድሽ", "ሓድሽ"), "fr": ("NOUVEAU", "NOUVEAU"), "es": ("NUEVO", "NUEVO"),
        "ru": ("НОВИНКА", "НОВИНКА"), "pt": ("NOVO", "NOVO"), "hi": ("नया", "नया"), "tr": ("YENİ", "YENİ"),
        "de": ("NEU", "NEU"), "it": ("NUOVO", "NUOVO"), "fa": ("جدید", "جدید"), "id": ("BARU", "BARU"),
    },
    "breaking": {
        "en": ("BREAKING", "BREAKING"), "am": ("ሰበር ዜና", "ሰበር ዜና"), "ar": ("عاجل", "عاجل"), "zh": ("突发快讯", "快讯"),
        "om": ("ARIIFACHAA", "ARIIFACHAA"), "ti": ("ህጹጽ", "ህጹጽ"), "fr": ("URGENT", "URGENT"), "es": ("URGENTE", "URGENTE"),
        "ru": ("СРОЧНО", "СРОЧНО"), "pt": ("URGENTE", "URGENTE"), "hi": ("ब्रेकिंग", "ब्रेकिंग"), "tr": ("SON DAKİKA", "SON DAKİKA"),
        "de": ("EILMELDUNG", "EILMELDUNG"), "it": ("ULTIM'ORA", "ULTIM'ORA"), "fa": ("فوری", "فوری"), "id": ("TERKINI", "TERKINI"),
    },
    "welcome": {
        "en": ("WELCOME", "WELCOME"), "am": ("ሰላም", "ሰላም"), "ar": ("أهلاً بكم", "أهلاً بكم"), "zh": ("欢迎光临", "欢迎"),
        "om": ("BAGA NAGAAN", "BAGA NAGAAN"), "ti": ("ሰላም", "ሰላም"), "fr": ("BIENVENUE", "BIENVENUE"), "es": ("BIENVENIDO", "BIENVENIDO"),
        "ru": ("ПРИВЕТ", "ПРИВЕТ"), "pt": ("BEM-VINDO", "BEM-VINDO"), "hi": ("स्वागत है", "स्वागत है"), "tr": ("HOŞ GELDİN", "HOŞ GELDİN"),
        "de": ("WILLKOMMEN", "WILLKOMMEN"), "it": ("BENVENUTO", "BENVENUTO"), "fa": ("خوش آمدید", "خوش آمدید"), "id": ("SELAMAT DATANG", "HALO"),
    },
    "fresh": {
        "en": ("NEW DROP", "NEW DROP"), "am": ("አዲስ የገባ", "አዲስ የገባ"), "ar": ("وصل حديثاً", "وصل حديثاً"), "zh": ("今日上新", "今日上新"),
        "om": ("QOPHII HAARA", "HAARAA"), "ti": ("ሓድሽ ዝመጸ", "ሓድሽ"), "fr": ("DERNIER DROP", "NOUVEAU DROP"), "es": ("RECIÉN LLEGADO", "NEW DROP"),
        "ru": ("СВЕЖЕЕ", "СВЕЖЕЕ"), "pt": ("LANÇAMENTO", "NOVIDADE"), "hi": ("नया कलेक्शन", "नया"), "tr": ("YENİ GELDİ", "YENİ GELDİ"),
        "de": ("NEUHEIT", "NEUHEIT"), "it": ("NUOVO ARRIVO", "NUOVO"), "fa": ("جدیدترین", "جدیدترین"), "id": ("RILIS BARU", "RILIS BARU"),
    },
    "official": {
        "en": ("OFFICIAL", "OFFICIAL"), "am": ("ኦፊሴላዊ", "ኦፊሴላዊ"), "ar": ("رسمي", "رسمي"), "zh": ("官方认证", "官方认证"),
        "om": ("SEERAAN", "OFFICIAL"), "ti": ("ወግዓዊ", "ወግዓዊ"), "fr": ("OFFICIEL", "OFFICIEL"), "es": ("OFICIAL", "OFICIAL"),
        "ru": ("ОФИЦИАЛЬНО", "ОФИЦИАЛЬНО"), "pt": ("OFICIAL", "OFICIAL"), "hi": ("ऑफिशियल", "ऑफिशियल"), "tr": ("RESMİ", "RESMİ"),
        "de": ("OFFIZIELL", "OFFIZIELL"), "it": ("UFFICIALE", "UFFICIALE"), "fa": ("رسمی", "رسمی"), "id": ("RESMI", "RESMI"),
    },
    "pro": {
        "en": ("PRO", "PRO"), "am": ("PRO", "PRO"), "ar": ("برو PRO", "PRO"), "zh": ("专业版 PRO", "PRO"),
        "om": ("PRO", "PRO"), "ti": ("PRO", "PRO"), "fr": ("PRO", "PRO"), "es": ("PRO", "PRO"),
        "ru": ("PRO", "PRO"), "pt": ("PRO", "PRO"), "hi": ("PRO", "PRO"), "tr": ("PRO", "PRO"),
        "de": ("PRO", "PRO"), "it": ("PRO", "PRO"), "fa": ("حرفه‌ای", "PRO"), "id": ("PRO", "PRO"),
    },
    "king": {
        "en": ("KING", "KING"), "am": ("ንጉሥ", "ንጉሥ"), "ar": ("الملك", "الملك"), "zh": ("王者", "王者"),
        "om": ("MOOTII", "MOOTII"), "ti": ("ንጉስ", "ንጉስ"), "fr": ("ROI", "ROI"), "es": ("REY", "REY"),
        "ru": ("КОРОЛЬ", "КОРОЛЬ"), "pt": ("REI", "REI"), "hi": ("किंग", "किंग"), "tr": ("KRAL", "KRAL"),
        "de": ("KÖNIG", "KÖNIG"), "it": ("RE", "RE"), "fa": ("پادشاه", "پادشاه"), "id": ("RAJA", "RAJA"),
    },
    "limited": {
        "en": ("LIMITED", "LIMITED"), "am": ("ውስን እትም", "ውስን እትም"), "ar": ("حصري", "حصري"), "zh": ("限量版", "限量版"),
        "om": ("MURTAAWAA", "LIMITED"), "ti": ("ውሱን", "ውሱን"), "fr": ("LIMITÉ", "LIMITÉ"), "es": ("LIMITADO", "LIMITADO"),
        "ru": ("ЛИМИТ", "ЛИМИТ"), "pt": ("LIMITADO", "LIMITADO"), "hi": ("लिमिटेड", "लिमिटेड"), "tr": ("SINIRLI", "SINIRLI"),
        "de": ("LIMITIERT", "LIMITIERT"), "it": ("LIMITATO", "LIMITATO"), "fa": ("نسخه محدود", "محدود"), "id": ("TERBATAS", "TERBATAS"),
    },
}

VIP_INVITES = 3
GOLD_INVITES = 5
LEGEND_INVITES = 10

GOLD_COLOR_KEYS: frozenset[str] = frozenset({"champagne", "aurora", "rose", "crimson"})
GOLD_STYLE_KEYS: frozenset[str] = frozenset({"luxury", "double", "banner3d"})

TEMPLATES: tuple[EmojiTemplate, ...] = (
    # Featured VIP template — sits full-width GREEN on row 1 (unlocked at 3+ invites!)
    EmojiTemplate("vip", "👑", "VIP", "VIP", "rounded", "gold", "glow", "akira", "vip_crown", vip_only=True, featured_blue=True),
    # Free signature templates (7)
    EmojiTemplate("live", "🔴", "LIVE", "LIVE", "pill", "red", "pulse", "impact", "live_dot"),
    EmojiTemplate("sale", "🏷️", "SALE -50%", "SALE -50%", "stripe", "red", "sheen", "impact", "sale_slash"),
    EmojiTemplate("open", "🟢", "OPEN", "OPEN", "rounded", "emerald", "breathe", "bold", "open_marquee"),
    EmojiTemplate("new", "🆕", "NEW", "NEW", "chatbubble", "cyber", "drift", "bold", "new_burst"),
    EmojiTemplate("breaking", "⚡", "BREAKING", "BREAKING", "stripe", "orange", "shimmer", "impact", "bolt_flash"),
    EmojiTemplate("welcome", "✨", "WELCOME", "WELCOME", "pill", "diamond", "shimmer", "bold", "aurora_ribbon"),
    EmojiTemplate("fresh", "💠", "NEW DROP", "NEW DROP", "shield", "diamond", "glow", "impact", "diamond_crest"),
    # Exclusive VIP Referral Reward templates (GREEN, unlocked at 3+ invites!)
    EmojiTemplate("official", "💎", "OFFICIAL", "OFFICIAL", "luxury", "diamond", "glow", "akira", "verified_seal", vip_only=True),
    EmojiTemplate("pro", "🔷", "PRO", "PRO", "double", "cyber", "sheen", "akira", "pro_circuit", vip_only=True),
    EmojiTemplate("king", "👑", "KING", "KING", "luxury", "gold", "breathe", "akira", "king_tiara", vip_only=True),
    EmojiTemplate("limited", "🌹", "LIMITED", "LIMITED", "neon", "rose", "fade", "impact", "limited_seal", vip_only=True),
)

TEMPLATE_MAP: dict[str, EmojiTemplate] = {t.key: t for t in TEMPLATES}


def referral_badge(count: int, lang: str = "en") -> str:
    if lang == "am":
        if count >= LEGEND_INVITES:
            return "🚀 Legend ፈጣሪ"
        if count >= GOLD_INVITES:
            return "✨ ወርቅ ፈጣሪ (Gold)"
        if count >= VIP_INVITES:
            return "👑 VIP አባል"
        return "🌱 ጀማሪ"
    if count >= LEGEND_INVITES:
        return "🚀 Legend Creator"
    if count >= GOLD_INVITES:
        return "✨ Gold Creator"
    if count >= VIP_INVITES:
        return "👑 VIP Member"
    return "🌱 Starter"
