import asyncio
from datetime import datetime, timezone, timedelta
import html
import os
import random
import re
import threading
import time
from flask import Flask
from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import TelegramError
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes
from telegram.request import HTTPXRequest

TOKEN = "8635335052:AAFBTPfuWZI1tcUFxUyTyCbsQVW376EY7ko"
ADMIN_CHAT_ID = 6632236983
OWNER_USERNAME = "RAHU_LKING89"

IST = timezone(timedelta(hours=5, minutes=30))

DROP_INTERVAL_SEC = 60          # Har 1 minute mein drop check
DELETE_AFTER_SEC = 90           # 1.5 minute (90 sec) baad delete

# Custom Telegram Premium Emoji IDs
PREMIUM_EMOJIS = {
    "check_green_1": ("✅", "6120898777046847624"),
    "check_tick": ("✔️", "6138522591230431210"),
    "dollar": ("💵", "5409048419211682843"),
    "fire": ("🔥", "5424972470023104089"),
    "hundred": ("💯", "5341498088408234504"),
    "mail": ("✉️", "5253742260054409879"),
    "gem": ("💎", "5427168083074628963"),
    "sparkles": ("✨", "5325547803936572038"),
    "warn_1": ("⚠️", "5447644880824181073"),
    "warn_2": ("⚠️", "5420323339723881652"),
    "zap": ("⚡️", "5456140674028019486"),
    "point_down": ("👇", "6147439566107186310"),
    "check_green_2": ("✅", "6235253239080555488"),
    "money_wings": ("💸", "6235445786759402354"),
    "crown": ("👑", "6237864166879663987"),
    "point_up": ("👆", "6242033978828658746"),
    "black_heart": ("🖤", "6089212286453421366"),
    "heart_fire": ("❤️‍🔥", "6271496672795168606"),
    "green_circle": ("🟢", "6057495125498532044"),
    "check_green_3": ("✅", "6293973469310750476"),
    "check_box": ("☑️", "6294243652818440053"),
    "us_1": ("🇺🇸", "5927014272449121774"),
    "fr_1": ("🇫🇷", "5929224892116372973"),
    "gb_1": ("🇬🇧", "5931790087103712847"),
    "de_1": ("🇩🇪", "5927115483353452394"),
    "ee_1": ("🇪🇪", "5931471885861653379"),
    "cn_1": ("🇨🇳", "5931311876855041546"),
    "fr_2": ("🇫🇷", "5931269906434624310"),
    "it_1": ("🇮🇹", "5929167717511728417"),
    "cn_2": ("🇨🇳", "5931775140617522845"),
    "ca_1": ("🇨🇦", "5931392338772363929"),
    "ca_2": ("🇨🇦", "5929303008981552310"),
    "us_2": ("🇺🇸", "5927292517610426176"),
    "fr_3": ("🇫🇷", "5929366200835379025"),
    "gb_2": ("🇬🇧", "5929543986711629299"),
    "it_2": ("🇮🇹", "5929520364391501021"),
    "gb_3": ("🇬🇧", "5931270292981681113"),
    "de_2": ("🇩🇪", "5929306118537875460"),
    "jp_1": ("🇯🇵", "5931725117133426301"),
    "jp_2": ("🇯🇵", "5931417421381373761"),
    "kr_1": ("🇰🇷", "5931666361980816560"),
    "kr_2": ("🇰🇷", "5929131489462587104"),
    "bags": ("🛍", "6025939738781814561"),
    "red_heart": ("❤️", "5460698549157115644"),
    "dollar_2": ("💵", "6102802976022203577"),
}

