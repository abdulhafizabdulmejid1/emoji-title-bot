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
    seasonal: str = ""  # "ramadan" | "eid" — auto-unlocked FREE for everyone on those blessed days!

    def label_for(self, lang: str) -> str:
        if self.key == "new_year":
            from datetime import datetime, timezone

            now = datetime.now(timezone.utc)
            return str(now.year + 1 if now.month == 12 else now.year)
        loc = TEMPLATE_LOCALIZATIONS.get(self.key, {})
        if lang in loc:
            return loc[lang][0]
        return self.default_label

    def text_for(self, lang: str) -> str:
        if self.key == "new_year":
            return self.label_for(lang)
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
    "update": {
        "en": ("UPDATE", "UPDATE"), "am": ("አዲስ መረጃ", "አዲስ መረጃ"), "ar": ("تحديث", "تحديث"), "zh": ("更新", "更新"),
        "om": ("HAAROMSA", "UPDATE"), "ti": ("ሓድሽ ሓበሬታ", "ሓበሬታ"), "fr": ("MISE À JOUR", "UPDATE"), "es": ("ACTUALIZAR", "UPDATE"),
        "ru": ("ОБНОВЛЕНИЕ", "ОБНОВА"), "pt": ("ATUALIZAR", "UPDATE"), "hi": ("अपडेट", "अपडेट"), "tr": ("GÜNCEL", "GÜNCEL"),
        "de": ("UPDATE", "UPDATE"), "it": ("AGGIORNA", "UPDATE"), "fa": ("به‌روز", "آپدیت"), "id": ("UPDATE", "UPDATE"),
    },
    "soon": {
        "en": ("COMING SOON", "COMING SOON"), "am": ("በቅርቡ", "በቅርቡ"), "ar": ("قريباً", "قريباً"), "zh": ("敬请期待", "即将推出"),
        "om": ("DHIYOO", "DHIYOO"), "ti": ("ኣብ ቀረባ", "ኣብ ቀረባ"), "fr": ("BIENTÔT", "BIENTÔT"), "es": ("PRONTO", "PRONTO"),
        "ru": ("СКОРО", "СКОРО"), "pt": ("EM BREVE", "EM BREVE"), "hi": ("जल्द आ रहा", "जल्द"), "tr": ("YAKINDA", "YAKINDA"),
        "de": ("BALD", "BALD"), "it": ("A BREVE", "A BREVE"), "fa": ("به‌زودی", "به‌زودی"), "id": ("SEGERA", "SEGERA"),
    },
    "hot": {
        "en": ("HOT DEAL", "HOT DEAL"), "am": ("ትልቅ ቅናሽ", "ትልቅ ቅናሽ"), "ar": ("عرض ساخن", "عرض ساخن"), "zh": ("热门优惠", "爆款优惠"),
        "om": ("QABATTI", "HOT DEAL"), "ti": ("ዓቢ ቅናሽ", "ዓቢ ቅናሽ"), "fr": ("BON PLAN", "BON PLAN"), "es": ("OFERTÓN", "OFERTÓN"),
        "ru": ("ХИТ", "ХИТ"), "pt": ("OFERTA", "OFERTA"), "hi": ("हॉट डील", "हॉट डील"), "tr": ("FIRSAT", "FIRSAT"),
        "de": ("TOP DEAL", "TOP DEAL"), "it": ("AFFARE", "AFFARE"), "fa": ("پیشنهاد ویژه", "ویژه"), "id": ("PROMO", "PROMO"),
    },
    "join": {
        "en": ("JOIN US", "JOIN US"), "am": ("ይቀላቀሉን", "ይቀላቀሉን"), "ar": ("انضم إلينا", "انضم"), "zh": ("加入我们", "加入我们"),
        "om": ("NUUTTI MAKAMAA", "JOIN US"), "ti": ("ተጸንበሩና", "ተጸንበሩና"), "fr": ("REJOINS", "REJOINS"), "es": ("ÚNETE", "ÚNETE"),
        "ru": ("ВСТУПАЙ", "ВСТУПАЙ"), "pt": ("ENTRE", "ENTRE"), "hi": ("जुड़ें", "जुड़ें"), "tr": ("KATIL", "KATIL"),
        "de": ("BEITRETEN", "JOIN US"), "it": ("UNISCITI", "UNISCITI"), "fa": ("عضو شوید", "عضویت"), "id": ("GABUNG", "GABUNG"),
    },
    "verified": {
        "en": ("VERIFIED", "VERIFIED"), "am": ("የተረጋገጠ", "የተረጋገጠ"), "ar": ("موثق", "موثق"), "zh": ("已认证", "已认证"),
        "om": ("MIRKANAAWE", "VERIFIED"), "ti": ("ዝተረጋገጸ", "ዝተረጋገጸ"), "fr": ("VÉRIFIÉ", "VÉRIFIÉ"), "es": ("VERIFICADO", "VERIFICADO"),
        "ru": ("ПРОВЕРЕНО", "ПРОВЕРЕНО"), "pt": ("VERIFICADO", "VERIFICADO"), "hi": ("वेरिफाइड", "वेरिफाइड"), "tr": ("ONAYLI", "ONAYLI"),
        "de": ("GEPRÜFT", "GEPRÜFT"), "it": ("VERIFICATO", "VERIFICATO"), "fa": ("تأییدشده", "تأیید"), "id": ("RESMI", "RESMI"),
    },
    "exclusive": {
        "en": ("EXCLUSIVE", "EXCLUSIVE"), "am": ("ልዩ እትም", "ልዩ እትም"), "ar": ("حصري جداً", "حصري"), "zh": ("独家", "独家"),
        "om": ("ADDAA", "EXCLUSIVE"), "ti": ("ፍሉይ", "ፍሉይ"), "fr": ("EXCLUSIF", "EXCLUSIF"), "es": ("EXCLUSIVO", "EXCLUSIVO"),
        "ru": ("ЭКСКЛЮЗИВ", "ЭКСКЛЮЗИВ"), "pt": ("EXCLUSIVO", "EXCLUSIVO"), "hi": ("एक्सक्लूसिव", "खास"), "tr": ("ÖZEL", "ÖZEL"),
        "de": ("EXKLUSIV", "EXKLUSIV"), "it": ("ESCLUSIVO", "ESCLUSIVO"), "fa": ("اختصاصی", "اختصاصی"), "id": ("EKSKLUSIF", "EKSKLUSIF"),
    },
    "best": {
        "en": ("BEST SELLER", "BEST"), "am": ("ተወዳጅ", "ተወዳጅ"), "ar": ("الأكثر طلباً", "الأفضل"), "zh": ("热卖爆款", "爆款"),
        "om": ("FILATAMAA", "BEST"), "ti": ("ብሉጽ", "ብሉጽ"), "fr": ("TOP VENTE", "TOP"), "es": ("TOP VENTA", "TOP"),
        "ru": ("ЛИДЕР", "ЛИДЕР"), "pt": ("TOP", "TOP"), "hi": ("बेस्ट", "बेस्ट"), "tr": ("EN İYİ", "EN İYİ"),
        "de": ("BESTSELLER", "BEST"), "it": ("TOP", "TOP"), "fa": ("پرفروش", "برتر"), "id": ("TERLARIS", "TERLARIS"),
    },
    "urgent": {
        "en": ("URGENT", "URGENT"), "am": ("አስቸኳይ", "አስቸኳይ"), "ar": ("هام جداً", "عاجل"), "zh": ("紧急通知", "紧急"),
        "om": ("HIMAA", "URGENT"), "ti": ("ህጹጽ", "ህጹጽ"), "fr": ("URGENT", "URGENT"), "es": ("URGENTE", "URGENTE"),
        "ru": ("ВАЖНО", "ВАЖНО"), "pt": ("URGENTE", "URGENTE"), "hi": ("जरूरी", "जरूरी"), "tr": ("ACİL", "ACİL"),
        "de": ("WICHTIG", "WICHTIG"), "it": ("URGENTE", "URGENTE"), "fa": ("مهم", "فوری"), "id": ("PENTING", "PENTING"),
    },
    "ramadan": {
        "en": ("RAMADAN", "RAMADAN KAREEM"), "am": ("ረመዳን", "ረመዳን ከሪም"), "ar": ("رمضان كريم", "رمضان كريم"), "zh": ("斋月快乐", "斋月吉庆"),
        "om": ("RAMADAANA", "RAMADAN"), "ti": ("ረመዳን", "ረመዳን ከሪም"), "fr": ("RAMADAN", "RAMADAN"), "es": ("RAMADÁN", "RAMADÁN"),
        "ru": ("РАМАДАН", "РАМАДАН"), "pt": ("RAMADÃ", "RAMADÃ"), "hi": ("रमजान", "रमजान"), "tr": ("RAMAZAN", "RAMAZAN"),
        "de": ("RAMADAN", "RAMADAN"), "it": ("RAMADAN", "RAMADAN"), "fa": ("رمضان", "رمضان کریم"), "id": ("RAMADAN", "RAMADAN"),
    },
    "eid": {
        "en": ("EID MUBARAK", "EID MUBARAK"), "am": ("ኢድ ሙባረክ", "ኢድ ሙባረክ"), "ar": ("عيد مبارك", "عيد مبارك"), "zh": ("开斋节快乐", "节日快乐"),
        "om": ("IID MUBAARAK", "EID MUBARAK"), "ti": ("ኢድ ሙባረክ", "ኢድ ሙባረክ"), "fr": ("AÏD MOUBARAK", "AÏD MOUBARAK"), "es": ("EID MUBARAK", "EID MUBARAK"),
        "ru": ("ИД МУБАРАК", "ИД МУБАРАК"), "pt": ("EID MUBARAK", "EID MUBARAK"), "hi": ("ईद मुबारक", "ईद मुबारक"), "tr": ("BAYRAM", "EID MUBARAK"),
        "de": ("EID MUBARAK", "EID MUBARAK"), "it": ("EID MUBARAK", "EID MUBARAK"), "fa": ("عید مبارک", "عید مبارک"), "id": ("EID MUBARAK", "EID MUBARAK"),
    },
    "eid_fitr": {
        "en": ("EID AL-FITR", "EID AL-FITR"), "am": ("ኢድ አል-ፊጥር", "ኢድ አል-ፊጥር"), "ar": ("عيد الفطر", "عيد الفطر"), "zh": ("开斋节", "开斋节"),
        "om": ("IID AL-FITR", "EID AL-FITR"), "ti": ("ኢድ አል-ፊጥር", "ኢድ አል-ፊጥር"), "fr": ("AÏD EL-FITR", "AÏD EL-FITR"), "es": ("EID AL-FITR", "EID AL-FITR"),
        "ru": ("УРАЗА-БАЙРАМ", "ИД АЛЬ-ФИТР"), "pt": ("EID AL-FITR", "EID AL-FITR"), "hi": ("ईद-उल-फ़ित्र", "ईद"), "tr": ("RAMAZAN BAYRAMI", "EID AL-FITR"),
        "de": ("EID AL-FITR", "EID AL-FITR"), "it": ("EID AL-FITR", "EID AL-FITR"), "fa": ("عید فطر", "عید فطر"), "id": ("IDUL FITRI", "IDUL FITRI"),
    },
    "eid_adha": {
        "en": ("EID AL-ADHA", "EID AL-ADHA"), "am": ("ኢድ አል-አድሃ", "ኢድ አል-አድሃ"), "ar": ("عيد الأضحى", "عيد الأضحى"), "zh": ("宰牲节", "宰牲节"),
        "om": ("IID AL-ADHAA", "EID AL-ADHA"), "ti": ("ኢድ አል-ኣድሓ", "ኢድ አል-ኣድሓ"), "fr": ("AÏD EL-ADHA", "AÏD EL-ADHA"), "es": ("EID AL-ADHA", "EID AL-ADHA"),
        "ru": ("КУРБАН-БАЙРАМ", "ИД АЛЬ-АДХА"), "pt": ("EID AL-ADHA", "EID AL-ADHA"), "hi": ("ईद-उल-अज़हा", "ईद"), "tr": ("KURBAN BAYRAMI", "EID AL-ADHA"),
        "de": ("EID AL-ADHA", "EID AL-ADHA"), "it": ("EID AL-ADHA", "EID AL-ADHA"), "fa": ("عید قربان", "عید قربان"), "id": ("IDUL ADHA", "IDUL ADHA"),
    },
    "new_year": {
        "en": ("2026", "2026"), "am": ("2026", "2026"), "ar": ("2026", "2026"), "zh": ("2026", "2026"),
        "om": ("2026", "2026"), "ti": ("2026", "2026"), "fr": ("2026", "2026"), "es": ("2026", "2026"),
        "ru": ("2026", "2026"), "pt": ("2026", "2026"), "hi": ("2026", "2026"), "tr": ("2026", "2026"),
        "de": ("2026", "2026"), "it": ("2026", "2026"), "fa": ("2026", "2026"), "id": ("2026", "2026"),
    },
    "news": {
        "en": ("NEWS", "NEWS"), "am": ("ዜና", "ዜና"), "ar": ("أخبار", "أخبار"), "zh": ("新闻", "新闻"),
        "om": ("ODUU", "ODUU"), "ti": ("ዜና", "ዜና"), "fr": ("ACTUS", "ACTUS"), "es": ("NOTICIAS", "NOTICIAS"),
        "ru": ("НОВОСТИ", "НОВОСТИ"), "pt": ("NOTÍCIAS", "NOTÍCIAS"), "hi": ("समाचार", "समाचार"), "tr": ("HABER", "HABER"),
        "de": ("NEWS", "NEWS"), "it": ("NEWS", "NEWS"), "fa": ("اخبار", "اخبار"), "id": ("BERITA", "BERITA"),
    },
    "price": {
        "en": ("PRICE", "PRICE"), "am": ("ዋጋ", "ዋጋ"), "ar": ("السعر", "السعر"), "zh": ("价格", "价格"),
        "om": ("GATII", "GATII"), "ti": ("ዋጋ", "ዋጋ"), "fr": ("PRIX", "PRIX"), "es": ("PRECIO", "PRECIO"),
        "ru": ("ЦЕНА", "ЦЕНА"), "pt": ("PREÇO", "PREÇO"), "hi": ("कीमत", "कीमत"), "tr": ("FİYAT", "FİYAT"),
        "de": ("PREIS", "PREIS"), "it": ("PREZZO", "PREZZO"), "fa": ("قیمت", "قیمت"), "id": ("HARGA", "HARGA"),
    },
    "discount": {
        "en": ("DISCOUNT %", "DISCOUNT"), "am": ("ቅናሽ %", "ቅናሽ %"), "ar": ("تخفيض %", "تخفيض"), "zh": ("折扣 %", "折扣"),
        "om": ("HIR'ISA %", "DISCOUNT"), "ti": ("ቅናሽ %", "ቅናሽ %"), "fr": ("REMISE %", "REMISE"), "es": ("DESCUENTO", "DESCUENTO"),
        "ru": ("СКИДКА %", "СКИДКА"), "pt": ("DESCONTO", "DESCONTO"), "hi": ("छूट %", "छूट %"), "tr": ("İNDİRİM %", "İNDİRİM"),
        "de": ("RABATT %", "RABATT"), "it": ("SCONTO %", "SCONTO"), "fa": ("تخفیف %", "تخفیف"), "id": ("DISKON %", "DISKON"),
    },
    "free": {
        "en": ("FREE", "FREE"), "am": ("ነፃ", "ነፃ"), "ar": ("مجاني", "مجاني"), "zh": ("免费", "免费"),
        "om": ("BILISA", "FREE"), "ti": ("ብነጻ", "ብነጻ"), "fr": ("GRATUIT", "GRATUIT"), "es": ("GRATIS", "GRATIS"),
        "ru": ("БЕСПЛАТНО", "БЕСПЛАТНО"), "pt": ("GRÁTIS", "GRÁTIS"), "hi": ("फ्री", "फ्री"), "tr": ("ÜCRETSİZ", "ÜCRETSİZ"),
        "de": ("GRATIS", "GRATIS"), "it": ("GRATIS", "GRATIS"), "fa": ("رایگان", "رایگان"), "id": ("GRATIS", "GRATIS"),
    },
    "dm": {
        "en": ("DM US", "DM US"), "am": ("ያናግሩን", "ያናግሩን"), "ar": ("راسلنا", "راسلنا"), "zh": ("私信我们", "私信我们"),
        "om": ("NU QUNNAMAA", "DM US"), "ti": ("ጽሓፉልና", "ጽሓፉልና"), "fr": ("ÉCRIS-NOUS", "DM US"), "es": ("ESCRÍBENOS", "DM US"),
        "ru": ("НАПИШИ", "НАПИШИ"), "pt": ("CHAME NO DM", "DM US"), "hi": ("संपर्क करें", "DM US"), "tr": ("YAZIN", "DM US"),
        "de": ("SCHREIB UNS", "DM US"), "it": ("SCRIVICI", "DM US"), "fa": ("پیام دهید", "پیام"), "id": ("CHAT KAMI", "DM US"),
    },
    "giveaway": {
        "en": ("GIVEAWAY", "GIVEAWAY"), "am": ("ስጦታ", "ስጦታ"), "ar": ("مسابقة", "مسابقة"), "zh": ("抽奖福利", "抽奖福利"),
        "om": ("KENNAA", "GIVEAWAY"), "ti": ("ህያብ", "ህያብ"), "fr": ("CONCOURS", "CONCOURS"), "es": ("SORTEO", "SORTEO"),
        "ru": ("РОЗЫГРЫШ", "РОЗЫГРЫШ"), "pt": ("SORTEIO", "SORTEIO"), "hi": ("गिवअवे", "गिवअवे"), "tr": ("ÇEKİLİŞ", "ÇEKİLİŞ"),
        "de": ("GEWINNSPIEL", "GIVEAWAY"), "it": ("GIVEAWAY", "GIVEAWAY"), "fa": ("جایزه", "جایزه"), "id": ("GIVEAWAY", "GIVEAWAY"),
    },
    "special": {
        "en": ("SPECIAL", "SPECIAL"), "am": ("ልዩ ቅናሽ", "ልዩ ቅናሽ"), "ar": ("عرض خاص", "عرض خاص"), "zh": ("特别推荐", "特别推荐"),
        "om": ("ADDAA", "SPECIAL"), "ti": ("ፍሉይ", "ፍሉይ"), "fr": ("SPÉCIAL", "SPÉCIAL"), "es": ("ESPECIAL", "ESPECIAL"),
        "ru": ("ОСОБОЕ", "ОСОБОЕ"), "pt": ("ESPECIAL", "ESPECIAL"), "hi": ("स्पेशल", "स्पेशल"), "tr": ("ÖZEL", "ÖZEL"),
        "de": ("SPEZIAL", "SPEZIAL"), "it": ("SPECIALE", "SPECIALE"), "fa": ("ویژه", "ویژه"), "id": ("SPESIAL", "SPESIAL"),
    },
    "alert": {
        "en": ("ALERT", "ALERT"), "am": ("ማስጠንቀቂያ", "ማስጠንቀቂያ"), "ar": ("تنبيه", "تنبيه"), "zh": ("提醒", "提醒"),
        "om": ("AKEEKACHISA", "ALERT"), "ti": ("መጠንቀቕታ", "መጠንቀቕታ"), "fr": ("ALERTE", "ALERTE"), "es": ("ALERTA", "ALERTA"),
        "ru": ("ТРЕВОГА", "ТРЕВОГА"), "pt": ("ALERTA", "ALERTA"), "hi": ("अलर्ट", "अलर्ट"), "tr": ("UYARI", "UYARI"),
        "de": ("ACHTUNG", "ACHTUNG"), "it": ("AVVISO", "AVVISO"), "fa": ("هشدار", "هشدار"), "id": ("PERINGATAN", "ALERT"),
    },
}

