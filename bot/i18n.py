from __future__ import annotations

STRINGS: dict[str, dict[str, str]] = {
    "am": {
        "welcome": (
            "💎 <b>EmojiTitle Studio Pro</b>\n\n"
            "ማንኛውንም <b>አማርኛ፣ English፣ ቁጥር እና ምልክት</b> ወደ እውነተኛ "
            "<b>Telegram Custom Emoji</b> ይቀይሩ — <b>ነፃ & ያለገደብ</b>!\n\n"
            "⚡ <b>60 FPS Animated .TGS Vector</b> (256MB server ላይ ይበራል!)\n"
            "🖼 <b>Static PNG (100×100)</b> & 🎞 <b>Video WEBM</b>\n"
            "💎 <b>Diamond Ice</b> ጨምሮ 11 ቀለሞች + ብጁ Hex\n"
            "🎭 <b>Adaptive Color</b> (<code>needs_repainting</code>)\n"
            "📥 <b>Import</b> & 🔀 <b>Merge</b> በ <code>t.me/addemoji/</code> ሊንክ\n\n"
            "💡 <i>ጽሁፍ ይላኩ ወይም <code>t.me/addemoji/...</code> ሊንክ ይለጥፉ!</i>"
        ),
        "btn_create": "✨ ኢሞጂ ፍጠር",
        "btn_import": "📥 ፓክ አስገባ",
        "btn_merge": "🔀 ፓኮች አዋህድ",
        "btn_packs": "📦 የኔ ፓኮች",
        "btn_styles": "💎 ቅጦች & ቀለም",
        "btn_settings": "⚙️ ቅንብሮች",
        "btn_help": "ℹ️ እርዳታ",
        "ask_text": (
            "✍️ <b>የሚፈልጉትን ጽሁፍ ይላኩ፦</b>\n"
            "• <b>Uppercase / lowercase / ቁጥሮች / ምልክቶች</b> ሁሉም ይደገፋሉ\n"
            "• ምሳሌ፦ <code>Diamond 2026!</code>፣ <code>AbCd#1</code>፣ <code>ሰላም ኢትዮጵያ</code>\n"
            "• ለ2 መስመር <code>|</code> ወይም Enter ይጠቀሙ (እስከ {max_len} ፊደል)"
        ),
        "ask_import": (
            "📥 <b>የCustom Emoji ፓክ ሊንክ ይላኩ፦</b>\n"
            "ምሳሌ፦ <code>https://t.me/addemoji/New_ie3e31_by_EmojiTitleBot</code>\n\n"
            "• <code>getStickerSet</code> እና <code>getCustomEmojiStickers</code> ተጠቅሜ "
            "እውነተኛ <code>custom_emoji_id</code>s ን አስገባለሁ።"
        ),
        "ask_merge_links": (
            "🔀 <b>ለማዋሃድ 2 ወይም ከዚያ በላይ ፓኮችን ይምረጡ ወይም ሊንኮቻቸውን ይላኩ፦</b>\n"
            "ምሳሌ፦\n<code>https://t.me/addemoji/pack_one\nhttps://t.me/addemoji/pack_two</code>\n\n"
            "<i>የመጀመሪያዎቹ artwork ፋይሎች (.tgs/.webm/.webp) ሳይበላሹ ይቀመጣሉ፤ "
            "Telegram በአዲሱ ፓክ ውስጥ አዲስ custom_emoji_id ሲፈጥር የድሮዎቹም ሳይጠፉ ይቆያሉ።</i>"
        ),
        "btn_cancel": "❌ ሰርዝ",
        "btn_back": "⬅️ ተመለስ",
        "btn_menu": "🏠 ዋና ማውጫ",
        "text_too_long": "⚠️ ጽሁፉ ከ {max_len} ፊደል በላይ ነው። እባክዎ አሳጥረው ይላኩ።",
        "text_empty": "⚠️ እባክዎ ትክክለኛ ጽሁፍ ይላኩ።",
        "preview_caption": (
            "💎 <b>ቅድመ እይታ (Live Preview)</b>\n"
            "📝 ጽሁፍ፦ <code>{text}</code>\n"
            "📐 ሁኔታ፦ <b>{mode}</b> ({tiles} ኢሞጂ){case_tag}\n"
            "🎭 ቅጥ፦ <b>{style}</b> | ቀለም፦ <b>{color}</b>\n"
            "🔤 ፎንት፦ <b>{font}</b>\n"
            "🎞 ቅርጽ፦ <b>{fmt}</b>{anim_line}{repaint_line}{append_line}\n\n"
            "<i>ቅንብሮችን አስተካክለው «ፓክ ፍጠር» ይጫኑ 👇</i>"
        ),
        "mode_letters": "በፊደል (Per Character)",
        "mode_banner": "ባነር (Title Banner)",
        "mode_badge": "ነጠላ ባጅ (1×1 Badge)",
        "fmt_tgs": "⚡ Animated TGS (60fps Vector)",
        "fmt_static": "🖼 Static PNG (100×100)",
        "fmt_video": "🎞 Video WEBM (VP9 Alpha)",
        "btn_build": "✅ ፓክ ፍጠር & ወደ Telegram ጨምር",
        "btn_style": "🎭 ቅጥ",
        "btn_color": "💎 ቀለም",
        "btn_font": "🔤 ፎንት",
        "btn_mode": "📐 ሁኔታ",
        "btn_fmt": "🎞 ቅርጽ",
        "btn_anim": "⚡ አኒሜሽን",
        "btn_tiles": "🔢 ስፋት",
        "btn_lines": "↩️ መስመር",
        "btn_pack_name": "🏷 የፓክ ስም",
        "btn_append_pack": "➕ ባለው ላይ ጨምር",
        "btn_custom_hex": "🖌 ብጁ Hex ቀለም",
        "ask_hex": (
            "🖌 <b>Hex ቀለም ይላኩ፦</b>\n"
            "• ነጠላ፦ <code>#38BDF8</code> (💎 Diamond)\n"
            "• ግራዲየንት፦ <code>#0284C7-#7DD3FC</code>"
        ),
        "invalid_hex": "⚠️ ትክክል ያልሆነ Hex ቀለም ነው። ምሳሌ፦ <code>#38BDF8</code>",
        "ask_pack_title": "🏷 <b>የፓኩን መጠሪያ ስም ይላኩ</b> (እስከ 50 ፊደል)፦",
        "rendering": "⏳ ኢሞጂዎችን እያዘጋጀሁ ነው…\n<code>{bar}</code> {done}/{total}",
        "downloading": "📥 ዋናዎቹን artwork ፋይሎች እያወረድኩ ነው…\n<code>{bar}</code> {done}/{total}",
        "uploading": "☁️ ወደ Telegram Custom Emoji ፓክ እየጫንኩ ነው…\n<code>{bar}</code> {done}/{total}",
        "confirming": "🔍 Telegram ላይ <code>getStickerSet</code> + <code>getCustomEmojiStickers</code> እያረጋገጥኩ ነው…",
        "flood_wait": "⏳ Telegram rate limit — {sec} ሰከንድ እጠብቃለሁ…",
        "created_ok": (
            "✅ <b>የCustom Emoji ፓክ በTelegram ተረጋግጧል!</b>\n\n"
            "🏷 ስም፦ <b>{title}</b>\n"
            "🧩 ኢሞጂ ብዛት፦ <b>{count}</b>\n"
            "🎞 ቅርጽ፦ <b>{fmt}</b>{repaint_tag}\n"
            "🔗 ሊንክ፦ {link}\n\n"
            "💡 <i>«Add Emoji Pack» ተጭነው ወደ Telegram ይጨምሩ፤ "
            "«Show Emoji IDs» ተጭነው እውነተኛ custom_emoji_id ን ኮፒ ያድርጉ።</i>"
        ),
        "imported_ok": (
            "📥 <b>ፓኩ በተሳካ ሁኔታ ተገብቷል!</b>\n\n"
            "🏷 ስም፦ <b>{title}</b>\n"
            "🧩 ኢሞጂ ብዛት፦ <b>{count}</b>\n"
            "🎞 ቅርጽ፦ <b>{fmt}</b>{repaint_tag}\n"
            "🔗 ሊንክ፦ {link}"
        ),
        "merged_ok": (
            "🔀 <b>ፓኮቹ በተሳካ ሁኔታ ተዋህደዋል!</b>\n\n"
            "🏷 አዲስ ፓክ፦ <b>{title}</b>\n"
            "🧩 የተረጋገጠ ብዛት፦ <b>{count}</b> ({fmt})\n"
            "📚 ምንጮች፦ {sources}\n"
            "{notes}"
            "🔗 ሊንክ፦ {link}\n\n"
            "<i>ማስታወሻ፦ ዋናው artwork እና fallback emoji 100% ተጠብቋል፤ "
            "Telegram በአዲሱ ፓክ ውስጥ አዲስ custom_emoji_id ይሰጣል (የድሮዎቹም ሳይጠፉ ይቆያሉ)።</i>"
        ),
        "appended_ok": (
            "✅ <b>{added} አዲስ ኢሞጂዎች ተጨምረው ተረጋግጠዋል!</b>\n\n"
            "🏷 ፓክ፦ <b>{title}</b>\n"
            "🧩 ጠቅላላ ብዛት፦ <b>{count}/200</b>\n"
            "🔗 ሊንክ፦ {link}"
        ),
        "pack_detail": (
            "📦 <b>{title}</b>\n"
            "🆔 Short name፦ <code>{short_name}</code>\n"
            "🧩 ብዛት፦ <b>{count}</b> | 🎞 ቅርጽ፦ <b>{fmt}</b>\n"
            "📌 ምንጭ፦ <b>{source}</b>{repaint_tag}\n"
            "🔗 https://t.me/addemoji/{short_name}"
        ),
        "btn_add_emoji": "➕ Add Emoji Pack",
        "btn_share": "📤 Share Pack",
        "btn_ids": "🆔 Emoji IDs",
        "btn_preview_ent": "✨ Preview Entities",
        "btn_delete_pack": "🗑 ፓክ ሰርዝ",
        "btn_new_one": "✨ ሌላ ፍጠር",
        "btn_do_merge": "🔀 አሁን አዋህድ ({n})",
        "btn_merge_links": "🔗 በሊንክ አዋህድ",
        "packs_empty": "📦 እስካሁን የተፈጠረ ወይም የገባ የኢሞጂ ፓክ የለም።\nጽሁፍ ይላኩ ወይም «ፓክ አስገባ» ይጫኑ!",
        "packs_header": "📦 <b>የእርስዎ Custom Emoji ፓኮች ({count}):</b>",
        "pack_deleted": "🗑 ፓኩ ተሰርዟል።",
        "pack_delete_confirm": "⚠️ <b>{title}</b> ን መሰረዝ እርግጠኛ ነዎት?",
        "btn_yes_delete": "አዎ፣ ሰርዝ",
        "no_active_draft": "⚠️ መጀመሪያ ጽሁፍ ይላኩ ወይም /create ይጠቀሙ።",
        "pick_style": "🎭 <b>ቅጥ ይምረጡ፦</b>",
        "pick_color": "💎 <b>ቀለም ይምረጡ (Diamond Ice ተካቷል!)፦</b>",
        "pick_font": "🔤 <b>ፎንት ይምረጡ፦</b>",
        "pick_fmt": "🎞 <b>የኢሞጂ ቅርጽ ይምረጡ፦</b>",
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
            "💎 ነባሪ ቀለም፦ <b>{color}</b>\n"
            "🔤 ነባሪ ፎንት፦ <b>{font}</b>\n"
            "⚡ ነባሪ አኒሜሽን፦ <b>{anim}</b>"
        ),
        "btn_toggle_lang": "🌐 ቋንቋ ቀይር (AM/EN)",
        "help_text": (
            "ℹ️ <b>EmojiTitle Studio Pro መመሪያ</b>\n"
            "<blockquote expandable><b>ትእዛዞች፦</b>\n"
            "/start — ዋና ማውጫ\n"
            "/create — አዲስ animated custom emoji ፍጠር\n"
            "/icons — JOIN BIRR፣ Crypto፣ Trading፣ BotDev፣ Channel 3D\n"
            "/import — <code>t.me/addemoji/...</code> ፓክ አስገባ\n"
            "/merge — 2+ ፓኮችን አዋህድ (artwork ሳይቀየር)\n"
            "/my_emoji — ፓኮች፣ Emoji IDs & Share\n"
            "/dice — Animated giveaway 🎲 🎯 🎰 ⚽ 🎳\n"
            "/styles — ቅጦች፣ ቀለሞች (💎 Diamond) & አኒሜሽኖች\n"
            "/settings — ቋንቋ እና ነባሪ ምርጫዎች\n\n"
            "• <b>Inline Mode፦</b> በማንኛውም ቻት <code>@text2sticker1_bot ጽሁፍ</code> ብለው ይላኩ\n"
            "• <b>Message Effects፦</b> 🎉 🔥 ❤️ 👍 ነፃ ሙሉ ስክሪን እነማዎች\n"
            "• <b>Uppercase / lowercase / 123 / !@# / አማርኛ</b> ይደገፋሉ\n"
            "• <b>TGS (60fps Vector)</b>፣ <b>Static PNG</b> እና <b>WEBM</b>\n"
            "• Adaptive Color (<code>needs_repainting</code>) ይደገፋል\n"
            "• ፎቶ በመላክ ወደ ግሪድ ኢሞጂ ይከፋፈላል</blockquote>"
        ),
        "styles_overview": (
            "💎 <b>ቅጦች፣ ቀለሞች & አኒሜሽኖች</b>\n\n"
            "<b>ቅጦች (8)፦</b> {styles}\n"
            "<b>ቀለሞች (11 + Hex)፦</b> {colors}\n"
            "<b>አኒሜሽኖች (6)፦</b> {anims}\n"
            "<b>ፎንቶች (8 + አማርኛ)፦</b> {fonts}\n\n"
            "<i>ለመሞከር ማንኛውንም ጽሁፍ ይላኩ!</i>"
        ),
        "photo_menu": "🖼 <b>ፎቶ ወደ Custom Emoji ግሪድ መከፋፈያ</b>\nመጠን ይምረጡ (ስፋት × ቁመት)፦",
        "photo_splitting": "⏳ ፎቶውን ወደ {cols}×{rows} ኢሞጂዎች እየከፋፈልኩ ነው…",
        "pack_full_new": "ℹ️ የተመረጠው ፓክ 200 ሞልቷል፤ በአዲስ ፓክ ውስጥ እየፈጠርኩ ነው።",
        "entity_note": (
            "\n\n⚠️ <i>ማስታወሻ፦ Bot custom_emoji entity ን በቻት ውስጥ በምስል እንዲያሳይ "
            "የቦቱ ባለቤት Telegram Premium ወይም Fragment username ሊያስፈልገው ይችላል። "
            "ከላይ ያሉት ግን እውነተኛ custom_emoji_id entities ናቸው!</i>"
        ),
        "error_generic": "❌ ስህተት፦ <code>{err}</code>",
        "access_denied": "⛔ ይህ ቦት ለግል አገልግሎት የተቆለፈ ነው።",
        "stats_text": "📊 <b>የቦቱ ሁኔታ</b>\n👥 ተጠቃሚዎች፦ <b>{users}</b>\n📦 ፓኮች፦ <b>{packs}</b>\n🧩 ኢሞጂዎች፦ <b>{emojis}</b>",
        "lang_name_am": "አማርኛ",
        "lang_name_en": "English",
    },
    "en": {
        "welcome": (
            "💎 <b>EmojiTitle Studio Pro</b>\n\n"
            "Turn any <b>English, Amharic, numbers & symbols</b> into real "
            "<b>Telegram Custom Emoji</b> — <b>free & unlimited</b>!\n\n"
            "⚡ <b>60 FPS Animated .TGS Vector</b> (runs smoothly on 256MB!)\n"
            "🖼 <b>Static PNG (100×100)</b> & 🎞 <b>Video WEBM</b>\n"
            "💎 <b>Diamond Ice</b> + 10 more palettes + custom Hex\n"
            "🎭 <b>Adaptive Color</b> (<code>needs_repainting</code>)\n"
            "📥 <b>Import</b> & 🔀 <b>Merge</b> packs via <code>t.me/addemoji/</code>\n\n"
            "💡 <i>Send any text to design, or paste a <code>t.me/addemoji/</code> link!</i>"
        ),
        "btn_create": "✨ Create Emoji",
        "btn_import": "📥 Import Pack",
        "btn_merge": "🔀 Merge Packs",
        "btn_packs": "📦 My Packs",
        "btn_styles": "💎 Styles & Colors",
        "btn_settings": "⚙️ Settings",
        "btn_help": "ℹ️ Help",
        "ask_text": (
            "✍️ <b>Send the text to turn into custom emoji:</b>\n"
            "• Supports <b>UPPERCASE, lowercase, numbers & symbols</b>\n"
            "• Examples: <code>Diamond 2026!</code>, <code>AbCd#1</code>, <code>ሰላም ኢትዮጵያ</code>\n"
            "• Use <code>|</code> or Enter for 2 lines (up to {max_len} chars)"
        ),
        "ask_import": (
            "📥 <b>Send a Telegram Custom Emoji pack link:</b>\n"
            "Example: <code>https://t.me/addemoji/New_ie3e31_by_EmojiTitleBot</code>\n\n"
            "• Uses <code>getStickerSet</code> + <code>getCustomEmojiStickers</code> to import "
            "real <code>custom_emoji_id</code> metadata."
        ),
        "ask_merge_links": (
            "🔀 <b>Select 2+ saved packs below or paste their links:</b>\n"
            "Example:\n<code>https://t.me/addemoji/pack_one\nhttps://t.me/addemoji/pack_two</code>\n\n"
            "<i>Exact original artwork (.tgs/.webm/.webp) & fallback emojis are preserved losslessly. "
            "Telegram mints new custom_emoji_ids in the merged pack while keeping source packs intact.</i>"
        ),
        "btn_cancel": "❌ Cancel",
        "btn_back": "⬅️ Back",
        "btn_menu": "🏠 Main Menu",
        "text_too_long": "⚠️ Text exceeds {max_len} characters. Please shorten it.",
        "text_empty": "⚠️ Please send valid text.",
        "preview_caption": (
            "💎 <b>Live Preview</b>\n"
            "📝 Text: <code>{text}</code>\n"
            "📐 Mode: <b>{mode}</b> ({tiles} emojis){case_tag}\n"
            "🎭 Style: <b>{style}</b> | Color: <b>{color}</b>\n"
            "🔤 Font: <b>{font}</b>\n"
            "🎞 Format: <b>{fmt}</b>{anim_line}{repaint_line}{append_line}\n\n"
            "<i>Customize below, then tap Create Pack 👇</i>"
        ),
        "mode_letters": "Per Character",
        "mode_banner": "Title Banner",
        "mode_badge": "Single Badge (1×1)",
        "fmt_tgs": "⚡ Animated TGS (60fps Vector)",
        "fmt_static": "🖼 Static PNG (100×100)",
        "fmt_video": "🎞 Video WEBM (VP9 Alpha)",
        "btn_build": "✅ Create Pack & Add to Telegram",
        "btn_style": "🎭 Style",
        "btn_color": "💎 Color",
        "btn_font": "🔤 Font",
        "btn_mode": "📐 Mode",
        "btn_fmt": "🎞 Format",
        "btn_anim": "⚡ Animation",
        "btn_tiles": "🔢 Tiles",
        "btn_lines": "↩️ Lines",
        "btn_pack_name": "🏷 Pack Title",
        "btn_append_pack": "➕ Add to Pack",
        "btn_custom_hex": "🖌 Custom Hex Color",
        "ask_hex": (
            "🖌 <b>Send a Hex color:</b>\n"
            "• Single: <code>#38BDF8</code> (💎 Diamond)\n"
            "• Gradient: <code>#0284C7-#7DD3FC</code>"
        ),
        "invalid_hex": "⚠️ Invalid hex color. Example: <code>#38BDF8</code>",
        "ask_pack_title": "🏷 <b>Send a display title for the pack</b> (up to 50 chars):",
        "rendering": "⏳ Rendering emojis…\n<code>{bar}</code> {done}/{total}",
        "downloading": "📥 Downloading original artwork…\n<code>{bar}</code> {done}/{total}",
        "uploading": "☁️ Uploading to Telegram Custom Emoji pack…\n<code>{bar}</code> {done}/{total}",
        "confirming": "🔍 Verifying via <code>getStickerSet</code> + <code>getCustomEmojiStickers</code>…",
        "flood_wait": "⏳ Telegram rate limit — waiting {sec}s automatically…",
        "created_ok": (
            "✅ <b>Custom Emoji pack confirmed by Telegram!</b>\n\n"
            "🏷 Title: <b>{title}</b>\n"
            "🧩 Emojis: <b>{count}</b>\n"
            "🎞 Format: <b>{fmt}</b>{repaint_tag}\n"
            "🔗 Link: {link}\n\n"
            "💡 <i>Tap «Add Emoji Pack» to install, or «Emoji IDs» to copy real custom_emoji_ids.</i>"
        ),
        "imported_ok": (
            "📥 <b>Pack imported successfully!</b>\n\n"
            "🏷 Title: <b>{title}</b>\n"
            "🧩 Emojis: <b>{count}</b>\n"
            "🎞 Format: <b>{fmt}</b>{repaint_tag}\n"
            "🔗 Link: {link}"
        ),
        "merged_ok": (
            "🔀 <b>Packs merged & confirmed by Telegram!</b>\n\n"
            "🏷 New Pack: <b>{title}</b>\n"
            "🧩 Confirmed Count: <b>{count}</b> ({fmt})\n"
            "📚 Sources: {sources}\n"
            "{notes}"
            "🔗 Link: {link}\n\n"
            "<i>Original artwork & fallback emojis preserved 100%. "
            "Telegram assigns new custom_emoji_ids in the merged pack; original packs stay untouched.</i>"
        ),
        "appended_ok": (
            "✅ <b>Added {added} emojis & confirmed by Telegram!</b>\n\n"
            "🏷 Pack: <b>{title}</b>\n"
            "🧩 Pack total: <b>{count}/200</b>\n"
            "🔗 Link: {link}"
        ),
        "pack_detail": (
            "📦 <b>{title}</b>\n"
            "🆔 Short name: <code>{short_name}</code>\n"
            "🧩 Count: <b>{count}</b> | 🎞 Format: <b>{fmt}</b>\n"
            "📌 Source: <b>{source}</b>{repaint_tag}\n"
            "🔗 https://t.me/addemoji/{short_name}"
        ),
        "btn_add_emoji": "➕ Add Emoji Pack",
        "btn_share": "📤 Share Pack",
        "btn_ids": "🆔 Emoji IDs",
        "btn_preview_ent": "✨ Preview Entities",
        "btn_delete_pack": "🗑 Delete Pack",
        "btn_new_one": "✨ Create Another",
        "btn_do_merge": "🔀 Merge Selected ({n})",
        "btn_merge_links": "🔗 Merge by Links",
        "packs_empty": "📦 No packs yet.\nSend text to create one, or tap «Import Pack»!",
        "packs_header": "📦 <b>Your Custom Emoji Packs ({count}):</b>",
        "pack_deleted": "🗑 Pack deleted.",
        "pack_delete_confirm": "⚠️ Delete pack <b>{title}</b>?",
        "btn_yes_delete": "Yes, Delete",
        "no_active_draft": "⚠️ Send some text first or use /create.",
        "pick_style": "🎭 <b>Choose a style:</b>",
        "pick_color": "💎 <b>Choose a color palette (Diamond Ice included!):</b>",
        "pick_font": "🔤 <b>Choose a font:</b>",
        "pick_fmt": "🎞 <b>Choose emoji format:</b>",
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
            "💎 Default Color: <b>{color}</b>\n"
            "🔤 Default Font: <b>{font}</b>\n"
            "⚡ Default Animation: <b>{anim}</b>"
        ),
        "btn_toggle_lang": "🌐 Language (AM/EN)",
        "help_text": (
            "ℹ️ <b>EmojiTitle Studio Pro Guide</b>\n"
            "<blockquote expandable><b>Commands:</b>\n"
            "/start — Main menu\n"
            "/create — Create animated custom emoji\n"
            "/icons — JOIN BIRR, Crypto, Trading, BotDev, Channel 3D\n"
            "/import — Import a <code>t.me/addemoji/</code> pack\n"
            "/merge — Merge 2+ packs losslessly\n"
            "/my_emoji — Manage packs, Emoji IDs & Share\n"
            "/dice — Animated giveaway 🎲 🎯 🎰 ⚽ 🎳\n"
            "/styles — Styles, colors (💎 Diamond) & animations\n"
            "/settings — Language & defaults\n\n"
            "• <b>Inline Mode:</b> Type <code>@text2sticker1_bot text</code> in any chat\n"
            "• <b>Message Effects:</b> Free 🎉 🔥 ❤️ 👍 full-screen bursts\n"
            "• Supports <b>UPPER, lower, 123, symbols & Amharic</b>\n"
            "• <b>TGS (60fps Vector)</b>, <b>Static PNG</b> & <b>WEBM</b>\n"
            "• Adaptive Color (<code>needs_repainting</code>)\n"
            "• Send any photo to split it into a custom emoji grid</blockquote>"
        ),
        "styles_overview": (
            "💎 <b>Styles, Colors & Animations</b>\n\n"
            "<b>Styles (8):</b> {styles}\n"
            "<b>Colors (11 + Hex):</b> {colors}\n"
            "<b>Animations (6):</b> {anims}\n"
            "<b>Fonts (8 + Amharic):</b> {fonts}\n\n"
            "<i>Send any text to preview live!</i>"
        ),
        "photo_menu": "🖼 <b>Photo-to-Emoji Grid Splitter</b>\nPick a grid size (cols × rows):",
        "photo_splitting": "⏳ Slicing photo into {cols}×{rows} custom emojis…",
        "pack_full_new": "ℹ️ Selected pack reached 200 emojis — creating a new pack instead.",
        "entity_note": (
            "\n\n⚠️ <i>Note: Telegram requires the bot owner to hold Telegram Premium or a Fragment collectible "
            "username for bots to render custom_emoji entities visually in chats. The IDs above are real Telegram custom_emoji_ids.</i>"
        ),
        "error_generic": "❌ Error: <code>{err}</code>",
        "access_denied": "⛔ This bot is restricted to authorized users.",
        "stats_text": "📊 <b>Bot Stats</b>\n👥 Users: <b>{users}</b>\n📦 Packs: <b>{packs}</b>\n🧩 Emojis: <b>{emojis}</b>",
        "lang_name_am": "አማርኛ",
        "lang_name_en": "English",
    },
}


def tr(lang: str, key: str, **kwargs: object) -> str:
    bucket = STRINGS.get(lang, STRINGS["en"])
    text = bucket.get(key) or STRINGS["en"].get(key) or key
    return text.format(**kwargs) if kwargs else text
