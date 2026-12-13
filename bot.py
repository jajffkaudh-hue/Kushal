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
DEFAULT_DROP_COUNT = 120        # 100+ CC (default 120 cards per drop)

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

BIN_COUNTRY_PROFILES = [
    ("453201xxxxxx", "United States", "us_1"),
    ("414720xxxxxx", "United States", "us_2"),
    ("541333xxxxxx", "United States", "us_1"),
    ("451416xxxxxx", "Canada", "ca_1"),
    ("512345xxxxxx", "Canada", "ca_2"),
    ("491612xxxxxx", "United Kingdom", "gb_1"),
    ("475129xxxxxx", "United Kingdom", "gb_2"),
    ("534567xxxxxx", "United Kingdom", "gb_3"),
    ("497010xxxxxx", "France", "fr_1"),
    ("513241xxxxxx", "France", "fr_2"),
    ("455678xxxxxx", "France", "fr_3"),
    ("520082xxxxxx", "Germany", "de_1"),
    ("471612xxxxxx", "Germany", "de_2"),
    ("402360xxxxxx", "Italy", "it_1"),
    ("531190xxxxxx", "Italy", "it_2"),
    ("453968xxxxxx", "Japan", "jp_1"),
    ("524272xxxxxx", "Japan", "jp_2"),
    ("457973xxxxxx", "South Korea", "kr_1"),
    ("521023xxxxxx", "South Korea", "kr_2"),
    ("621700xxxxxx", "China", "cn_1"),
    ("622848xxxxxx", "China", "cn_2"),
    ("476374xxxxxx", "Estonia", "ee_1"),
]


def pe(key: str) -> str:
    fallback, eid = PREMIUM_EMOJIS[key]
    return f'<tg-emoji emoji-id="{eid}">{html.escape(fallback)}</tg-emoji>'


def now_ist_str() -> str:
    return datetime.now(IST).strftime("%d %b %Y • %I:%M:%S %p IST")


app_flask = Flask(__name__)

# Har group/chat ke liye separate state:
# registered_chats: {chat_id: {"title": str, "type": str}}
# active_drops: {chat_id: {"message_ids": list[int], "sent_at": float}}
state_lock = threading.Lock()
registered_chats: dict[int, dict] = {
    ADMIN_CHAT_ID: {"title": "Admin DM", "type": "private"}
}
active_drops: dict[int, dict] = {}
auto_drop_enabled = True
drop_count = DEFAULT_DROP_COUNT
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


def generate_luhn_card(bin_pattern: str = "453201xxxxxx") -> str:
    clean = re.sub(r"[^0-9xX]", "", bin_pattern).lower()
    if not clean:
        clean = "453201xxxxxx"

    if len(clean) < 16:
        clean = clean + ("x" * (16 - len(clean)))
    elif len(clean) > 16:
        clean = clean[:16]

    body = ""
    for ch in clean[:-1]:
        body += str(random.randint(0, 9)) if ch == "x" else ch

    return body + str(luhn_check_digit(body))