VIP_INVITES = 3
GOLD_INVITES = 5
LEGEND_INVITES = 10

GOLD_COLOR_KEYS: frozenset[str] = frozenset({"champagne", "aurora", "rose", "crimson"})
GOLD_STYLE_KEYS: frozenset[str] = frozenset({"luxury", "double", "banner3d"})

TEMPLATES: tuple[EmojiTemplate, ...] = (
    # Free signature templates (16 — 8 neat rows × 2, ALL visually distinct, 100% pure-vector & editable!)
    EmojiTemplate("live", "🔴", "LIVE", "LIVE", "pill", "red", "pulse", "impact", "live_dot"),
    EmojiTemplate("sale", "🏷️", "SALE -50%", "SALE -50%", "ticket", "red", "sheen", "impact", "sale_slash"),
    EmojiTemplate("open", "🟢", "OPEN", "OPEN", "rounded", "emerald", "breathe", "bold", "open_marquee"),
    EmojiTemplate("new", "🆕", "NEW", "NEW", "chatbubble", "cyber", "drift", "bold", "new_burst"),
    EmojiTemplate("breaking", "📺", "BREAKING", "BREAKING", "stripe", "crimson", "shimmer", "impact", "breaking_bars"),
    EmojiTemplate("welcome", "💜", "WELCOME", "WELCOME", "pill", "lavender", "drift", "rounded", "welcome_sparkles"),
    EmojiTemplate("fresh", "💠", "NEW DROP", "NEW DROP", "shield", "ocean", "glow", "impact", "drop_splash"),
    EmojiTemplate("update", "🔄", "UPDATE", "UPDATE", "dashed", "teal", "sheen", "geo", "update_sync"),
    EmojiTemplate("soon", "⏳", "COMING SOON", "COMING SOON", "glass", "purple", "fade", "akira", "soon_clock"),
    EmojiTemplate("hot", "🔥", "HOT DEAL", "HOT DEAL", "banner3d", "sunset", "pulse", "akira", "hot_flame"),
    EmojiTemplate("join", "✈️", "JOIN US", "JOIN US", "chatbubble", "blue", "sway", "bold", "join_arrow"),
    EmojiTemplate("news", "📰", "NEWS", "NEWS", "double", "blue", "sheen", "serif", "news_desk"),
    EmojiTemplate("price", "🏷️", "PRICE", "PRICE", "pill", "emerald", "glow", "impact", "price_tag"),
    EmojiTemplate("discount", "💯", "DISCOUNT %", "DISCOUNT", "ticket", "purple", "shimmer", "impact", "discount_pct"),
    EmojiTemplate("free", "🎁", "FREE", "FREE", "banner3d", "gold", "pulse", "impact", "gift_bow"),
    EmojiTemplate("dm", "💬", "DM US", "DM US", "chatbubble", "emerald", "sway", "bold", "dm_bubbles"),
    # Exclusive VIP Referral Reward templates (12 — 6 neat rows × 2, hidden behind RED button!)
    EmojiTemplate("vip", "👑", "VIP", "VIP", "luxury", "gold", "glow", "akira", "vip_crown", vip_only=True, featured_blue=True),
    EmojiTemplate("official", "🏛️", "OFFICIAL", "OFFICIAL", "double", "blue", "glow", "serif", "official_crest", vip_only=True),
    EmojiTemplate("pro", "⚡", "PRO", "PRO", "stripe", "cyber", "sheen", "akira", "pro_circuit", vip_only=True),
    EmojiTemplate("king", "👑", "KING", "KING", "banner3d", "crimson", "breathe", "akira", "king_tiara", vip_only=True),
    EmojiTemplate("limited", "🌹", "LIMITED", "LIMITED", "ribbon", "rose", "fade", "impact", "limited_seal", vip_only=True),
    EmojiTemplate("verified", "✅", "VERIFIED", "VERIFIED", "pill", "emerald", "glow", "bold", "verified_seal", vip_only=True),
    EmojiTemplate("exclusive", "💎", "EXCLUSIVE", "EXCLUSIVE", "luxury", "aurora", "shimmer", "akira", "diamond_crest", vip_only=True),
    EmojiTemplate("best", "🏆", "BEST SELLER", "BEST", "shield", "gold", "pulse", "impact", "best_trophy", vip_only=True),
    EmojiTemplate("urgent", "🚨", "URGENT", "URGENT", "square", "red", "glitch", "impact", "urgent_alert", vip_only=True),
    EmojiTemplate("giveaway", "🎉", "GIVEAWAY", "GIVEAWAY", "banner3d", "purple", "shimmer", "akira", "gift_bow", vip_only=True),
    EmojiTemplate("special", "⭐", "SPECIAL", "SPECIAL", "luxury", "crimson", "glow", "akira", "special_star", vip_only=True),
    EmojiTemplate("alert", "⚠️", "ALERT", "ALERT", "square", "gold", "pulse", "impact", "urgent_alert", vip_only=True),
    # Seasonal Islamic & Neutral Event Templates (auto-unlock FREE for ALL users on Ramadan & Eid days!)
    EmojiTemplate("ramadan", "🌙", "RAMADAN", "RAMADAN KAREEM", "luxury", "gold", "glow", "akira", "king_tiara", vip_only=True, seasonal="ramadan"),
    EmojiTemplate("eid", "✨", "EID MUBARAK", "EID MUBARAK", "luxury", "emerald", "shimmer", "akira", "welcome_sparkles", vip_only=True, seasonal="eid"),
    EmojiTemplate("eid_fitr", "🌙", "EID AL-FITR", "EID AL-FITR", "double", "gold", "glow", "akira", "diamond_crest", vip_only=True, seasonal="eid"),
    EmojiTemplate("eid_adha", "🕌", "EID AL-ADHA", "EID AL-ADHA", "double", "emerald", "breathe", "akira", "official_crest", vip_only=True, seasonal="eid"),
    EmojiTemplate("new_year", "🎉", "2026", "2026", "pill", "gold", "shimmer", "impact", "new_burst", seasonal="new_year"),
)

