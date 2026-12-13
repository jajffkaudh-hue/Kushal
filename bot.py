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
OWNER_USERNAME = "@RAHU_LKING89"

IST = timezone(timedelta(hours=5, minutes=30))

DROP_INTERVAL_SEC = 60          # Har 1 minute mein drop check
DELETE_AFTER_SEC = 90           # 1.5 minute (90 sec) baad delete
DEFAULT_DROP_COUNT = 120        # 100+ CC (default 120 cards per drop)

# Custom Telegram Premium Emoji IDs (Aapki di gayi saari IDs)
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

# Real BIN -> (pattern, country_name, emoji_key)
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

state_lock = threading.Lock()
active_drop = None          # {"chat_id": int, "message_id": int, "sent_at": float}
target_chat_id = ADMIN_CHAT_ID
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


def build_cc_messages(count: int = DEFAULT_DROP_COUNT) -> list[str]:
    """
    100+ CC ko clean styled blocks mein split karke return karta hai
    taaki Telegram message length limit (4096 chars) cross na ho aur har card ke
    saath real country + flag + premium emoji aaye.
    """
    timestamp = html.escape(now_ist_str())
    owner_escaped = html.escape(OWNER_USERNAME)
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


async def send_drop_locked(bot: Bot, chat_id: int, count: int) -> tuple[bool, str]:
    """
    Jab tak active_drop delete na ho, tab tak naya drop nahin bhejta.
    """
    global active_drop
    with state_lock:
        if active_drop is not None:
            rem = max(0, int(DELETE_AFTER_SEC - (time.time() - active_drop["sent_at"])))
            return (
                False,
                f"⚠️ Pehla drop abhi active hai ({rem}s baad delete hoga). Delete hone ke baad naya drop aayega.",
            )

    messages = build_cc_messages(count=count)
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
        if active_drop is None:
            active_drop = {
                "chat_id": chat_id,
                "message_ids": sent_ids,
                "sent_at": time.time(),
            }
            return True, f"✅ {count}x CC drop bhej diya gaya (90s baad auto-delete)."
        return False, "⚠️ Drop lock already active hai."


async def delete_active_drop_messages(bot: Bot, drop_record: dict) -> bool:
    chat_id = drop_record["chat_id"]
    msg_ids = drop_record.get("message_ids") or (
        [drop_record["message_id"]] if "message_id" in drop_record else []
    )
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
        has_active = active_drop is not None
        enabled = auto_drop_enabled
        chat = target_chat_id
        cnt = drop_count
    return {
        "status": "ok",
        "bot": "running",
        "owner": OWNER_USERNAME,
        "time_ist": now_ist_str(),
        "auto_drop_enabled": enabled,
        "drop_count": cnt,
        "active_drop_pending_delete": has_active,
        "target_chat_id": chat,
        "premium_emojis_count": len(PREMIUM_EMOJIS),
    }, 200


@app_flask.route("/health")
def health():
    return "OK", 200


def drop_lifecycle_worker():
    """
    - Har 60s check karta hai.
    - Agar koi purana drop active hai, toh naya drop NAHIN bhejta.
    - Jab drop 90s purana ho jata hai, toh usko delete karta hai aur lock clear karta hai.
    """
    global active_drop
    sync_bot = Bot(token=TOKEN, request=HTTPXRequest(connection_pool_size=8))

    while True:
        try:
            now = time.time()
            to_delete = None
            should_send = False
            send_chat = None
            send_cnt = DEFAULT_DROP_COUNT

            with state_lock:
                if active_drop is not None:
                    elapsed = now - active_drop["sent_at"]
                    if elapsed >= DELETE_AFTER_SEC:
                        to_delete = {
                            "chat_id": active_drop["chat_id"],
                            "message_ids": list(active_drop.get("message_ids") or []),
                            "sent_at": active_drop["sent_at"],
                        }
                elif auto_drop_enabled:
                    should_send = True
                    send_chat = target_chat_id
                    send_cnt = drop_count

            if to_delete is not None:
                deleted_ok = asyncio.run(delete_active_drop_messages(sync_bot, to_delete))
                if deleted_ok:
                    with state_lock:
                        if active_drop is not None and active_drop["sent_at"] == to_delete["sent_at"]:
                            active_drop = None

            if should_send and send_chat is not None:
                try:
                    async def _auto_send():
                        kb = await build_start_keyboard(sync_bot)
                        msgs = build_cc_messages(count=send_cnt)
                        ids = []
                        for idx, m_html in enumerate(msgs):
                            r_kb = kb if idx == len(msgs) - 1 else None
                            s_msg = await sync_bot.send_message(
                                chat_id=send_chat,
                                text=m_html,
                                parse_mode="HTML",
                                reply_markup=r_kb,
                            )
                            ids.append(s_msg.message_id)
                        return ids

                    sent_ids = asyncio.run(_auto_send())
                    with state_lock:
                        if active_drop is None:
                            active_drop = {
                                "chat_id": send_chat,
                                "message_ids": sent_ids,
                                "sent_at": time.time(),
                            }
                except Exception:
                    pass

        except Exception:
            pass

        time.sleep(DROP_INTERVAL_SEC)


