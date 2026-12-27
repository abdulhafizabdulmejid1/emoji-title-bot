"""International language catalog: 4 featured languages + 12 more hidden under 'More Languages'.

Every phrase is written in natural, conversational, everyday wording — never stiff word-for-word translation.
"""
from __future__ import annotations

PRIMARY_LANGS: tuple[str, ...] = ("en", "ar")
MORE_LANGS: tuple[str, ...] = ("am", "zh", "om", "ti", "fr", "es", "ru", "pt", "hi", "tr", "de", "it", "fa", "id")
ALL_LANGS: tuple[str, ...] = PRIMARY_LANGS + MORE_LANGS

LANG_META: dict[str, tuple[str, str]] = {
    "am": ("🇪🇹", "አማርኛ"),
    "en": ("🇬🇧", "English"),
    "ar": ("🇸🇦", "العربية"),
    "zh": ("🇨🇳", "中文"),
    "om": ("🇪🇹", "Afaan Oromoo"),
    "ti": ("🇪🇹", "ትግርኛ"),
    "fr": ("🇫🇷", "Français"),
    "es": ("🇪🇸", "Español"),
    "ru": ("🇷🇺", "Русский"),
    "pt": ("🇧🇷", "Português"),
    "hi": ("🇮🇳", "हिन्दी"),
    "tr": ("🇹🇷", "Türkçe"),
    "de": ("🇩🇪", "Deutsch"),
    "it": ("🇮🇹", "Italiano"),
    "fa": ("🇮🇷", "فارسی"),
    "id": ("🇮🇩", "Bahasa Indonesia"),
}

LANG_PICKER_HEADER = (
    "🌍 <b>Choose your language</b>\n"
    "Choose a language below, or tap <b>More Languages…</b> for 14+ languages."
)