def build_cc_messages(count: int = DEFAULT_DROP_COUNT, chat_title: str = "Group") -> list[str]:
    timestamp = html.escape(now_ist_str())
    owner_escaped = html.escape(OWNER_USERNAME)
    group_escaped = html.escape(chat_title)
    lines = []

    for idx in range(1, count + 1):
        bin_pat, country, flag_key = random.choice(BIN_COUNTRY_PROFILES)
        cc = generate_luhn_card(bin_pat)
        mm = f"{random.randint(1, 12):02d}"
        yy = str(random.randint(2027, 2031))
        cvv_len = 4 if cc.startswith(("34", "37")) else 3
        cvv = "".join(str(random.randint(0, 9)) for _ in range(cvv_len))
        flag_pe = pe(flag_key)
        lines.append(
            f"{pe('check_tick')} <code>{idx:03d}.</code> {flag_pe} "
            f"<code>{cc}|{mm}|{yy}|{cvv}</code> • <b>{html.escape(country)}</b>"
        )

    chunk_size = 25
    chunks = [lines[i : i + chunk_size] for i in range(0, len(lines), chunk_size)]
    messages = []

    header = (
        f"{pe('gem')} <b>PREMIUM CC DROP • {count}x CARDS</b> {pe('fire')}\n"
        f"{pe('mail')} <b>Group:</b> <b>{group_escaped}</b>\n"
        f"{pe('zap')} <b>Time:</b> <code>{timestamp}</code>\n"
        f"{pe('crown')} <b>Owner:</b> <code>{owner_escaped}</code> {pe('dollar')}\n"
        f"══════════════════════════\n"
    )
    footer = (
        f"\n══════════════════════════\n"
        f"{pe('warn_1')} <i>Auto-deletes in 90s (1.5 min)</i> {pe('hundred')}\n"
        f"{pe('heart_fire')} <b>{owner_escaped}</b> {pe('money_wings')} {pe('red_heart')}"
    )

    total_parts = len(chunks)
    for part_idx, chunk in enumerate(chunks, start=1):
        part_badge = f" {pe('check_green_1')} <code>[{part_idx}/{total_parts}]</code>" if total_parts > 1 else ""
        body_text = "\n".join(chunk)
        if part_idx == 1 and total_parts == 1:
            msg = f"{header}{body_text}{footer}"
        elif part_idx == 1:
            msg = f"{header}{part_badge}\n{body_text}"
        elif part_idx == total_parts:
            msg = f"{pe('sparkles')} <b>Part {part_idx}/{total_parts}</b> {pe('bags')}\n{body_text}{footer}"
        else:
            msg = f"{pe('sparkles')} <b>Part {part_idx}/{total_parts}</b> {pe('dollar_2')}\n{body_text}"
        messages.append(msg)

    return messages


async def get_bot_username(bot: Bot) -> str:
    global bot_username_cache
    if bot_username_cache:
        return bot_username_cache
    me = await bot.get_me()
    bot_username_cache = me.username or ""
    return bot_username_cache


async def build_start_keyboard(bot: Bot) -> InlineKeyboardMarkup:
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
    # Private DM mein check ki zaroorat nahin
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


async def send_drop_for_chat(bot: Bot, chat_id: int, count: int) -> tuple[bool, str]:
    """
    Har chat/group ke liye ek saath sirf ek hi active drop allow karta hai.
    Jab tak us chat ka drop 90s baad delete na ho, tab tak second drop nahin bhejta.
    """
    with state_lock:
        existing = active_drops.get(chat_id)
        if existing is not None:
            rem = max(0, int(DELETE_AFTER_SEC - (time.time() - existing["sent_at"])))
            return (
                False,
                f"⚠️ Is chat mein pehla drop abhi active hai ({rem}s baad delete hoga). Delete hone ke baad hi naya drop hoga.",
            )
        chat_title = registered_chats.get(chat_id, {}).get("title", str(chat_id))

    messages = build_cc_messages(count=count, chat_title=chat_title)
    kb = await build_start_keyboard(bot)
    sent_ids: list[int] = []

    for i, msg_html in enumerate(messages):
        reply_kb = kb if i == len(messages) - 1 else None
        sent_msg = await bot.send_message(
            chat_id=chat_id,
            text=msg_html,
            parse_mode="HTML",
            reply_markup=reply_kb,
        )
        sent_ids.append(sent_msg.message_id)

    with state_lock:
        if active_drops.get(chat_id) is None:
            active_drops[chat_id] = {
                "message_ids": sent_ids,
                "sent_at": time.time(),
            }
            return True, f"✅ {count}x CC drop bhej diya gaya (90s baad auto-delete)."
        return False, "⚠️ Is chat ka drop session pehle se active hai."


async def delete_chat_drop_messages(bot: Bot, chat_id: int, msg_ids: list[int]) -> bool:
    all_done = True
    for mid in msg_ids:
        try:
            await bot.delete_message(chat_id=chat_id, message_id=mid)
        except TelegramError:
            pass
        except Exception:
            all_done = False
    return all_done