async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with state_lock:
        has_active = active_drop is not None
        enabled = auto_drop_enabled
        chat = target_chat_id
        cnt = drop_count

    lock_state = (
        f"{pe('warn_2')} <code>LOCKED (Waiting 90s delete)</code>"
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
        f"{pe('mail')} <b>Target Chat:</b> <code>{chat}</code>\n"
        f"{pe('dollar')} <b>Cards Per Drop:</b> <code>{cnt}</code> {pe('hundred')}\n"
        f"{pe('fire')} <b>Auto-Drop:</b> {auto_state}\n"
        f"{pe('check_box')} <b>Drop Lock:</b> {lock_state}\n"
        f"══════════════════════════\n"
        f"<b>Admin Controls</b> {pe('point_down')}\n"
        f"{pe('check_tick')} <code>/setcount &lt;100-500&gt;</code> — CC count badlein\n"
        f"{pe('check_tick')} <code>/setchat &lt;chat_id&gt;</code> — Target group/channel set karein\n"
        f"{pe('check_tick')} <code>/autodrop on|off</code> — Auto-drop start/stop karein\n"
        f"{pe('check_tick')} <code>/status</code> — Live lock &amp; timer status dekhein\n"
        f"══════════════════════════\n"
        f"{pe('heart_fire')} <b>{html.escape(OWNER_USERNAME)}</b> {pe('bags')} {pe('red_heart')}"
    )
    await update.message.reply_text(msg, parse_mode="HTML", reply_markup=kb)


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

    with state_lock:
        chat = target_chat_id
        cnt = drop_count

    ok, status_msg = await send_drop_locked(context.bot, chat_id=chat, count=cnt)
    await query.answer(text=status_msg, show_alert=not ok)


async def status_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.id != ADMIN_CHAT_ID:
        return
    with state_lock:
        has_active = active_drop is not None
        rem = (
            max(0, int(DELETE_AFTER_SEC - (time.time() - active_drop["sent_at"])))
            if has_active
            else 0
        )
        enabled = auto_drop_enabled
        chat = target_chat_id
        cnt = drop_count

    await update.message.reply_text(
        f"{pe('check_green_2')} <b>LIVE BOT STATUS</b> {pe('bags')}\n"
        f"══════════════════════════\n"
        f"{pe('zap')} <b>IST Time:</b> <code>{html.escape(now_ist_str())}</code>\n"
        f"{pe('fire')} <b>Auto-Drop:</b> <code>{'ON' if enabled else 'OFF'}</code>\n"
        f"{pe('mail')} <b>Target Chat:</b> <code>{chat}</code>\n"
        f"{pe('dollar_2')} <b>CC Count:</b> <code>{cnt}</code> {pe('hundred')}\n"
        f"{pe('black_heart')} <b>Active Drop:</b> <code>{'Yes' if has_active else 'No'}</code>\n"
        f"{pe('point_up')} <b>Auto-Delete In:</b> <code>{rem}s</code>\n"
        f"══════════════════════════\n"
        f"{pe('crown')} <b>Owner:</b> <code>{html.escape(OWNER_USERNAME)}</code>",
        parse_mode="HTML",
    )


async def setcount_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global drop_count
    if update.effective_chat.id != ADMIN_CHAT_ID:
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


async def setchat_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global target_chat_id
    if update.effective_chat.id != ADMIN_CHAT_ID:
        return
    if not context.args:
        await update.message.reply_text(
            f"{pe('warn_2')} Use: <code>/setchat -1001234567890</code>",
            parse_mode="HTML",
        )
        return
    try:
        new_id = int(context.args[0])
        with state_lock:
            target_chat_id = new_id
        await update.message.reply_text(
            f"{pe('check_green_1')} Target chat set to <code>{new_id}</code> {pe('check_tick')}",
            parse_mode="HTML",
        )
    except ValueError:
        await update.message.reply_text(
            f"{pe('warn_1')} Valid numeric chat ID dalein.",
            parse_mode="HTML",
        )


async def autodrop_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_drop_enabled
    if update.effective_chat.id != ADMIN_CHAT_ID:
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
    tg_app.add_handler(CommandHandler("status", status_cmd))
    tg_app.add_handler(CommandHandler("setcount", setcount_cmd))
    tg_app.add_handler(CommandHandler("setchat", setchat_cmd))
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