# (bin_pattern, card_type, region_name, flag_key, bank_name)
CARD_PROFILES = [
    ("541333xxxxxx", "MASTERCARD • CREDIT", "UNITED STATES", "us_1", "JPMORGAN CHASE BANK"),
    ("512345xxxxxx", "MASTERCARD • CREDIT", "CANADA", "ca_2", "ROYAL BANK OF CANADA"),
    ("453201xxxxxx", "VISA • CREDIT", "UNITED STATES", "us_2", "BANK OF AMERICA"),
    ("491612xxxxxx", "VISA • DEBIT", "UNITED KINGDOM", "gb_1", "BARCLAYS BANK UK"),
    ("534567xxxxxx", "MASTERCARD • CREDIT", "UNITED KINGDOM", "gb_2", "HSBC UK BANK"),
    ("497010xxxxxx", "VISA • CREDIT", "FRANCE", "fr_1", "BNP PARIBAS"),
    ("520082xxxxxx", "MASTERCARD • CREDIT", "GERMANY", "de_1", "DEUTSCHE BANK AG"),
    ("402360xxxxxx", "VISA • DEBIT", "ITALY", "it_1", "UNICREDIT SPA"),
    ("453968xxxxxx", "VISA • CREDIT", "JAPAN", "jp_1", "MUFG BANK LTD"),
    ("457973xxxxxx", "VISA • CREDIT", "SOUTH KOREA", "kr_1", "KOOKMIN BANK"),
    ("621700xxxxxx", "UNIONPAY • CREDIT", "CHINA", "cn_1", "ICBC CHINA"),
    ("451416xxxxxx", "VISA • CREDIT", "CANADA", "ca_1", "TD CANADA TRUST"),
]


def pe(key: str) -> str:
    fallback, eid = PREMIUM_EMOJIS[key]
    return f'<tg-emoji emoji-id="{eid}">{html.escape(fallback)}</tg-emoji>'


def now_ist_str() -> str:
    return datetime.now(IST).strftime("%d %b %Y • %I:%M:%S %p IST")


app_flask = Flask(__name__)

# Har group/chat ke liye separate state:
# registered_chats: {chat_id: {"title": str, "type": str}}
# started_chats: set[int] -> sirf first /start par buttons dikhane ke liye
# active_drops: {chat_id: {"message_id": int, "sent_at": float}} -> ek waqt mein sirf 1 drop
state_lock = threading.Lock()
registered_chats: dict[int, dict] = {
    ADMIN_CHAT_ID: {"title": "Admin DM", "type": "private"}
}
started_chats: set[int] = set()
active_drops: dict[int, dict] = {}
auto_drop_enabled = True
bot_username_cache = None


def luhn_check_digit(partial_number: str) -> int:
    digits = [int(ch) for ch in partial_number]
    total = 0
    parity = (len(digits) + 1) % 2
    for i, d in enumerate(digits):
        if i % 2 == parity:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return (10 - (total % 10)) % 10


def generate_luhn_card(bin_pattern: str = "541333xxxxxx") -> str:
    clean = re.sub(r"[^0-9xX]", "", bin_pattern).lower()
    if not clean:
        clean = "541333xxxxxx"

    if len(clean) < 16:
        clean = clean + ("x" * (16 - len(clean)))
    elif len(clean) > 16:
        clean = clean[:16]

    body = ""
    for ch in clean[:-1]:
        body += str(random.randint(0, 9)) if ch == "x" else ch

    return body + str(luhn_check_digit(body))


def build_single_random_card_message(chat_title: str = "KUSHAL CC DROP GROUP") -> str:
    bin_pat, card_type, region_name, flag_key, bank_name = random.choice(CARD_PROFILES)
    cc = generate_luhn_card(bin_pat)
    mm = f"{random.randint(1, 12):02d}"
    yy = str(random.randint(2027, 2031))
    cvv_len = 4 if cc.startswith(("34", "37")) else 3
    cvv = "".join(str(random.randint(0, 9)) for _ in range(cvv_len))

    title_safe = html.escape(chat_title.upper())
    owner_safe = html.escape(OWNER_USERNAME)
    time_safe = html.escape(now_ist_str())

    return (
        f"{pe('fire')} <b>{title_safe}</b> {pe('fire')}\n\n"
        f"{pe('check_green_1')} <b>𝗖𝗔𝗥𝗗:</b>\n"
        f"<code>{cc}|{mm}|{yy}|{cvv}</code>\n"
        f"════════════════════\n"
        f"{pe('gem')} <b>𝗧𝗬𝗣𝗘:</b> <code>{html.escape(card_type)}</code>\n"
        f"{pe('sparkles')} <b>𝗥𝗘𝗚𝗜𝗢𝗡:</b> {pe(flag_key)} <b>{html.escape(region_name)}</b>\n"
        f"{pe('dollar')} <b>𝗕𝗔𝗡𝗞:</b> <code>{html.escape(bank_name)}</code>\n"
        f"{pe('zap')} <b>𝗩𝗔𝗟𝗜𝗗𝗜𝗧𝗬:</b> <code>{time_safe}</code>\n\n"
        f"════════════════════════\n"
        f"{pe('gem')} <b>Next drop after delete • Auto-deletes in 90s (1.5 min)</b> {pe('hundred')}\n"
        f"{pe('crown')} <b>Owner:</b> <code>{owner_safe}</code> {pe('money_wings')} {pe('heart_fire')}"
    )