@app_flask.route("/")
def home():
    with state_lock:
        groups = [cid for cid in registered_chats if cid < 0]
        active_list = list(active_drops.keys())
        enabled = auto_drop_enabled
        cnt = drop_count
    return {
        "status": "ok",
        "bot": "running",
        "owner": OWNER_USERNAME,
        "time_ist": now_ist_str(),
        "auto_drop_enabled": enabled,
        "drop_count": cnt,
        "registered_groups": groups,
        "active_drop_chats": active_list,
    }, 200


@app_flask.route("/health")
def health():
    return "OK", 200


def drop_lifecycle_worker():
    """
    - Har registered group/chat ke liye active drop ko 90s baad delete karta hai.
    - Jab tak kisi chat ka drop delete na ho, tab tak wahan second drop nahin bhejta.
    - Sirf un groups mein drop bhejta hai jahan bot admin hai.
    """
    sync_bot = Bot(token=TOKEN, request=HTTPXRequest(connection_pool_size=12))

    while True:
        try:
            now = time.time()

            with state_lock:
                enabled = auto_drop_enabled
                cnt = drop_count
                # Active drops jinke 90s poore ho chuke hain
                expired_items = [
                    (cid, dict(info))
                    for cid, info in active_drops.items()
                    if (now - info["sent_at"]) >= DELETE_AFTER_SEC
                ]
                # Groups jinmein abhi koi active drop nahin hai
                candidate_chats = [
                    cid for cid in registered_chats.keys()
                    if cid not in active_drops
                ]

            # 1. Expired drops delete karein aur unka session lock release karein
            for cid, info in expired_items:
                msg_ids = list(info.get("message_ids") or [])
                deleted_ok = asyncio.run(delete_chat_drop_messages(sync_bot, cid, msg_ids))
                if deleted_ok:
                    with state_lock:
                        curr = active_drops.get(cid)
                        if curr is not None and curr["sent_at"] == info["sent_at"]:
                            active_drops.pop(cid, None)

            # 2. Jin chats/groups mein koi active drop nahin hai, wahan drop bhejein
            if enabled:
                for cid in candidate_chats:
                    try:
                        async def _run_for_chat(target_id=cid, drop_cnt=cnt):
                            if target_id < 0:
                                is_adm = await is_bot_admin_in_chat(sync_bot, target_id)
                                if not is_adm:
                                    return None
                            with state_lock:
                                if target_id in active_drops:
                                    return None
                                c_title = registered_chats.get(target_id, {}).get("title", str(target_id))

                            msgs = build_cc_messages(count=drop_cnt, chat_title=c_title)
                            kb = await build_start_keyboard(sync_bot)
                            ids = []
                            for idx, m_html in enumerate(msgs):
                                r_kb = kb if idx == len(msgs) - 1 else None
                                s_msg = await sync_bot.send_message(
                                    chat_id=target_id,
                                    text=m_html,
                                    parse_mode="HTML",
                                    reply_markup=r_kb,
                                )
                                ids.append(s_msg.message_id)
                            return ids

                        sent_ids = asyncio.run(_run_for_chat())
                        if sent_ids:
                            with state_lock:
                                if cid not in active_drops:
                                    active_drops[cid] = {
                                        "message_ids": sent_ids,
                                        "sent_at": time.time(),
                                    }
                    except Exception:
                        pass

        except Exception:
            pass

        time.sleep(DROP_INTERVAL_SEC)


