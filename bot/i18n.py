from __future__ import annotations

STRINGS: dict[str, dict[str, str]] = {
    "am": {
        "welcome": (
            "✨ <b>እንኳን ወደ EmojiTitle Studio በደህና መጡ!</b>\n\n"
            "ማንኛውንም <b>አማርኛ ወይም English</b> ጽሁፍ ወደ Telegram Custom Emoji ባነር እና ፓክ "
            "<b>በነፃ እና ያለገደብ</b> ይቀይሩ (Static PNG እና Animated WebM)!\n\n"
            "💡 <b>ቀጥታ ጀምሩ፦</b> የሚፈልጉትን ጽሁፍ ይላኩ (ለምሳሌ <code>CASH BA CASH</code> "
            "ወይም <code>ሰላም ኢትዮጵያ</code>) ወይም ከታች ያለውን ቁልፍ ይጫኑ።\n"
            "🖼 <b>ፎቶ መከፋፈል፦</b> ማንኛውንም ፎቶ ከላኩ ወደ Custom Emoji ግሪድ እከፋፍለዋለሁ!"
        ),
        "btn_create": "✨ ኢሞጂ ፍጠር",
        "btn_packs": "📦 የኔ ፓኮች",
        "btn_styles": "🎨 ቅጦች & ቀለም",
        "btn_settings": "⚙️ ቅንብሮች",
        "btn_help": "ℹ️ እርዳታ",
        "ask_text": (
            "✍️ <b>የሚፈልጉትን ጽሁፍ ይላኩ፦</b>\n"
            "ምሳሌ፦ <code>CASH BA CASH</code>፣ <code>VIP</code>፣ <code>ሰላም ኢትዮጵያ</code>\n\n"
            "• እስከ {max_len} ፊደል ድረስ\n"
            "• ለ2 መስመር <code>|</code> ወይም Enter ይጠቀሙ"
        ),
        "btn_cancel": "❌ ሰርዝ",
        "btn_back": "⬅️ ተመለስ",
        "btn_menu": "🏠 ዋና ማውጫ",
        "text_too_long": "⚠️ ጽሁፉ ከ {max_len} ፊደል በላይ ነው። እባክዎ አሳጥረው ይላኩ።",
        "text_empty": "⚠️ እባክዎ ትክክለኛ ጽሁፍ ይላኩ።",
        "preview_caption": (
            "🎨 <b>ቅድመ እይታ (Preview)</b>\n"
            "📝 ጽሁፍ፦ <code>{text}</code>\n"
            "📐 ሁኔታ፦ <b>{mode}</b> ({tiles} ኢሞጂ)\n"
            "🎭 ቅጥ፦ <b>{style}</b> | ቀለም፦ <b>{color}</b>\n"
            "🔤 ፎንት፦ <b>{font}</b> | ቅርጽ፦ <b>{fmt}</b>{anim_line}\n"
            "{append_line}"
            "\n<i>ቅንብሮችን ከታች ቀይረው «ፓክ ፍጠር» ይጫኑ 👇</i>"
        ),
        "mode_banner": "ባነር (Title Banner)",
        "mode_letters": "በፊደል (Per Letter)",
        "mode_badge": "ነጠላ ባጅ (1×1 Badge)",
        "fmt_static": "Static PNG",
        "fmt_video": "Animated WebM",
        "btn_build": "✅ ፓክ ፍጠር & ወደ Telegram ጨምር",
        "btn_style": "🎭 ቅጥ",
        "btn_color": "🎨 ቀለም",
        "btn_font": "🔤 ፎንት",
        "btn_mode": "📐 ሁኔታ",
        "btn_fmt": "🎞 Static / Anim",
        "btn_anim": "⚡ አኒሜሽን",
        "btn_tiles": "🔢 ስፋት (Tiles)",
        "btn_lines": "↩️ መስመር",
        "btn_case": "Aa/AA",
        "btn_pack_name": "🏷 የፓክ ስም",
        "btn_append_pack": "➕ ባለው ፓክ ላይ ጨምር",
        "btn_custom_hex": "🖌 ብጁ Hex ቀለም",
        "ask_hex": (
            "🖌 <b>Hex ቀለም ይላኩ፦</b>\n"
            "• ነጠላ፦ <code>#10B981</code>\n"
            "• ግራዲየንት፦ <code>#FF5500-#FFD700</code>"
        ),
        "invalid_hex": "⚠️ ትክክል ያልሆነ Hex ቀለም ነው። ምሳሌ፦ <code>#10B981</code> ወይም <code>#FF5500-#FFD700</code>",
        "ask_pack_title": "🏷 <b>የፓኩን መጠሪያ ስም ይላኩ</b> (እስከ 50 ፊደል)፦",
        "rendering": "⏳ ኢሞጂዎችን እያዘጋጀሁ ነው… ({done}/{total})",
        "uploading": "☁️ ወደ Telegram Custom Emoji ፓክ እየጫንኩ ነው… ({done}/{total})",
        "flood_wait": "⏳ Telegram ለ {sec} ሰከንድ እንድንጠብቅ ጠይቋል… ወዲያው እቀጥላለሁ።",
        "created_ok": (
            "✅ <b>የኢሞጂ ፓክዎ ተዘጋጅቷል!</b>\n\n"
            "🏷 ስም፦ <b>{title}</b>\n"
            "🧩 ኢሞጂ ብዛት፦ <b>{count}</b> ({fmt})\n"
            "🔗 ሊንክ፦ {link}\n\n"
            "💡 <i>«Add Emoji Pack» የሚለውን ተጭነው ወደ Telegram ይጨምሩ። "
            "በቻት ውስጥ Custom Emoji ለመላክ Telegram Premium ያስፈልጋል (ማየት ግን ሁሉም ይችላል)።</i>"
        ),
        "appended_ok": (
            "✅ <b>{added} አዲስ ኢሞጂዎች ተጨምረዋል!</b>\n\n"
            "🏷 ፓክ፦ <b>{title}</b>\n"
            "🧩 አሁን ያለው ብዛት፦ <b>{count}/200</b>\n"
            "🔗 ሊንክ፦ {link}"
        ),
        "btn_add_emoji": "➕ Add Emoji Pack",
        "btn_add_more": "➕ ተጨማሪ ጨምር",
        "btn_delete_pack": "🗑 ፓክ ሰርዝ",
        "btn_new_one": "✨ ሌላ ፍጠር",
        "packs_empty": "📦 እስካሁን የፈጠሩት የኢሞጂ ፓክ የለም።\nጽሁፍ በመላክ የመጀመሪያውን ይፍጠሩ!",
        "packs_header": "📦 <b>የእርስዎ ኢሞጂ ፓኮች ({count}):</b>",
        "pack_deleted": "🗑 ፓኩ ተሰርዟል።",
        "pack_delete_confirm": "⚠️ <b>{title}</b> የተባለውን ፓክ እርግጠኛ ነዎት መሰረዝ ይፈልጋሉ?",
        "btn_yes_delete": "አዎ፣ ሰርዝ",
        "no_active_draft": "⚠️ መጀመሪያ ጽሁፍ ይላኩ ወይም /create ይጠቀሙ።",
        "pick_style": "🎭 <b>ቅጥ ይምረጡ፦</b>",
        "pick_color": "🎨 <b>ቀለም ይምረጡ፦</b>",
        "pick_font": "🔤 <b>ፎንት ይምረጡ፦</b>",
        "pick_anim": "⚡ <b>አኒሜሽን ይምረጡ፦</b>",
        "pick_tiles": "🔢 <b>የባነር ስፋት (Tiles) ይምረጡ፦</b>",
        "pick_mode": "📐 <b>የኢሞጂ ሁኔታ ይምረጡ፦</b>",
        "pick_append": "➕ <b>የሚጨመርበትን ፓክ ይምረጡ፦</b>",
        "opt_new_pack": "🆕 አዲስ ፓክ ፍጠር",
        "opt_auto": "🤖 Auto",
        "settings_text": (
            "⚙️ <b>ቅንብሮች</b>\n\n"
            "🌐 ቋንቋ፦ <b>{lang_name}</b>\n"
            "🎞 ነባሪ ቅርጽ፦ <b>{fmt}</b>\n"
            "🎭 ነባሪ ቅጥ፦ <b>{style}</b>\n"
            "🎨 ነባሪ ቀለም፦ <b>{color}</b>\n"
            "🔤 ነባሪ ፎንት፦ <b>{font}</b>\n\n"
            "<i>እዚህ የምትመርጡት ለሚቀጥሉት ኢሞጂዎች በራስ-ሰር ይተገበራል።</i>"
        ),
        "btn_toggle_lang": "🌐 ቋንቋ ቀይር (EN/AM)",
        "help_text": (
            "ℹ️ <b>አጠቃቀም መመሪያ</b>\n\n"
            "1️⃣ <b>ጽሁፍ ባነር፦</b> ማንኛውንም ጽሁፍ ይላኩ (ለምሳሌ <code>CASH BA CASH</code>)።\n"
            "2️⃣ <b>ሁለት መስመር፦</b> በ<code>|</code> ወይም Enter ይለዩ (ምሳሌ <code>CASH|BA CASH</code>)።\n"
            "3️⃣ <b>በፊደል ፓክ፦</b> በሁኔታ ውስጥ <i>በፊደል</i> ይምረጡ።\n"
            "4️⃣ <b>ፎቶ መከፋፈል፦</b> ማንኛውንም ፎቶ ይላኩ → ወደ 3×1 / 4×2 / 3×3 ኢሞጂ ይከፋፈላል።\n"
            "5️⃣ <b>Static & Animated፦</b> PNG (ፈጣን) ወይም WebM VP9 (አኒሜሽን + transparent)።\n\n"
            "<b>ትእዛዞች፦</b>\n"
            "/start — ዋና ማውጫ\n"
            "/create — አዲስ ኢሞጂ ፍጠር\n"
            "/my_emoji — የኔ ፓኮች\n"
            "/styles — ቅጦች & ቀለሞች\n"
            "/settings — ቅንብሮች\n\n"
            "💚 <i>ቦቱ 100% ነፃ እና ያለ ገደብ ነው! (የTelegram ራሱ ገደብ፦ በ1 ፓክ እስከ 200 ኢሞጂ።)</i>"
        ),
        "styles_overview": (
            "🎨 <b>ያሉ ቅጦች፣ ቀለሞች & አኒሜሽኖች</b>\n\n"
            "<b>ቅጦች (8)፦</b> {styles}\n"
            "<b>ቀለሞች (10 + ብጁ Hex)፦</b> {colors}\n"
            "<b>አኒሜሽኖች (6)፦</b> {anims}\n"
            "<b>ፎንቶች (8 + አማርኛ)፦</b> {fonts}\n\n"
            "<i>ለመሞከር ማንኛውንም ጽሁፍ ይላኩ!</i>"
        ),
        "photo_menu": (
            "🖼 <b>ፎቶ ወደ Custom Emoji መከፋፈያ</b>\n"
            "የግሪድ መጠን ይምረጡ (ስፋት × ቁመት)፦"
        ),
        "photo_splitting": "⏳ ፎቶውን ወደ {cols}×{rows} ኢሞጂዎች እየከፋፈልኩ ነው…",
        "pack_full_new": "ℹ️ የተመረጠው ፓክ 200 ሞልቷል፤ በአዲስ ፓክ ውስጥ እየፈጠርኩ ነው።",
        "error_generic": "❌ ስህተት ተፈጥሯል፦ <code>{err}</code>\nእባክዎ ደግመው ይሞክሩ።",
        "access_denied": "⛔ ይህ ቦት ለግል አገልግሎት የተቆለፈ ነው።",
        "stats_text": (
            "📊 <b>የቦቱ ሁኔታ</b>\n"
            "👥 ተጠቃሚዎች፦ <b>{users}</b>\n"
            "📦 የተፈጠሩ ፓኮች፦ <b>{packs}</b>\n"
            "🧩 ጠቅላላ ኢሞጂዎች፦ <b>{emojis}</b>"
        ),
        "lang_name_am": "አማርኛ",
        "lang_name_en": "English",
    },
    "en": {
        "welcome": (
            "✨ <b>Welcome to EmojiTitle Studio!</b>\n\n"
            "Turn any <b>English or Amharic</b> text into Telegram Custom Emoji title banners "
            "and packs — <b>free & unlimited</b> (Static PNG and Animated WebM)!\n\n"
            "💡 <b>Start right away:</b> just send any text (e.g. <code>CASH BA CASH</code> "
            "or <code>ሰላም ኢትዮጵያ</code>) or tap a button below.\n"
            "🖼 <b>Split images:</b> send any photo to slice it into a custom emoji grid!"
        ),
        "btn_create": "✨ Create Emoji",
        "btn_packs": "📦 My Packs",
        "btn_styles": "🎨 Styles & Colors",
        "btn_settings": "⚙️ Settings",
        "btn_help": "ℹ️ Help",
        "ask_text": (
            "✍️ <b>Send the text you want to turn into custom emojis:</b>\n"
            "Examples: <code>CASH BA CASH</code>, <code>VIP</code>, <code>ሰላም ኢትዮጵያ</code>\n\n"
            "• Up to {max_len} characters\n"
            "• Use <code>|</code> or Enter for 2 lines"
        ),
        "btn_cancel": "❌ Cancel",
        "btn_back": "⬅️ Back",
        "btn_menu": "🏠 Main Menu",
        "text_too_long": "⚠️ Text exceeds {max_len} characters. Please shorten it.",
        "text_empty": "⚠️ Please send valid text.",
        "preview_caption": (
            "🎨 <b>Live Preview</b>\n"
            "📝 Text: <code>{text}</code>\n"
            "📐 Mode: <b>{mode}</b> ({tiles} emojis)\n"
            "🎭 Style: <b>{style}</b> | Color: <b>{color}</b>\n"
            "🔤 Font: <b>{font}</b> | Format: <b>{fmt}</b>{anim_line}\n"
            "{append_line}"
            "\n<i>Customize below, then tap Create Pack 👇</i>"
        ),
        "mode_banner": "Title Banner",
        "mode_letters": "Per Letter",
        "mode_badge": "Single Badge (1×1)",
        "fmt_static": "Static PNG",
        "fmt_video": "Animated WebM",
        "btn_build": "✅ Create Pack & Add to Telegram",
        "btn_style": "🎭 Style",
        "btn_color": "🎨 Color",
        "btn_font": "🔤 Font",
        "btn_mode": "📐 Mode",
        "btn_fmt": "🎞 Static / Anim",
        "btn_anim": "⚡ Animation",
        "btn_tiles": "🔢 Tiles",
        "btn_lines": "↩️ Lines",
        "btn_case": "Aa/AA",
        "btn_pack_name": "🏷 Pack Title",
        "btn_append_pack": "➕ Add to Existing Pack",
        "btn_custom_hex": "🖌 Custom Hex Color",
        "ask_hex": (
            "🖌 <b>Send a Hex color:</b>\n"
            "• Single: <code>#10B981</code>\n"
            "• Gradient: <code>#FF5500-#FFD700</code>"
        ),
        "invalid_hex": "⚠️ Invalid hex color. Example: <code>#10B981</code> or <code>#FF5500-#FFD700</code>",
        "ask_pack_title": "🏷 <b>Send a display title for the pack</b> (up to 50 chars):",
        "rendering": "⏳ Rendering emojis… ({done}/{total})",
        "uploading": "☁️ Uploading to Telegram Custom Emoji pack… ({done}/{total})",
        "flood_wait": "⏳ Telegram asked us to wait {sec}s (rate limit)… continuing automatically.",
        "created_ok": (
            "✅ <b>Your emoji pack is ready!</b>\n\n"
            "🏷 Title: <b>{title}</b>\n"
            "🧩 Emojis: <b>{count}</b> ({fmt})\n"
            "🔗 Link: {link}\n\n"
            "💡 <i>Tap «Add Emoji Pack» to install it on Telegram. "
            "Sending custom emojis in chats requires Telegram Premium (everyone can view them).</i>"
        ),
        "appended_ok": (
            "✅ <b>Added {added} new emojis!</b>\n\n"
            "🏷 Pack: <b>{title}</b>\n"
            "🧩 Pack total: <b>{count}/200</b>\n"
            "🔗 Link: {link}"
        ),
        "btn_add_emoji": "➕ Add Emoji Pack",
        "btn_add_more": "➕ Add More",
        "btn_delete_pack": "🗑 Delete Pack",
        "btn_new_one": "✨ Create Another",
        "packs_empty": "📦 You haven't created any emoji packs yet.\nSend any text to make your first one!",
        "packs_header": "📦 <b>Your Emoji Packs ({count}):</b>",
        "pack_deleted": "🗑 Pack deleted.",
        "pack_delete_confirm": "⚠️ Delete pack <b>{title}</b>?",
        "btn_yes_delete": "Yes, Delete",
        "no_active_draft": "⚠️ Send some text first or use /create.",
        "pick_style": "🎭 <b>Choose a style:</b>",
        "pick_color": "🎨 <b>Choose a color palette:</b>",
        "pick_font": "🔤 <b>Choose a font:</b>",
        "pick_anim": "⚡ <b>Choose an animation:</b>",
        "pick_tiles": "🔢 <b>Choose banner width (tiles):</b>",
        "pick_mode": "📐 <b>Choose generation mode:</b>",
        "pick_append": "➕ <b>Choose a pack to append to:</b>",
        "opt_new_pack": "🆕 Create New Pack",
        "opt_auto": "🤖 Auto",
        "settings_text": (
            "⚙️ <b>Settings</b>\n\n"
            "🌐 Language: <b>{lang_name}</b>\n"
            "🎞 Default Format: <b>{fmt}</b>\n"
            "🎭 Default Style: <b>{style}</b>\n"
            "🎨 Default Color: <b>{color}</b>\n"
            "🔤 Default Font: <b>{font}</b>\n\n"
            "<i>Choices here apply automatically to new emoji drafts.</i>"
        ),
        "btn_toggle_lang": "🌐 Language (AM/EN)",
        "help_text": (
            "ℹ️ <b>How to Use</b>\n\n"
            "1️⃣ <b>Title Banner:</b> Send any text (e.g. <code>CASH BA CASH</code>).\n"
            "2️⃣ <b>Two Lines:</b> Separate with <code>|</code> or Enter (e.g. <code>CASH|BA CASH</code>).\n"
            "3️⃣ <b>Per Letter Pack:</b> Pick <i>Per Letter</i> mode.\n"
            "4️⃣ <b>Image Splitter:</b> Send any photo → slice into 3×1 / 4×2 / 3×3 emojis.\n"
            "5️⃣ <b>Static & Animated:</b> PNG (instant) or VP9 WebM (animated + transparent).\n\n"
            "<b>Commands:</b>\n"
            "/start — Main menu\n"
            "/create — New emoji draft\n"
            "/my_emoji — Your packs\n"
            "/styles — Styles & colors\n"
            "/settings — Settings\n\n"
            "💚 <i>100% free & unlimited bot! (Telegram platform limit: 200 emojis per pack.)</i>"
        ),
        "styles_overview": (
            "🎨 <b>Available Styles, Colors & Animations</b>\n\n"
            "<b>Styles (8):</b> {styles}\n"
            "<b>Colors (10 + custom Hex):</b> {colors}\n"
            "<b>Animations (6):</b> {anims}\n"
            "<b>Fonts (8 + Amharic):</b> {fonts}\n\n"
            "<i>Send any text to preview them live!</i>"
        ),
        "photo_menu": (
            "🖼 <b>Photo-to-Emoji Grid Splitter</b>\n"
            "Pick a grid size (cols × rows):"
        ),
        "photo_splitting": "⏳ Slicing photo into {cols}×{rows} custom emojis…",
        "pack_full_new": "ℹ️ Selected pack reached 200 emojis — creating a new pack instead.",
        "error_generic": "❌ Error: <code>{err}</code>\nPlease try again.",
        "access_denied": "⛔ This bot is restricted to authorized users.",
        "stats_text": (
            "📊 <b>Bot Stats</b>\n"
            "👥 Users: <b>{users}</b>\n"
            "📦 Packs created: <b>{packs}</b>\n"
            "🧩 Total emojis: <b>{emojis}</b>"
        ),
        "lang_name_am": "አማርኛ",
        "lang_name_en": "English",
    },
}


def tr(lang: str, key: str, **kwargs: object) -> str:
    bucket = STRINGS.get(lang, STRINGS["en"])
    text = bucket.get(key) or STRINGS["en"].get(key) or key
    return text.format(**kwargs) if kwargs else text