async def get_bot_username(bot: Bot) -> str:
    global bot_username_cache
    if bot_username_cache:
        return bot_username_cache
    me = await bot.get_me()
    bot_username_cache = me.username or ""
    return bot_username_cache


async def build_first_start_keyboard(bot: Bot) -> InlineKeyboardMarkup:
    username = await get_bot_username(bot)
    add_url = f"https://t.me/{username}?startgroup=true" if username else "https://t.me"

    clip_drop_btn = InlineKeyboardButton(
        text="clip drop group cc",
        callback_data="clip_drop_group_cc",
        api_kwargs={"style": "primary"},
    )
    add_group_btn = InlineKeyboardButton(
        text="➕ Add My Group",
        url=add_url,
        api_kwargs={"style": "primary"},
    )
    return InlineKeyboardMarkup([
        [clip_drop_btn],
        [add_group_btn],
    ])


async def is_bot_admin_in_chat(bot: Bot, chat_id: int) -> bool:
    if chat_id > 0:
        return True
    try:
        me = await bot.get_me()
        member = await bot.get_chat_member(chat_id=chat_id, user_id=me.id)
        return member.status in ("administrator", "creator")
    except Exception:
        return False


def register_chat_session(chat_id: int, title: str, chat_type: str):
    with state_lock:
        registered_chats[chat_id] = {
            "title": title or str(chat_id),
            "type": chat_type or "group",
        }


async def send_single_drop_locked(bot: Bot, chat_id: int) -> tuple[bool, str]:
    """
    Har chat/group ke liye ek waqt mein sirf 1 hi drop bhejta hai.
    Jab tak purana drop delete na ho, tab tak doosra drop bilkul nahin aata.
    """
    with state_lock:
        existing = active_drops.get(chat_id)
        if existing is not None:
            rem = max(0, int(DELETE_AFTER_SEC - (time.time() - existing["sent_at"])))
            return (
                False,
                f"⚠️ Pehla drop abhi active hai ({rem}s baad delete hoga). Delete hone ke baad hi naya drop hoga.",
            )
        chat_title = registered_chats.get(chat_id, {}).get("title", "KUSHAL CC DROP GROUP")

    msg_html = build_single_random_card_message(chat_title=chat_title)
    sent_msg = await bot.send_message(
        chat_id=chat_id,
        text=msg_html,
        parse_mode="HTML",
    )

    with state_lock:
        if active_drops.get(chat_id) is None:
            active_drops[chat_id] = {
                "message_id": sent_msg.message_id,
                "sent_at": time.time(),
            }
            return True, "✅ 1 random CC drop bhej diya gaya (90s baad auto-delete)."
        return False, "⚠️ Drop lock already active hai."


async def delete_chat_drop_message(bot: Bot, chat_id: int, message_id: int) -> bool:
    try:
        await bot.delete_message(chat_id=chat_id, message_id=message_id)
        return True
    except TelegramError:
        return True
    except Exception:
        return False


@app_flask.route("/")
def home():
    with state_lock:
        groups = [cid for cid in registered_chats if cid < 0]
        active_list = list(active_drops.keys())
        enabled = auto_drop_enabled
    return {
        "status": "ok",
        "bot": "running",
        "owner": OWNER_USERNAME,
        "time_ist": now_ist_str(),
        "auto_drop_enabled": enabled,
        "registered_groups": groups,
        "active_drop_chats": active_list,
    }, 200


@app_flask.route("/health")
def health():
    return "OK", 200