async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    if not chat:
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
        has_active = chat.id in active_drops
        enabled = auto_drop_enabled
        cnt = drop_count

    lock_state = (
        f"{pe('warn_2')} <code>LOCKED (Active Session)</code>"
        if has_active
        else f"{pe('green_circle')} <code>FREE</code>"
    )
    auto_state = (
        f"{pe('check_green_1')} <code>ON</code>"
        if enabled
        else f"{pe('warn_1')} <code>OFF</code>"
    )

    kb = await build_start_keyboard(context.bot)
    msg = (
        f"{pe('sparkles')} <b>PREMIUM CC DROP BOT</b> {pe('sparkles')}\n"
        f"══════════════════════════\n"
        f"{pe('crown')} <b>Owner:</b> <code>{html.escape(OWNER_USERNAME)}</code> {pe('money_wings')}\n"
        f"{pe('zap')} <b>IST Time:</b> <code>{html.escape(now_ist_str())}</code>\n"
        f"{pe('mail')} <b>Chat / Group:</b> <b>{html.escape(title)}</b> (<code>{chat.id}</code>)\n"
        f"{pe('dollar')} <b>Cards Per Drop:</b> <code>{cnt}</code> {pe('hundred')}\n"
        f"{pe('fire')} <b>Auto-Drop:</b> {auto_state}\n"
        f"{pe('check_box')} <b>Session Lock:</b> {lock_state}\n"
        f"══════════════════════════\n"
        f"<b>Commands</b> {pe('point_down')}\n"
        f"{pe('check_tick')} <code>/start</code> — Group/Chat session register &amp; menu\n"
        f"{pe('check_tick')} <code>/drop</code> — Is chat/group mein instant drop (1 session lock)\n"
        f"{pe('check_tick')} <code>/setcount &lt;100-500&gt;</code> — Admin: CC count badlein\n"
        f"{pe('check_tick')} <code>/autodrop on|off</code> — Admin: Auto-drop start/stop\n"
        f"{pe('check_tick')} <code>/status</code> — Admin: Live status dekhein\n"
        f"══════════════════════════\n"
        f"{pe('heart_fire')} <b>{html.escape(OWNER_USERNAME)}</b> {pe('bags')} {pe('red_heart')}"
    )
    await update.message.reply_text(msg, parse_mode="HTML", reply_markup=kb)


async def drop_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    if not chat:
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

    with state_lock:
        cnt = drop_count

    ok, status_msg = await send_drop_for_chat(context.bot, chat_id=chat.id, count=cnt)
    if not ok:
        await update.message.reply_text(f"{pe('warn_2')} <b>{html.escape(status_msg)}</b>", parse_mode="HTML")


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

    with state_lock:
        cnt = drop_count

    ok, status_msg = await send_drop_for_chat(context.bot, chat_id=target_id, count=cnt)
    await query.answer(text=status_msg, show_alert=not ok)


async def status_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or update.effective_user.id != ADMIN_CHAT_ID:
        return

    with state_lock:
        groups = [
            f"• <b>{html.escape(info['title'])}</b> (<code>{cid}</code>) — "
            f"{'Active Drop' if cid in active_drops else 'Idle'}"
            for cid, info in registered_chats.items() if cid < 0
        ]
        enabled = auto_drop_enabled
        cnt = drop_count

    groups_text = "\n".join(groups) if groups else f"{pe('warn_1')} <i>Koi group abhi registered nahin hai.</i>"

    await update.message.reply_text(
        f"{pe('check_green_2')} <b>LIVE BOT STATUS</b> {pe('bags')}\n"
        f"══════════════════════════\n"
        f"{pe('zap')} <b>IST Time:</b> <code>{html.escape(now_ist_str())}</code>\n"
        f"{pe('fire')} <b>Auto-Drop:</b> <code>{'ON' if enabled else 'OFF'}</code>\n"
        f"{pe('dollar_2')} <b>CC Count:</b> <code>{cnt}</code> {pe('hundred')}\n"
        f"{pe('point_down')} <b>Active Groups:</b>\n{groups_text}\n"
        f"══════════════════════════\n"
        f"{pe('crown')} <b>Owner:</b> <code>{html.escape(OWNER_USERNAME)}</code>",
        parse_mode="HTML",
    )


async def setcount_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or update.effective_user.id != ADMIN_CHAT_ID:
        return
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text(
            f"{pe('warn_1')} Use: <code>/setcount 150</code> (100 se 500 ke beech)",
            parse_mode="HTML",
        )
        return
    val = max(100, min(500, int(context.args[0])))
    with state_lock:
        drop_count = val
    await update.message.reply_text(
        f"{pe('check_green_3')} Har drop mein CC count <code>{val}</code> kar diya gaya. {pe('hundred')} {pe('money_wings')}",
        parse_mode="HTML",
    )


async def autodrop_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or update.effective_user.id != ADMIN_CHAT_ID:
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
    tg_app.add_handler(CommandHandler("setcount", setcount_cmd))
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