# Natural, conversational native phrases for Arabic, Chinese & all 12 'More' languages.
# Full Amharic ("am") and English ("en") sets live in bot/i18n.py.
EXTRA_STRINGS: dict[str, dict[str, str]] = {
    "ar": {
        "welcome_short": "يا هلا في <b>@{bot}</b>! 👋\nاكتب أي كلام (عربي، إنجليزي، أمهرية) ونحوله لك إيموجي متحرك رهيب، أو أرسل صورة ونجهزها ستيكر — مجاناً وبدون حدود!",
        "preview_prompt": "اختر <b>الخط واللون والشكل والحركة</b> على ذوقك",
        "btn_create_set": "✅ جهّز الحزمة",
        "btn_add_emoji": "➕ أضفها لتيليجرام",
        "btn_share": "📤 شاركها",
        "btn_ids": "🆔 الأرقام",
        "btn_preview_ent": "✨ شوف الشكل",
        "btn_new_one": "✨ سوّ واحد ثاني",
        "btn_packs": "📦 حزمي",
        "btn_cancel": "❌ خلاص إلغاء",
        "btn_back": "⬅️ رجوع",
        "btn_menu": "🏠 الرئيسية",
        "btn_toggle_lang": "🌍 اللغة",
        "ask_text": "✍️ <b>أرسل النص اللي تبي تحوله إيموجي:</b>\n(حتى {max_len} حرف — استخدم <code>|</code> لو تبيه سطرين)",
        "photo_menu": "🖼 <b>تقطيع الصورة إلى إيموجي</b>\nاختر المقاس:",
        "lang_saved": "✅ تمام، لغتك الآن: <b>العربية</b>",
        "btn_support": "💬 الدعم",
        "support_intro": "💬 <b>يا هلا! أنا مساعد الدعم.</b>\n\nاكتب أي سؤال وبأي لغة — أساعدك بكل ود وسرعة!\n\n<i>اضغط الزر تحت متى ما بغيت ترجع.</i>",
        "btn_support_exit": "❌ إنهاء الدعم",
    },
    "zh": {
        "welcome_short": "你好！欢迎来到 <b>@{bot}</b> 👋\n发一句话，马上帮你做成超好看的动态表情；发张照片，直接做成精致贴纸。完全免费，随便用！",
        "preview_prompt": "挑一个你喜欢的<b>字体、配色、造型和动效</b>",
        "btn_create_set": "✅ 生成表情包",
        "btn_add_emoji": "➕ 加到 Telegram",
        "btn_share": "📤 分享给朋友",
        "btn_ids": "🆔 表情编号",
        "btn_preview_ent": "✨ 看效果",
        "btn_new_one": "✨ 再做一个",
        "btn_packs": "📦 我的合集",
        "btn_cancel": "❌ 算了",
        "btn_back": "⬅️ 返回",
        "btn_menu": "🏠 首页",
        "btn_toggle_lang": "🌍 换语言",
        "ask_text": "✍️ <b>把想做的文字发给我：</b>\n（最多 {max_len} 字，用 <code>|</code> 可以换行）",
        "photo_menu": "🖼 <b>把照片切成表情格</b>\n选个大小：",
        "lang_saved": "✅ 已设为<b>中文</b>",
        "btn_support": "💬 客服支持",
        "support_intro": "💬 <b>你好！我是客服助手。</b>\n\n有任何问题都可以用你习惯的语言直接问我，我会耐心帮你解答！\n\n<i>点下面的按钮可以随时退出客服模式。</i>",
        "btn_support_exit": "❌ 退出客服",
    },
    "om": {
        "welcome_short": "Baga nagaan gara <b>@{bot}</b> dhufte! 👋\nBarreeffama ergi — imoogii bareedaa siif nan hojjedha. Suuraas ergi — istiikariitti siif nan jijjiira. Hunduu bilisa!",
        "preview_prompt": "<b>Qubee, halluu, bocaafi sochii</b> siif tolu filadhu",
        "btn_create_set": "✅ Amma Uumi",
        "btn_add_emoji": "➕ Telegram itti dabali",
        "btn_share": "📤 Hiriyaaf ergi",
        "btn_packs": "📦 Kan koo",
        "btn_cancel": "❌ Dhiisi",
        "btn_back": "⬅️ Deebi'i",
        "btn_menu": "🏠 Jalqaba",
        "btn_toggle_lang": "🌍 Afaan jijjiiri",
        "lang_saved": "✅ Afaan kee: <b>Afaan Oromoo</b>",
        "btn_support": "💬 Gargaarsa",
    },
    "ti": {
        "welcome_short": "እንቋዕ ብደሓን መጻእካ ናብ <b>@{bot}</b>! 👋\nዝኾነ ጽሑፍ ስደድ — ጽቡቕ ዝንቀሳቐስ ኢሞጂ ክሰርሓልካ እየ። ስእሊ እውን ናብ ስቲከር እቕይረልካ። ኩሉ ብነጻ!",
        "preview_prompt": "ዝፈተኻዮ <b>ፊደል፣ ሕብሪ፣ ቅርጺን ምንቅስቓስን</b> ምረጽ",
        "btn_create_set": "✅ ሕጂ ፍጠር",
        "btn_add_emoji": "➕ ናብ ቴሌግራም ወስኽ",
        "btn_share": "📤 ኣካፍል",
        "btn_packs": "📦 ናተይ",
        "btn_cancel": "❌ ይትረፍ",
        "btn_back": "⬅️ ተመለስ",
        "btn_menu": "🏠 ቀንዲ ገጽ",
        "btn_toggle_lang": "🌍 ቋንቋ ቀይር",
        "lang_saved": "✅ ቋንቋኻ፡ <b>ትግርኛ</b>",
        "btn_support": "💬 ሓገዝ",
    },
    "fr": {
        "welcome_short": "Salut et bienvenue sur <b>@{bot}</b> ! 👋\nEnvoie un texte pour le transformer en émoji animé stylé, ou une photo pour en faire un sticker. 100 % gratuit et sans limite !",
        "preview_prompt": "Choisis ton <b>style, ta police, ta couleur et ton effet</b>",
        "btn_create_set": "✅ Créer mon pack",
        "btn_add_emoji": "➕ Ajouter sur Telegram",
        "btn_share": "📤 Partager",
        "btn_packs": "📦 Mes packs",
        "btn_cancel": "❌ Annuler",
        "btn_back": "⬅️ Retour",
        "btn_menu": "🏠 Accueil",
        "btn_toggle_lang": "🌍 Langue",
        "lang_saved": "✅ C’est parti en <b>Français</b> !",
        "btn_support": "💬 Support",
    },
    "es": {
        "welcome_short": "¡Hola! Bienvenido a <b>@{bot}</b> 👋\nMándame cualquier texto y lo convierto en emojis animados brutales, o una foto para hacer tu sticker. ¡Gratis y sin límites!",
        "preview_prompt": "Elige <b>letra, color, estilo y movimiento</b> a tu gusto",
        "btn_create_set": "✅ Crear mi pack",
        "btn_add_emoji": "➕ Añadir a Telegram",
        "btn_share": "📤 Compartir",
        "btn_packs": "📦 Mis packs",
        "btn_cancel": "❌ Cancelar",
        "btn_back": "⬅️ Volver",
        "btn_menu": "🏠 Inicio",
        "btn_toggle_lang": "🌍 Idioma",
        "lang_saved": "✅ ¡Listo en <b>Español</b>!",
        "btn_support": "💬 Soporte",
    },
    "ru": {
        "welcome_short": "Привет! Добро пожаловать в <b>@{bot}</b> 👋\nКидай любой текст — сделаю крутые анимированные эмодзи. Или скинь фото — превращу в стильный стикер. Всё бесплатно и без лимитов!",
        "preview_prompt": "Подбери <b>шрифт, цвет, стиль и анимацию</b>",
        "btn_create_set": "✅ Готово, создать!",
        "btn_add_emoji": "➕ Добавить себе",
        "btn_share": "📤 Поделиться",
        "btn_packs": "📦 Мои паки",
        "btn_cancel": "❌ Отмена",
        "btn_back": "⬅️ Назад",
        "btn_menu": "🏠 В начало",
        "btn_toggle_lang": "🌍 Язык",
        "lang_saved": "✅ Отлично, язык — <b>Русский</b>!",
        "btn_support": "💬 Поддержка",
    },
    "pt": {
        "welcome_short": "E aí, bem-vindo ao <b>@{bot}</b>! 👋\nManda qualquer texto que eu transformo em emoji animado top, ou uma foto pra virar figurinha. Tudo grátis e sem limite!",
        "preview_prompt": "Escolhe a <b>fonte, cor, estilo e animação</b>",
        "btn_create_set": "✅ Criar pacote",
        "btn_add_emoji": "➕ Adicionar no Telegram",
        "btn_share": "📤 Compartilhar",
        "btn_packs": "📦 Meus pacotes",
        "btn_cancel": "❌ Cancelar",
        "btn_back": "⬅️ Voltar",
        "btn_menu": "🏠 Início",
        "btn_toggle_lang": "🌍 Idioma",
        "lang_saved": "✅ Fechado, em <b>Português</b>!",
        "btn_support": "💬 Suporte",
    },
    "hi": {
        "welcome_short": "नमस्ते! <b>@{bot}</b> में आपका स्वागत है 👋\nकोई भी टेक्स्ट भेजो, तुरंत बढ़िया एनिमेटेड इमोजी बना दूंगा। या कोई फोटो भेजो, उसे शानदार स्टिकर बना दूंगा — बिल्कुल फ्री और अनलिमिटेड!",
        "preview_prompt": "अपनी पसंद का <b>फ़ॉन्ट, रंग, स्टाइल और एनीमेशन</b> चुनो",
        "btn_create_set": "✅ पैक बनाओ",
        "btn_add_emoji": "➕ Telegram में जोड़ो",
        "btn_share": "📤 दोस्तों को भेजो",
        "btn_packs": "📦 मेरे पैक",
        "btn_cancel": "❌ रहने दो",
        "btn_back": "⬅️ पीछे",
        "btn_menu": "🏠 होम",
        "btn_toggle_lang": "🌍 भाषा",
        "lang_saved": "✅ बढ़िया! भाषा: <b>हिन्दी</b>",
        "btn_support": "💬 सहायता",
    },
    "tr": {
        "welcome_short": "Selam, <b>@{bot}</b>’a hoş geldin! 👋\nNe yazarsan yaz anında şık hareketli emojiye, fotoğrafını da havalı çıkartmaya çevireyim. Tamamen ücretsiz ve sınırsız!",
        "preview_prompt": "Beğendiğin <b>yazı tipini, rengi, şekli ve efekti</b> seç",
        "btn_create_set": "✅ Paketi Oluştur",
        "btn_add_emoji": "➕ Telegram’a Ekle",
        "btn_share": "📤 Paylaş",
        "btn_packs": "📦 Paketlerim",
        "btn_cancel": "❌ Vazgeç",
        "btn_back": "⬅️ Geri",
        "btn_menu": "🏠 Ana Sayfa",
        "btn_toggle_lang": "🌍 Dil",
        "lang_saved": "✅ Süper! Dil: <b>Türkçe</b>",
        "btn_support": "💬 Destek",
    },
    "de": {
        "welcome_short": "Hey und willkommen bei <b>@{bot}</b>! 👋\nSchick mir einfach einen Text für coole animierte Emojis oder ein Foto für deinen eigenen Sticker. Alles kostenlos & ohne Limit!",
        "preview_prompt": "Such dir <b>Schrift, Farbe, Look und Animation</b> aus",
        "btn_create_set": "✅ Pack erstellen",
        "btn_add_emoji": "➕ Zu Telegram",
        "btn_share": "📤 Teilen",
        "btn_packs": "📦 Meine Packs",
        "btn_cancel": "❌ Abbrechen",
        "btn_back": "⬅️ Zurück",
        "btn_menu": "🏠 Start",
        "btn_toggle_lang": "🌍 Sprache",
        "lang_saved": "✅ Alles klar, <b>Deutsch</b> ist aktiv!",
        "btn_support": "💬 Support",
    },
    "it": {
        "welcome_short": "Ciao, benvenuto su <b>@{bot}</b>! 👋\nScrivimi un testo e te lo trasformo in emoji animate pazzesche, oppure mandami una foto per farci uno sticker. Tutto gratis e senza limiti!",
        "preview_prompt": "Scegli <b>font, colore, stile e animazione</b>",
        "btn_create_set": "✅ Crea pacchetto",
        "btn_add_emoji": "➕ Aggiungi su Telegram",
        "btn_share": "📤 Condividi",
        "btn_packs": "📦 I miei pacchetti",
        "btn_cancel": "❌ Annulla",
        "btn_back": "⬅️ Indietro",
        "btn_menu": "🏠 Home",
        "btn_toggle_lang": "🌍 Lingua",
        "lang_saved": "✅ Perfetto, lingua: <b>Italiano</b>!",
        "btn_support": "💬 Supporto",
    },
    "fa": {
        "welcome_short": "سلام، به <b>@{bot}</b> خوش اومدی! 👋\nهر متنی بفرستی فوری تبدیل به ایموجی متحرک خفن می‌کنم، عکست رو هم استیکر شیک می‌سازم. کاملاً رایگان و نامحدود!",
        "preview_prompt": "<b>فونت، رنگ، طرح و حرکت</b> دلخواهت رو انتخاب کن",
        "btn_create_set": "✅ بساز!",
        "btn_add_emoji": "➕ اضافه کن به تلگرام",
        "btn_share": "📤 بفرست برای بقیه",
        "btn_packs": "📦 بسته‌هام",
        "btn_cancel": "❌ بی‌خیال",
        "btn_back": "⬅️ برگشت",
        "btn_menu": "🏠 خانه",
        "btn_toggle_lang": "🌍 زبان",
        "lang_saved": "✅ عالیه! زبان شد <b>فارسی</b>",
        "btn_support": "💬 پشتیبانی",
    },
    "id": {
        "welcome_short": "Halo, selamat datang di <b>@{bot}</b>! 👋\nKirim teks apa aja biar langsung jadi emoji animasi keren, atau kirim foto biar jadi stiker kece. Gratis & tanpa batas!",
        "preview_prompt": "Pilih <b>font, warna, gaya, dan animasi</b> sesukamu",
        "btn_create_set": "✅ Buat Paketnya",
        "btn_add_emoji": "➕ Pasang di Telegram",
        "btn_share": "📤 Bagikan",
        "btn_packs": "📦 Paketku",
        "btn_cancel": "❌ Batal",
        "btn_back": "⬅️ Kembali",
        "btn_menu": "🏠 Beranda",
        "btn_toggle_lang": "🌍 Bahasa",
        "lang_saved": "✅ Mantap! Bahasa: <b>Bahasa Indonesia</b>",
        "btn_support": "💬 Bantuan",
    },
}


def lang_label(code: str) -> str:
    flag, name = LANG_META.get(code, ("🌐", code))
    return f"{flag} {name}"


def detect_telegram_lang(language_code: str | None) -> str | None:
    """Normalize Telegram user.language_code (e.g. 'ar-SA', 'zh-hans', 'pt-br') to our catalog."""
    if not language_code:
        return None
    raw = language_code.strip().lower().replace("_", "-")
    if raw in ALL_LANGS:
        return raw
    base = raw.split("-", 1)[0]
    if base in ALL_LANGS:
        return base
    # Common aliases
    aliases = {"iw": "ar", "fil": "id", "ms": "id", "prs": "fa", "uz": "ru"}
    mapped = aliases.get(base)
    return mapped if mapped in ALL_LANGS else None