def drop_lifecycle_worker():
    """
    - Har 60s check karta hai.
    - Agar kisi chat ka drop active hai, toh us chat mein naya drop NAHIN bhejta.
    - Jab drop 90s purana ho jata hai, toh usko delete karta hai aur lock release karta hai.
    """
    sync_bot = Bot(token=TOKEN, request=HTTPXRequest(connection_pool_size=12))

    while True:
        try:
            now = time.time()

            with state_lock:
                enabled = auto_drop_enabled
                expired_items = [
                    (cid, dict(info))
                    for cid, info in active_drops.items()
                    if (now - info["sent_at"]) >= DELETE_AFTER_SEC
                ]
                candidate_chats = [
                    cid for cid in registered_chats.keys()
                    if cid not in active_drops
                ]

            # 1. Expired drops delete karein aur lock release karein
            for cid, info in expired_items:
                mid = info.get("message_id")
                deleted_ok = asyncio.run(delete_chat_drop_message(sync_bot, cid, mid)) if mid else True
                if deleted_ok:
                    with state_lock:
                        curr = active_drops.get(cid)
                        if curr is not None and curr["sent_at"] == info["sent_at"]:
                            active_drops.pop(cid, None)

            # 2. Jin chats/groups mein koi active drop nahin hai, wahan 1 random drop bhejein
            if enabled:
                for cid in candidate_chats:
                    try:
                        async def _run_for_chat(target_id=cid):
                            if target_id < 0:
                                is_adm = await is_bot_admin_in_chat(sync_bot, target_id)
                                if not is_adm:
                                    return None
                            with state_lock:
                                if target_id in active_drops:
                                    return None
                                c_title = registered_chats.get(target_id, {}).get("title", "KUSHAL CC DROP GROUP")

                            msg_html = build_single_random_card_message(chat_title=c_title)
                            s_msg = await sync_bot.send_message(
                                chat_id=target_id,
                                text=msg_html,
                                parse_mode="HTML",
                            )
                            return s_msg.message_id

                        sent_mid = asyncio.run(_run_for_chat())
                        if sent_mid:
                            with state_lock:
                                if cid not in active_drops:
                                    active_drops[cid] = {
                                        "message_id": sent_mid,
                                        "sent_at": time.time(),
                                    }
                    except Exception:
                        pass

        except Exception:
            pass

        time.sleep(DROP_INTERVAL_SEC)


async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    if not chat or not update.message:
        return

    title = chat.title or chat.full_name or str(chat.id)
    register_chat_session(chat.id, title, chat.type)

    if chat.id < 0:
        is_adm = await is_bot_admin_in_chat(context.bot, chat.id)
        if not is_adm:
            await update.message.reply_text(
                f"{pe('warn_1')} <b>Group mein drop ke liye mujhe Admin (Delete Messages permission ke saath) banayein, phir /start bhejein.</b>",
                parse_mode="HTML",
            )
            return

    with state_lock:
        is_first_start = chat.id not in started_chats
        if is_first_start:
            started_chats.add(chat.id)
        has_active = chat.id in active_drops
        enabled = auto_drop_enabled

    kb = await build_first_start_keyboard(context.bot) if is_first_start else None
    lock_state = (
        f"{pe('warn_2')} <code>LOCKED (Active Drop)</code>"
        if has_active
        else f"{pe('green_circle')} <code>FREE</code>"
    )
    auto_state = (
        f"{pe('check_green_1')} <code>ON</code>"
        if enabled
        else f"{pe('warn_1')} <code>OFF</code>"
    )

    msg = (
        f"{pe('sparkles')} <b>KUSHAL CC DROP BOT</b> {pe('sparkles')}\n"
        f"══════════════════════════\n"
        f"{pe('crown')} <b>Owner:</b> <code>{html.escape(OWNER_USERNAME)}</code> {pe('money_wings')}\n"
        f"{pe('zap')} <b>IST Time:</b> <code>{html.escape(now_ist_str())}</code>\n"
        f"{pe('mail')} <b>Chat / Group:</b> <b>{html.escape(title)}</b> (<code>{chat.id}</code>)\n"
        f"{pe('fire')} <b>Auto-Drop:</b> {auto_state}\n"
        f"{pe('check_box')} <b>Drop Lock:</b> {lock_state}\n"
        f"══════════════════════════\n"
        f"{pe('check_tick')} <code>/start</code> — Session start\n"
        f"{pe('check_tick')} <code>/drop</code> — 1 random drop (delete ke baad hi agla)\n"
        f"{pe('check_tick')} <code>/autodrop on|off</code> — Admin: Auto-drop start/stop\n"
        f"{pe('check_tick')} <code>/status</code> — Admin: Live status\n"
        f"══════════════════════════\n"
        f"{pe('heart_fire')} <b>{html.escape(OWNER_USERNAME)}</b> {pe('red_heart')}"
    )
    await update.message.reply_text(msg, parse_mode="HTML", reply_markup=kb)