TEMPLATE_MAP: dict[str, EmojiTemplate] = {t.key: t for t in TEMPLATES}


def _gregorian_to_islamic_approx(y: int, m: int, d: int) -> tuple[int, int, int]:
    """Pure-stdlib Tabular Islamic (Hijri) calendar conversion — returns (hy, hm, hd)."""
    # Julian Day Number (Gregorian)
    a = (14 - m) // 12
    yy = y + 4800 - a
    mm = m + 12 * a - 3
    jdn = d + (153 * mm + 2) // 5 + 365 * yy + yy // 4 - yy // 100 + yy // 400 - 32045
    l = jdn - 1948440 + 10632
    n = (l - 1) // 10631
    l = l - 10631 * n + 354
    j = ((10985 - l) // 5316) * ((50 * l) // 17719) + (l // 5670) * ((43 * l) // 15238)
    l = l - ((30 - j) // 15) * ((17719 * j) // 50) - (j // 16) * ((15238 * j) // 43) + 29
    hm = (24 * l) // 709
    hd = l - (709 * hm) // 24
    hy = 30 * n + j - 30
    return hy, hm, hd


def is_seasonal_unlocked(seasonal: str) -> bool:
    """Return True when Ramadan (month 9) or Eid al-Fitr (10/1-4) / Eid al-Adha (12/9-14) is active."""
    if not seasonal:
        return False
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc)
    _, hm, hd = _gregorian_to_islamic_approx(now.year, now.month, now.day)
    if seasonal == "ramadan":
        return hm == 9 or (hm == 8 and hd >= 29)
    if seasonal == "eid":
        # Includes ±1 day buffer for moon sighting
        return (hm == 10 and 1 <= hd <= 4) or (hm == 12 and 9 <= hd <= 14)
    if seasonal == "new_year":
        return (now.month == 12 and now.day == 31) or (now.month == 1 and now.day <= 5)
    return False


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