async def drop_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    if not chat or not update.message:
        return

    title = chat.title or chat.full_name or str(chat.id)
    register_chat_session(chat.id, title, chat.type)

    if chat.id < 0:
        is_adm = await is_bot_admin_in_chat(context.bot, chat.id)
        if not is_adm:
            await update.message.reply_text(
                f"{pe('warn_1')} <b>Is group mein drop ke liye mujhe Admin banayein.</b>",
                parse_mode="HTML",
            )
            return

    ok, status_msg = await send_single_drop_locked(context.bot, chat_id=chat.id)
    if not ok:
        await update.message.reply_text(
            f"{pe('warn_2')} <b>{html.escape(status_msg)}</b>",
            parse_mode="HTML",
        )


async def clip_drop_button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query:
        return

    user_id = query.from_user.id if query.from_user else None
    if user_id != ADMIN_CHAT_ID:
        await query.answer(
            text="⚠️ Sirf admin (@RAHU_LKING89) is button ko control kar sakta hai.",
            show_alert=True,
        )
        return

    chat = query.message.chat if query.message else None
    target_id = chat.id if chat else ADMIN_CHAT_ID
    if chat:
        register_chat_session(chat.id, chat.title or chat.full_name or str(chat.id), chat.type)

    ok, status_msg = await send_single_drop_locked(context.bot, chat_id=target_id)
    await query.answer(text=status_msg, show_alert=not ok)


async def status_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or update.effective_user.id != ADMIN_CHAT_ID or not update.message:
        return

    with state_lock:
        groups = [
            f"• <b>{html.escape(info['title'])}</b> (<code>{cid}</code>) — "
            f"{'Active Drop' if cid in active_drops else 'Idle'}"
            for cid, info in registered_chats.items() if cid < 0
        ]
        enabled = auto_drop_enabled

    groups_text = "\n".join(groups) if groups else f"{pe('warn_1')} <i>Koi group abhi registered nahin hai.</i>"

    await update.message.reply_text(
        f"{pe('check_green_2')} <b>LIVE BOT STATUS</b> {pe('bags')}\n"
        f"══════════════════════════\n"
        f"{pe('zap')} <b>IST Time:</b> <code>{html.escape(now_ist_str())}</code>\n"
        f"{pe('fire')} <b>Auto-Drop:</b> <code>{'ON' if enabled else 'OFF'}</code>\n"
        f"{pe('point_down')} <b>Groups:</b>\n{groups_text}\n"
        f"══════════════════════════\n"
        f"{pe('crown')} <b>Owner:</b> <code>{html.escape(OWNER_USERNAME)}</code>",
        parse_mode="HTML",
    )


async def autodrop_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or update.effective_user.id != ADMIN_CHAT_ID or not update.message:
        return
    if not context.args or context.args[0].lower() not in ("on", "off"):
        await update.message.reply_text(
            f"{pe('warn_2')} Use: <code>/autodrop on</code> ya <code>/autodrop off</code>",
            parse_mode="HTML",
        )
        return
    mode = context.args[0].lower() == "on"
    with state_lock:
        auto_drop_enabled = mode
    await update.message.reply_text(
        f"{pe('check_tick')} Auto-Drop <code>{'ON' if mode else 'OFF'}</code> kar diya gaya. {pe('zap')}",
        parse_mode="HTML",
    )


def run_telegram_bot():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    tg_app = Application.builder().token(TOKEN).build()
    tg_app.add_handler(CommandHandler("start", start_cmd))
    tg_app.add_handler(CommandHandler("drop", drop_cmd))
    tg_app.add_handler(CommandHandler("status", status_cmd))
    tg_app.add_handler(CommandHandler("autodrop", autodrop_cmd))
    tg_app.add_handler(CallbackQueryHandler(clip_drop_button_callback, pattern="^clip_drop_group_cc$"))

    tg_app.run_polling(stop_signals=None)


_workers_started = False
_init_lock = threading.Lock()


def start_background_workers():
    global _workers_started
    with _init_lock:
        if not _workers_started:
            threading.Thread(target=drop_lifecycle_worker, daemon=True).start()
            threading.Thread(target=run_telegram_bot, daemon=True).start()
            _workers_started = True


start_background_workers()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    app_flask.run(host="0.0.0.0", port=port)