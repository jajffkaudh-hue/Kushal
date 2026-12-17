/+import asyncio
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import html
import json
import logging
import os
import random
import re
import threading
import time
import urllib.parse
import urllib.request
from telegram import (
    BotCommand,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputMediaPhoto,
    Update,
)
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

BOT_TOKEN = (
    os.getenv("BOT_TOKEN")
    or "9092954772:AAFpq9_MDc5hDzcNCQOXkg12e7vPEJX5_dw"
).strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "5300458939"))
PORT = int(os.getenv("PORT", "10000"))

RENDER_EXTERNAL_URL = (os.getenv("RENDER_EXTERNAL_URL") or "").strip().rstrip("/")
KEEP_ALIVE_INTERVAL = int(os.getenv("KEEP_ALIVE_INTERVAL", "240"))

UPI_ID = (os.getenv("UPI_ID") or "").strip()
UPI_NAME = (os.getenv("UPI_NAME") or "Kushal Store").strip()
DEFAULT_QR_URL = (os.getenv("QR_CODE_URL") or "").strip()

# 4 minutes auto-delete timer (in seconds)
AUTO_DELETE_SECONDS = 240

STATE_FILE = "bot_state.json"

RAW_BASE = "https://raw.githubusercontent.com/jajffkaudh-hue/Kushal96/main/Video"

PHOTO_FILES = [
    "IMG_20261121_204600_168.jpg",
    "IMG_20261121_204603_721.jpg",
    "IMG_20261121_204849_819.jpg",
    "IMG_20261121_204859_639.jpg",
    "IMG_20261121_204931_068.jpg",
    "IMG_20261121_205105_911.jpg",
    "IMG_20261121_205405_922.jpg",
    "IMG_20261121_205428_884.jpg",
    "IMG_20261121_205434_054.jpg",
    "IMG_20261121_205435_772.jpg",
]

PRICES = [150, 180, 199, 249, 299]

BUTTON_STYLES = {
    "primary": "Blue (Primary)",
    "success": "Green (Success)",
    "danger": "Red (Danger)",
    "default": "Default",
}

# Telegram Premium Custom Emoji IDs (19 IDs)
PREMIUM_EMOJI_IDS = [
    "6271791595314483981",  # 0: sparkle / welcome
    "6269129909591873567",  # 1: user
    "6269089154647200653",  # 2: username / globe
    "6271496672795168606",  # 3: chat id / tag
    "6073375582391899017",  # 4: admin / tools
    "6140740125795027085",  # 5: box / pack
    "4956436416142771580",  # 6: text / note
    "4956436416142771580",  # 7: price / money
    "4958928536556536627",  # 8: qr / payment
    "4956722293460960020",  # 9: order / receipt
    "4956720180337050608",  # 10: bank / upi
    "4956250031741993892",  # 11: check / alert
    "4958534696645428119",  # 12: complain / megaphone
    "4956420859771225351",  # 13: guide / book
    "4958714479681471536",  # 14: timer / auto-delete
    "4956601110958703616",  # 15: color / palette
    "4958617898751886363",  # 16: button / star
    "4956222745814762495",  # 17: fire / hot
    "6120898777046847624",  # 18: crown / vip
]

DEFAULT_PREMIUM_EMOJIS = {
    "sparkle": PREMIUM_EMOJI_IDS[0],
    "user": PREMIUM_EMOJI_IDS[1],
    "globe": PREMIUM_EMOJI_IDS[2],
    "id": PREMIUM_EMOJI_IDS[3],
    "admin": PREMIUM_EMOJI_IDS[4],
    "box": PREMIUM_EMOJI_IDS[5],
    "note": PREMIUM_EMOJI_IDS[6],
    "money": PREMIUM_EMOJI_IDS[7],
    "qr": PREMIUM_EMOJI_IDS[8],
    "order": PREMIUM_EMOJI_IDS[9],
    "bank": PREMIUM_EMOJI_IDS[10],
    "check": PREMIUM_EMOJI_IDS[11],
    "complain": PREMIUM_EMOJI_IDS[12],
    "guide": PREMIUM_EMOJI_IDS[13],
    "timer": PREMIUM_EMOJI_IDS[14],
    "color": PREMIUM_EMOJI_IDS[15],
    "star": PREMIUM_EMOJI_IDS[16],
    "fire": PREMIUM_EMOJI_IDS[17],
    "crown": PREMIUM_EMOJI_IDS[18],
}

DEFAULT_SLOTS = [
    {
        "num_label": "1st",
        "badge": "",
        "style": "primary",
        "button_name": "Black Pack",
        "text": "Special drop. Tap payment below to scan QR & confirm.",
        "price": 150,
        "qr": "",
        "media_type": "",
        "media_value": "",
    },
    {
        "num_label": "2nd",
        "badge": "",
        "style": "danger",
        "button_name": "Orange Pack",
        "text": "Instant drop. Scan QR code after clicking payment.",
        "price": 180,
        "qr": "",
        "media_type": "",
        "media_value": "",
    },
    {
        "num_label": "3rd",
        "badge": "",
        "style": "success",
        "button_name": "Green Pack",
        "text": "Premium pack. Complete QR payment & check status.",
        "price": 199,
        "qr": "",
        "media_type": "",
        "media_value": "",
    },
    {
        "num_label": "4th",
        "badge": "",
        "style": "primary",
        "button_name": "Blue Pack",
        "text": "Featured drop. Fast admin verification available.",
        "price": 249,
        "qr": "",
        "media_type": "",
        "media_value": "",
    },
    {
        "num_label": "5th",
        "badge": "",
        "style": "danger",
        "button_name": "Yellow/Purple Pack",
        "text": "Combo drop. Tap payment to get QR code.",
        "price": 299,
        "qr": "",
        "media_type": "",
        "media_value": "",
    },
]

DEFAULT_HOW_TO_USE = (
    "<b>HOW TO USE THIS BOT</b>\n\n"
    "1. Neeche diye gaye buttons mein se apna option chunein.\n"
    "2. Photos/Video aur details check karke <b>Payment</b> button par click karein.\n"
    "3. QR code scan karke payment karein aur <b>Check Payment</b> dabayein.\n"
    "4. Koi problem aaye toh neeche <b>Complain</b> button se admin ko message bhejein.\n\n"
    "<i>Note: Photos aur pack messages 4 minute baad auto-delete ho jaate hain.</i>"
)

DEFAULT_STATE = {
    "admin_chat_id": ADMIN_ID,
    "welcome_text": (
        "{em_sparkle} <b>WELCOME, {mention}!</b> {em_crown}\n\n"
        "{em_user} <b>User:</b> {mention}\n"
        "{em_globe} <b>Username:</b> {username}\n"
        "{em_id} <b>Chat ID:</b> <code>{chat_id}</code>\n\n"
        "{em_star} Neeche diye gaye buttons mein se kisi par click karein:"
    ),
    "how_to_use_text": DEFAULT_HOW_TO_USE,
    "global_qr": "",
    "premium_emojis": DEFAULT_PREMIUM_EMOJIS,
    "slots": DEFAULT_SLOTS,
}


def format_premium_emoji(emoji_id: str, fallback: str) -> str:
    eid = (emoji_id or "").strip()
    if eid.isdigit():
        return f'<tg-emoji emoji-id="{eid}">{html.escape(fallback)}</tg-emoji>'
    return fallback


def strip_tg_emojis(text: str) -> str:
    return re.sub(r"<tg-emoji\b[^>]*>(.*?)</tg-emoji>", r"\1", text, flags=re.DOTALL)


def get_emoji_pack(state: dict, plain_fallback: bool = False) -> dict[str, str]:
    pe = state.get("premium_emojis") if isinstance(state, dict) else {}
    pe = pe if isinstance(pe, dict) else {}
    fallbacks = {
        "sparkle": "✨",
        "user": "👤",
        "globe": "🌐",
        "id": "🆔",
        "admin": "🛠️",
        "box": "📦",
        "note": "📝",
        "money": "💰",
        "qr": "📲",
        "order": "🧾",
        "bank": "🏦",
        "check": "✅",
        "complain": "📢",
        "guide": "📖",
        "timer": "⏳",
        "color": "🎨",
        "star": "⭐",
        "fire": "🔥",
        "crown": "👑",
    }
    if plain_fallback:
        return fallbacks
    return {
        key: format_premium_emoji(pe.get(key, DEFAULT_PREMIUM_EMOJIS[key]), fb)
        for key, fb in fallbacks.items()
    }


def get_target_admin_chat_id(state: dict) -> int:
    raw_cid = state.get("admin_chat_id")
    try:
        val = int(raw_cid)
        if val != 0:
            return val
    except Exception:
        pass
    return ADMIN_ID


def is_authorized_admin(user_id: int, state: dict) -> bool:
    if user_id == ADMIN_ID and ADMIN_ID != 0:
        return True
    target_cid = get_target_admin_chat_id(state)
    if user_id == target_cid and target_cid != 0:
        return True
    return False


def load_state() -> dict:
    if not os.path.exists(STATE_FILE):
        return json.loads(json.dumps(DEFAULT_STATE))
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
        out = json.loads(json.dumps(DEFAULT_STATE))
        if isinstance(raw, dict):
            try:
                cid = int(raw.get("admin_chat_id"))
                if cid != 0:
                    out["admin_chat_id"] = cid
            except Exception:
                pass
            if isinstance(raw.get("welcome_text"), str) and raw["welcome_text"].strip():
                out["welcome_text"] = raw["welcome_text"]
            if isinstance(raw.get("how_to_use_text"), str) and raw["how_to_use_text"].strip():
                out["how_to_use_text"] = raw["how_to_use_text"]
            if isinstance(raw.get("global_qr"), str):
                out["global_qr"] = raw["global_qr"]
            pe = raw.get("premium_emojis")
            if isinstance(pe, dict):
                for k, v in pe.items():
                    if isinstance(v, str) and v.strip().isdigit():
                        out["premium_emojis"][k] = v.strip()
            slots = raw.get("slots")
            if isinstance(slots, list) and len(slots) == 5:
                for idx in range(5):
                    if isinstance(slots[idx], dict):
                        out["slots"][idx].update(slots[idx])
        return out
    except Exception as e:
        logger.warning(f"State load fallback: {e}")
        return json.loads(json.dumps(DEFAULT_STATE))


def save_state(state: dict) -> None:
    try:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.warning(f"State save failed: {e}")


async def safe_reply_text(
    message,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
    disable_web_page_preview: bool = False,
):
    try:
        return await message.reply_text(
            text=text,
            parse_mode="HTML",
            reply_markup=reply_markup,
            disable_web_page_preview=disable_web_page_preview,
        )
    except Exception as exc:
        logger.warning(f"HTML reply fallback triggered: {exc}")
        cleaned = strip_tg_emojis(text)
        return await message.reply_text(
            text=cleaned,
            parse_mode="HTML",
            reply_markup=reply_markup,
            disable_web_page_preview=disable_web_page_preview,
        )


async def _delete_messages_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    job_data = context.job.data if context.job else None
    if not isinstance(job_data, dict):
        return
    chat_id = job_data.get("chat_id")
    msg_ids = job_data.get("message_ids") or []
    if not chat_id or not msg_ids:
        return
    for mid in msg_ids:
        try:
            await context.bot.delete_message(chat_id=chat_id, message_id=mid)
        except Exception:
            pass


async def _async_sleep_delete(
    bot, chat_id: int, msg_ids: list[int], delay: int = AUTO_DELETE_SECONDS
) -> None:
    await asyncio.sleep(delay)
    for mid in msg_ids:
        try:
            await bot.delete_message(chat_id=chat_id, message_id=mid)
        except Exception:
            pass


def schedule_auto_delete(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    message_ids: list[int],
    delay: int = AUTO_DELETE_SECONDS,
) -> None:
    valid_ids = [m for m in message_ids if isinstance(m, int) and m > 0]
    if not valid_ids:
        return
    if context.job_queue is not None:
        context.job_queue.run_once(
            _delete_messages_job,
            when=delay,
            data={"chat_id": chat_id, "message_ids": valid_ids},
        )
    else:
        asyncio.create_task(
            _async_sleep_delete(context.bot, chat_id, valid_ids, delay)
        )


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path in ("/", "/health"):
            body = b'{"status":"ok","bot":"24x7-active"}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format: str, *args) -> None:
        return


def _self_ping_loop(base_url: str, interval: int) -> None:
    url = f"{base_url}/health"
    while True:
        try:
            with urllib.request.urlopen(url, timeout=10) as resp:
                logger.debug(f"Keep-alive ping: {resp.status}")
        except Exception as e:
            logger.debug(f"Keep-alive skipped: {e}")
        threading.Event().wait(max(60, interval))


def start_24x7_server(port: int) -> None:
    server = ThreadingHTTPServer(("0.0.0.0", port), HealthHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    logger.info(f"24/7 HTTP server running on port {port}...")
    if RENDER_EXTERNAL_URL:
        threading.Thread(
            target=_self_ping_loop,
            args=(RENDER_EXTERNAL_URL, KEEP_ALIVE_INTERVAL),
            daemon=True,
        ).start()


def make_styled_button(
    text: str,
    callback_data: str,
    style: str | None = None,
    custom_emoji_id: str | None = None,
) -> InlineKeyboardButton:
    clean_text = text.strip()
    kwargs: dict = {}
    if style in ("primary", "success", "danger"):
        kwargs["style"] = style
    eid = str(custom_emoji_id).strip() if custom_emoji_id is not None else ""
    if eid.isdigit():
        kwargs["icon_custom_emoji_id"] = eid
    if kwargs:
        try:
            return InlineKeyboardButton(
                text=clean_text,
                callback_data=callback_data,
                api_kwargs=kwargs,
            )
        except Exception:
            pass
    return InlineKeyboardButton(text=clean_text, callback_data=callback_data)


def build_five_numbered_buttons(state: dict) -> InlineKeyboardMarkup:
    slots = state.get("slots") or DEFAULT_SLOTS
    pe = state.get("premium_emojis") or DEFAULT_PREMIUM_EMOJIS
    rows = []
    for idx, slot in enumerate(slots):
        b_name = str(slot.get("button_name") or f"Pack {idx + 1}").strip()
        rows.append(
            [
                make_styled_button(
                    text=b_name,
                    callback_data=f"slot_pick:{idx}",
                    style=slot.get("style"),
                    custom_emoji_id=PREMIUM_EMOJI_IDS[idx % len(PREMIUM_EMOJI_IDS)],
                )
            ]
        )

    rows.append(
        [
            make_styled_button(
                text="Complain",
                callback_data="user_complain",
                style="danger",
                custom_emoji_id=pe.get("complain"),
            ),
            make_styled_button(
                text="Guide",
                callback_data="how_to_use",
                style="primary",
                custom_emoji_id=pe.get("guide"),
            ),
        ]
    )
    return InlineKeyboardMarkup(rows)


def build_single_payment_button(
    slot_idx: int,
    price: int,
    style: str | None = "success",
    state: dict | None = None,
) -> InlineKeyboardMarkup:
    pe = (state or {}).get("premium_emojis") or DEFAULT_PREMIUM_EMOJIS
    return InlineKeyboardMarkup(
        [
            [
                make_styled_button(
                    text=f"Payment ₹{price}",
                    callback_data=f"pay_slot:{slot_idx}",
                    style=style if style in ("primary", "success", "danger") else "success",
                    custom_emoji_id=pe.get("money"),
                )
            ],
            [
                make_styled_button(
                    text="Back",
                    callback_data="go_back",
                    style="danger",
                    custom_emoji_id=pe.get("sparkle"),
                ),
            ],
        ]
    )


def build_qr_back_check_keyboard(
    order_id: str, state: dict | None = None
) -> InlineKeyboardMarkup:
    pe = (state or {}).get("premium_emojis") or DEFAULT_PREMIUM_EMOJIS
    return InlineKeyboardMarkup(
        [
            [
                make_styled_button(
                    text="Back",
                    callback_data="go_back",
                    style="danger",
                    custom_emoji_id=pe.get("sparkle"),
                ),
                make_styled_button(
                    text="Check Payment",
                    callback_data=f"check_pay:{order_id}",
                    style="success",
                    custom_emoji_id=pe.get("check"),
                ),
            ]
        ]
    )


def get_qr_media(state: dict, slot: dict, amount: int, order_id: str) -> str:
    custom_qr = (slot.get("qr") or state.get("global_qr") or DEFAULT_QR_URL or "").strip()
    if custom_qr:
        return custom_qr
    if UPI_ID:
        upi_uri = (
            f"upi://pay?pa={urllib.parse.quote(UPI_ID)}"
            f"&pn={urllib.parse.quote(UPI_NAME)}"
            f"&am={amount}&cu=INR&tn={urllib.parse.quote(order_id)}"
        )
        return (
            "https://api.qrserver.com/v1/create-qr-code/?size=400x400&data="
            + urllib.parse.quote(upi_uri)
        )
    payload = f"ORDER:{order_id}|AMOUNT:INR {amount}"
    return (
        "https://api.qrserver.com/v1/create-qr-code/?size=400x400&data="
        + urllib.parse.quote(payload)
    )


async def send_three_random_photos_group(
    target_message, caption_for_group: str = ""
) -> list[int]:
    chosen = random.sample(PHOTO_FILES, k=min(3, len(PHOTO_FILES)))
    urls = [f"{RAW_BASE}/{fname}" for fname in chosen]
    sent_ids: list[int] = []
    media = []
    for i, u in enumerate(urls):
        if i == len(urls) - 1 and caption_for_group:
            media.append(
                InputMediaPhoto(media=u, caption=caption_for_group, parse_mode="HTML")
            )
        else:
            media.append(InputMediaPhoto(media=u))
    try:
        msgs = await target_message.reply_media_group(media=media)
        sent_ids.extend([m.message_id for m in msgs if m and m.message_id])
    except Exception as e:
        logger.warning(f"3x media group send fallback: {e}")
        for u in urls:
            try:
                m = await target_message.reply_photo(photo=u)
                if m and m.message_id:
                    sent_ids.append(m.message_id)
            except Exception:
                pass
    return sent_ids


async def send_slot_custom_or_default_media(
    target_message, slot: dict, em: dict[str, str]
) -> list[int]:
    m_type = (slot.get("media_type") or "").strip().lower()
    m_val = (slot.get("media_value") or "").strip()
    if m_type == "video" and m_val:
        try:
            msg = await target_message.reply_video(
                video=m_val,
                caption=f"{em['fire']} <b>Product Video</b> {em['crown']}",
                parse_mode="HTML",
            )
            return [msg.message_id] if msg and msg.message_id else []
        except Exception as e:
            logger.warning(f"Custom video send fallback: {e}")
    elif m_type == "photo" and m_val:
        try:
            msg = await target_message.reply_photo(
                photo=m_val,
                caption=f"{em['star']} <b>Product Photo</b> {em['crown']}",
                parse_mode="HTML",
            )
            return [msg.message_id] if msg and msg.message_id else []
        except Exception as e:
            logger.warning(f"Custom photo send fallback: {e}")

    return await send_three_random_photos_group(target_message)


async def send_start_screen(
    target_message, user, chat_id: int, context: ContextTypes.DEFAULT_TYPE | None = None
) -> None:
    state = load_state()
    em = get_emoji_pack(state)

    safe_name = html.escape(user.first_name or "User")
    mention = f'<a href="tg://user?id={user.id}">{safe_name}</a>'
    username = f"@{html.escape(user.username)}" if user.username else "Not set"

    tracked_ids: list[int] = []
    photo_ids = await send_three_random_photos_group(target_message)
    tracked_ids.extend(photo_ids)

    tpl = state.get("welcome_text") or DEFAULT_STATE["welcome_text"]
    try:
        body_text = tpl.format(
            mention=mention,
            username=username,
            chat_id=chat_id,
            name=safe_name,
            em_sparkle=em["sparkle"],
            em_user=em["user"],
            em_globe=em["globe"],
            em_id=em["id"],
            em_star=em["star"],
            em_fire=em["fire"],
            em_crown=em["crown"],
        )
    except Exception:
        body_text = (
            f"{em['sparkle']} <b>WELCOME, {mention}!</b> {em['crown']}\n"
            f"{em['id']} <b>Chat ID:</b> <code>{chat_id}</code>\n\n"
            f"{em['star']} Neeche diye gaye buttons mein se chunein:"
        )

    menu_msg = await safe_reply_text(
        target_message,
        text=body_text,
        reply_markup=build_five_numbered_buttons(state),
        disable_web_page_preview=True,
    )
    if menu_msg and menu_msg.message_id:
        tracked_ids.append(menu_msg.message_id)

    if context is not None and tracked_ids:
        schedule_auto_delete(context, chat_id, tracked_ids, AUTO_DELETE_SECONDS)


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_user or not update.effective_chat:
        return
    await send_start_screen(
        update.message, update.effective_user, update.effective_chat.id, context
    )


async def admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_user:
        return
    state = load_state()
    em = get_emoji_pack(state)
    uid = update.effective_user.id

    if not is_authorized_admin(uid, state):
        await update.message.reply_text(
            f"Yeh Admin Panel sirf Admin ke liye hai. Aapki ID: <code>{uid}</code>",
            parse_mode="HTML",
        )
        return

    context.user_data["adm_pending"] = None
    context.user_data["awaiting_complain"] = False

    target_cid = get_target_admin_chat_id(state)
    slots = state.get("slots") or DEFAULT_SLOTS
    lines = [
        f"{em['admin']} <b>ADMIN PANEL</b> {em['crown']}\n"
        f"{em['id']} <b>Active Admin Chat ID:</b> <code>{target_cid}</code>\n"
    ]
    for idx, s in enumerate(slots):
        st_key = s.get("style") or "default"
        st_label = BUTTON_STYLES.get(st_key, st_key)
        m_type = s.get("media_type") or "3x Photos"
        lines.append(
            f"{em['star']} <code>{html.escape(str(s.get('button_name')))}</code> | "
            f"{em['money']} ₹<b>{s.get('price')}</b> | {em['color']} <b>{st_label}</b> | {em['box']} <i>{html.escape(m_type)}</i>"
        )

    kb = InlineKeyboardMarkup(
        [
            [
                make_styled_button(
                    "Add New Product",
                    "adm_menu:new_prod",
                    "success",
                    custom_emoji_id=PREMIUM_EMOJI_IDS[5],
                ),
                make_styled_button(
                    "Change Price",
                    "adm_menu:price",
                    "primary",
                    custom_emoji_id=PREMIUM_EMOJI_IDS[7],
                ),
            ],
            [
                make_styled_button(
                    "Button Color",
                    "adm_menu:color",
                    "primary",
                    custom_emoji_id=PREMIUM_EMOJI_IDS[15],
                ),
                make_styled_button(
                    "Button Name",
                    "adm_menu:btn",
                    "success",
                    custom_emoji_id=PREMIUM_EMOJI_IDS[16],
                ),
            ],
            [
                make_styled_button(
                    "Change QR",
                    "adm_menu:qr",
                    "primary",
                    custom_emoji_id=PREMIUM_EMOJI_IDS[8],
                ),
                make_styled_button(
                    "Change Text",
                    "adm_menu:txt",
                    "danger",
                    custom_emoji_id=PREMIUM_EMOJI_IDS[6],
                ),
            ],
            [
                make_styled_button(
                    "Change Chat ID",
                    "adm_menu:chat_id",
                    "success",
                    custom_emoji_id=PREMIUM_EMOJI_IDS[3],
                ),
                make_styled_button(
                    "Reset Defaults",
                    "adm_reset",
                    "danger",
                    custom_emoji_id=PREMIUM_EMOJI_IDS[14],
                ),
            ],
        ]
    )

    msg_text = "\n".join(lines) + f"\n\n{em['sparkle']} Kya change karna hai? Option chunein:"
    try:
        await update.message.reply_text(
            text=msg_text,
            parse_mode="HTML",
            reply_markup=kb,
        )
    except Exception as e:
        logger.error(f"admin_command full markup failed, using safe fallback: {e}")
        plain_kb = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("Add New Product", callback_data="adm_menu:new_prod"),
                    InlineKeyboardButton("Change Price", callback_data="adm_menu:price"),
                ],
                [
                    InlineKeyboardButton("Button Color", callback_data="adm_menu:color"),
                    InlineKeyboardButton("Button Name", callback_data="adm_menu:btn"),
                ],
                [
                    InlineKeyboardButton("Change QR", callback_data="adm_menu:qr"),
                    InlineKeyboardButton("Change Text", callback_data="adm_menu:txt"),
                ],
                [
                    InlineKeyboardButton("Change Chat ID", callback_data="adm_menu:chat_id"),
                    InlineKeyboardButton("Reset Defaults", callback_data="adm_reset"),
                ],
            ]
        )
        await update.message.reply_text(
            text=strip_tg_emojis(msg_text),
            parse_mode="HTML",
            reply_markup=plain_kb,
        )


def build_slot_number_keyboard(
    action_prefix: str, state: dict | None = None
) -> InlineKeyboardMarkup:
    slots = (state or {}).get("slots") or DEFAULT_SLOTS
    styles = ["primary", "danger", "success", "primary", "danger"]
    rows = []
    for idx in range(5):
        b_name = str(slots[idx].get("button_name") or f"Pack {idx + 1}").strip()
        rows.append(
            [
                make_styled_button(
                    text=b_name,
                    callback_data=f"{action_prefix}:{idx}",
                    style=styles[idx],
                    custom_emoji_id=PREMIUM_EMOJI_IDS[idx % len(PREMIUM_EMOJI_IDS)],
                )
            ]
        )
    if action_prefix == "set_txt":
        rows.append(
            [
                make_styled_button(
                    "Welcome Text",
                    "set_txt:welcome",
                    "success",
                    custom_emoji_id=PREMIUM_EMOJI_IDS[0],
                )
            ]
        )
        rows.append(
            [
                make_styled_button(
                    "How to Use Text",
                    "set_txt:guide",
                    "primary",
                    custom_emoji_id=PREMIUM_EMOJI_IDS[13],
                )
            ]
        )
    rows.append(
        [
            make_styled_button(
                "Back to Menu",
                "go_back",
                "danger",
                custom_emoji_id=PREMIUM_EMOJI_IDS[18],
            )
        ]
    )
    return InlineKeyboardMarkup(rows)


def build_color_picker_keyboard(slot_idx: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                make_styled_button(
                    "Blue",
                    f"apply_color:{slot_idx}:primary",
                    "primary",
                    custom_emoji_id=PREMIUM_EMOJI_IDS[15],
                ),
                make_styled_button(
                    "Green",
                    f"apply_color:{slot_idx}:success",
                    "success",
                    custom_emoji_id=PREMIUM_EMOJI_IDS[11],
                ),
            ],
            [
                make_styled_button(
                    "Red",
                    f"apply_color:{slot_idx}:danger",
                    "danger",
                    custom_emoji_id=PREMIUM_EMOJI_IDS[17],
                ),
                make_styled_button(
                    "Default",
                    f"apply_color:{slot_idx}:default",
                    None,
                    custom_emoji_id=PREMIUM_EMOJI_IDS[16],
                ),
            ],
            [make_styled_button("Back", "adm_menu:color", "danger")],
        ]
    )


async def handle_admin_text_input(
    update: Update, context: ContextTypes.DEFAULT_TYPE, text: str
) -> bool:
    if not update.message or not update.effective_user:
        return False
    state = load_state()
    em = get_emoji_pack(state)
    if not is_authorized_admin(update.effective_user.id, state):
        return False

    pending = context.user_data.get("adm_pending")
    if not isinstance(pending, dict):
        return False

    mode = pending.get("mode")
    target = pending.get("target")

    if mode == "chat_id":
        context.user_data["adm_pending"] = None
        clean_cid = text.strip()
        try:
            new_cid = int(clean_cid)
            if new_cid == 0:
                raise ValueError("Zero chat ID")
        except ValueError:
            await safe_reply_text(
                update.message,
                f"{em['complain']} Sahi numeric Chat ID likhein (jaise <code>9154278073</code>).",
            )
            return True
        state["admin_chat_id"] = new_cid
        save_state(state)
        await safe_reply_text(
            update.message,
            f"{em['check']} Admin / Target Chat ID badal kar <code>{new_cid}</code> set ho gayi!",
        )
        return True

    if mode == "price":
        context.user_data["adm_pending"] = None
        clean_price = text.replace("₹", "").replace(",", "").strip()
        try:
            new_price = int(clean_price)
            if new_price <= 0:
                raise ValueError("Price must be positive")
        except ValueError:
            await safe_reply_text(
                update.message,
                f"{em['complain']} Sahi number mein price likhein (jaise <code>199</code> ya <code>250</code>).",
            )
            return True
        idx = int(target)
        p_name = state["slots"][idx].get("button_name") or f"Pack {idx + 1}"
        state["slots"][idx]["price"] = new_price
        save_state(state)
        await safe_reply_text(
            update.message,
            f"{em['check']} <b>{html.escape(str(p_name))}</b> ka price badal kar <b>₹{new_price}</b> ho gaya!",
        )
        return True

    if mode == "new_prod_name":
        idx = int(target)
        draft = pending.get("draft") or {}
        draft["button_name"] = text
        context.user_data["adm_pending"] = {
            "mode": "new_prod_text",
            "target": idx,
            "draft": draft,
        }
        await safe_reply_text(
            update.message,
            f"{em['note']} Ab naye product ka <b>Text / Description</b> likh kar bhejein:",
        )
        return True

    if mode == "new_prod_text":
        idx = int(target)
        draft = pending.get("draft") or {}
        draft["text"] = text
        context.user_data["adm_pending"] = {
            "mode": "new_prod_price",
            "target": idx,
            "draft": draft,
        }
        await safe_reply_text(
            update.message,
            f"{em['money']} Ab naye product ka <b>Price</b> (sirf number, jaise <code>199</code>) likh kar bhejein:",
        )
        return True

    if mode == "new_prod_price":
        idx = int(target)
        clean_price = text.replace("₹", "").replace(",", "").strip()
        try:
            p_val = int(clean_price)
            if p_val <= 0:
                raise ValueError()
        except ValueError:
            await safe_reply_text(
                update.message,
                f"{em['complain']} Kripya sahi price number bhejein (jaise <code>199</code>).",
            )
            return True
        draft = pending.get("draft") or {}
        draft["price"] = p_val
        context.user_data["adm_pending"] = {
            "mode": "new_prod_media",
            "target": idx,
            "draft": draft,
        }
        await safe_reply_text(
            update.message,
            f"{em['box']} Ab naye product ka <b>Photo</b> ya <b>Video</b> bhejein (ya koi <b>Photo/Video URL</b> likh kar bhejein, ya <code>skip</code> likh dein):",
        )
        return True

    if mode == "new_prod_media":
        idx = int(target)
        draft = pending.get("draft") or {}
        context.user_data["adm_pending"] = None
        low = text.lower()
        if low == "skip":
            draft["media_type"] = ""
            draft["media_value"] = ""
        elif low.endswith((".mp4", ".mov", ".mkv", ".webm")):
            draft["media_type"] = "video"
            draft["media_value"] = text
        else:
            draft["media_type"] = "photo"
            draft["media_value"] = text

        state["slots"][idx].update(draft)
        save_state(state)
        await safe_reply_text(
            update.message,
            f"{em['check']} Naya product save ho gaya!\n"
            f"{em['star']} Naam: <b>{html.escape(str(draft.get('button_name')))}</b>\n"
            f"{em['money']} Price: <b>₹{draft.get('price')}</b>\n"
            f"{em['box']} Media: <b>{html.escape(draft.get('media_type') or 'Default 3x Photos')}</b>",
        )
        return True

    context.user_data["adm_pending"] = None

    if mode == "qr":
        if target == "global":
            state["global_qr"] = text
            save_state(state)
            await safe_reply_text(update.message, f"{em['check']} Global QR URL update ho gaya.")
            return True
        idx = int(target)
        p_name = state["slots"][idx].get("button_name") or f"Pack {idx + 1}"
        state["slots"][idx]["qr"] = text
        save_state(state)
        await safe_reply_text(
            update.message,
            f"{em['check']} <b>{html.escape(str(p_name))}</b> ka QR update ho gaya!",
        )
        return True

    if mode == "btn":
        idx = int(target)
        state["slots"][idx]["button_name"] = text
        save_state(state)
        await safe_reply_text(
            update.message,
            f"{em['check']} Button ka naam badal kar <b>{html.escape(text)}</b> ho gaya!",
        )
        return True

    if mode == "txt":
        if target == "welcome":
            state["welcome_text"] = text
            save_state(state)
            await safe_reply_text(update.message, f"{em['check']} Welcome text update ho gaya!")
            return True
        if target == "guide":
            state["how_to_use_text"] = text
            save_state(state)
            await safe_reply_text(update.message, f"{em['check']} How to Use text update ho gaya!")
            return True
        idx = int(target)
        p_name = state["slots"][idx].get("button_name") or f"Pack {idx + 1}"
        state["slots"][idx]["text"] = text
        save_state(state)
        await safe_reply_text(
            update.message,
            f"{em['check']} <b>{html.escape(str(p_name))}</b> ka text update ho gaya!",
        )
        return True

    return False


async def handle_user_complain_text(
    update: Update, context: ContextTypes.DEFAULT_TYPE, text: str
) -> bool:
    if not update.message or not update.effective_user or not update.effective_chat:
        return False
    if not context.user_data.get("awaiting_complain"):
        return False

    context.user_data["awaiting_complain"] = False
    state = load_state()
    em = get_emoji_pack(state)
    target_admin = get_target_admin_chat_id(state)
    user = update.effective_user
    safe_name = html.escape(user.full_name or "User")
    uname = f"@{html.escape(user.username)}" if user.username else "Not set"
    safe_complain = html.escape(text)

    if target_admin != 0:
        admin_alert = (
            f"{em['complain']} <b>NEW USER COMPLAIN</b> {em['fire']}\n\n"
            f"━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{em['user']} <b>User:</b> {safe_name}\n"
            f"{em['globe']} <b>Username:</b> {uname}\n"
            f"{em['id']} <b>User ID:</b> <code>{user.id}</code>\n"
            f"{em['id']} <b>Chat ID:</b> <code>{update.effective_chat.id}</code>\n"
            f"━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{em['note']} <b>Complain:</b>\n{safe_complain}"
        )
        try:
            await context.bot.send_message(
                chat_id=target_admin,
                text=admin_alert,
                parse_mode="HTML",
            )
        except Exception as e:
            logger.error(f"Complain forward to admin failed: {e}")

    await safe_reply_text(
        update.message,
        f"{em['check']} <b>Aapki complain admin ko bhej di gayi hai!</b>\n"
        f"{em['star']} Jald hi aapki problem check ki jayegi.",
        reply_markup=InlineKeyboardMarkup(
            [
                [
                    make_styled_button(
                        "Back to Menu",
                        "go_back",
                        "primary",
                        custom_emoji_id=PREMIUM_EMOJI_IDS[0],
                    )
                ]
            ]
        ),
    )
    return True


async def handle_admin_photo_input(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not update.message or not update.effective_user or not update.message.photo:
        return
    state = load_state()
    em = get_emoji_pack(state)
    if not is_authorized_admin(update.effective_user.id, state):
        return

    pending = context.user_data.get("adm_pending")
    if not isinstance(pending, dict):
        return

    mode = pending.get("mode")
    target = pending.get("target")
    file_id = update.message.photo[-1].file_id

    if mode == "new_prod_media":
        idx = int(target)
        draft = pending.get("draft") or {}
        draft["media_type"] = "photo"
        draft["media_value"] = file_id
        context.user_data["adm_pending"] = None
        state["slots"][idx].update(draft)
        save_state(state)
        p_name = state["slots"][idx].get("button_name") or f"Pack {idx + 1}"
        await safe_reply_text(
            update.message,
            f"{em['check']} <b>{html.escape(str(p_name))}</b> ke naye product mein <b>Photo</b> save ho gayi!",
        )
        return

    if mode != "qr":
        return

    context.user_data["adm_pending"] = None
    if target == "global":
        state["global_qr"] = file_id
        save_state(state)
        await safe_reply_text(update.message, f"{em['check']} Global QR photo save ho gayi!")
        return

    idx = int(target)
    p_name = state["slots"][idx].get("button_name") or f"Pack {idx + 1}"
    state["slots"][idx]["qr"] = file_id
    save_state(state)
    await safe_reply_text(
        update.message,
        f"{em['check']} <b>{html.escape(str(p_name))}</b> ke liye nayi QR photo save ho gayi!",
    )


async def handle_admin_video_input(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not update.message or not update.effective_user or not update.message.video:
        return
    state = load_state()
    em = get_emoji_pack(state)
    if not is_authorized_admin(update.effective_user.id, state):
        return

    pending = context.user_data.get("adm_pending")
    if not isinstance(pending, dict) or pending.get("mode") != "new_prod_media":
        return

    idx = int(pending.get("target"))
    draft = pending.get("draft") or {}
    draft["media_type"] = "video"
    draft["media_value"] = update.message.video.file_id
    context.user_data["adm_pending"] = None

    state["slots"][idx].update(draft)
    save_state(state)
    p_name = state["slots"][idx].get("button_name") or f"Pack {idx + 1}"
    await safe_reply_text(
        update.message,
        f"{em['check']} <b>{html.escape(str(p_name))}</b> ke naye product mein <b>Video</b> save ho gayi!",
    )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text:
        return
    text = update.message.text.strip()
    if not text:
        return
    if await handle_admin_text_input(update, context, text):
        return
    if await handle_user_complain_text(update, context, text):
        return


async def on_button_click(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.message or not query.from_user:
        return

    await query.answer()
    data = query.data or ""
    caller = query.from_user
    chat_id = query.message.chat.id

    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass

    state = load_state()
    em = get_emoji_pack(state)
    slots = state.get("slots") or DEFAULT_SLOTS

    if data == "go_back":
        context.user_data["awaiting_complain"] = False
        context.user_data["adm_pending"] = None
        await send_start_screen(query.message, caller, chat_id, context)
        return

    if data == "how_to_use":
        guide_txt = state.get("how_to_use_text") or DEFAULT_HOW_TO_USE
        await safe_reply_text(
            query.message,
            text=f"{em['guide']} {guide_txt}",
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        make_styled_button(
                            "Back",
                            "go_back",
                            "primary",
                            custom_emoji_id=PREMIUM_EMOJI_IDS[0],
                        )
                    ]
                ]
            ),
        )
        return

    if data == "user_complain":
        context.user_data["awaiting_complain"] = True
        await safe_reply_text(
            query.message,
            f"{em['complain']} <b>COMPLAIN BOX</b>\n\n"
            f"{em['note']} Apni complain ya problem yahan likh kar bhejein. Yeh seedha Admin ke paas jayegi:",
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        make_styled_button(
                            "Cancel / Back",
                            "go_back",
                            "danger",
                            custom_emoji_id=PREMIUM_EMOJI_IDS[12],
                        )
                    ]
                ]
            ),
        )
        return

    if data.startswith("adm_menu:"):
        if not is_authorized_admin(caller.id, state):
            return
        kind = data.split(":", 1)[1]
        if kind == "chat_id":
            cur_cid = get_target_admin_chat_id(state)
            context.user_data["adm_pending"] = {"mode": "chat_id", "target": "admin"}
            await safe_reply_text(
                query.message,
                f"{em['id']} <b>CHANGE CHAT ID</b> {em['crown']}\n\n"
                f"Current Chat ID: <code>{cur_cid}</code>\n"
                f"{em['star']} Nayi Chat ID likh kar bhejein:",
            )
        elif kind == "new_prod":
            kb = build_slot_number_keyboard("new_prod_slot", state)
            await safe_reply_text(
                query.message,
                f"{em['box']} <b>NEW PRODUCT LIST</b> {em['crown']}\n"
                f"{em['star']} Kis option mein naya product add karna hai? Chunein:",
                reply_markup=kb,
            )
        elif kind == "price":
            kb = build_slot_number_keyboard("set_price_slot", state)
            await safe_reply_text(
                query.message,
                f"{em['money']} <b>PRICE CHANGE LIST</b> {em['crown']}\n"
                f"{em['star']} Kis option ka price change karna hai? Chunein:",
                reply_markup=kb,
            )
        elif kind == "qr":
            kb = build_slot_number_keyboard("set_qr", state)
            await safe_reply_text(
                query.message,
                f"{em['qr']} <b>Kis option ka QR change karna hai?</b>\n"
                "Option chunein, phir naya <b>QR photo</b> ya <b>QR image URL</b> bhejein:",
                reply_markup=kb,
            )
        elif kind == "btn":
            kb = build_slot_number_keyboard("set_btn", state)
            await safe_reply_text(
                query.message,
                f"{em['star']} <b>Kis button ka naam change karna hai?</b>\n"
                "Option chunein:",
                reply_markup=kb,
            )
        elif kind == "color":
            kb = build_slot_number_keyboard("set_color_slot", state)
            await safe_reply_text(
                query.message,
                f"{em['color']} <b>Kis button ka color change karna hai?</b>\n"
                "Option chunein:",
                reply_markup=kb,
            )
        elif kind == "txt":
            kb = build_slot_number_keyboard("set_txt", state)
            await safe_reply_text(
                query.message,
                f"{em['note']} <b>Kis option ka text change karna hai?</b>\n"
                "Option, Welcome Text, ya How to Use Text chunein:",
                reply_markup=kb,
            )
        return

    if data.startswith("new_prod_slot:"):
        if not is_authorized_admin(caller.id, state):
            return
        idx = int(data.split(":", 1)[1])
        context.user_data["adm_pending"] = {
            "mode": "new_prod_name",
            "target": idx,
            "draft": {},
        }
        await safe_reply_text(
            query.message,
            f"{em['box']} <b>Naya Product</b>\n"
            f"{em['star']} Sabse pehle button/product ka <b>Naam</b> likh kar bhejein:",
        )
        return

    if data.startswith("set_price_slot:"):
        if not is_authorized_admin(caller.id, state):
            return
        idx = int(data.split(":", 1)[1])
        p_name = slots[idx].get("button_name") or f"Pack {idx + 1}"
        cur_price = slots[idx].get("price") or PRICES[idx % len(PRICES)]
        context.user_data["adm_pending"] = {"mode": "price", "target": idx}
        await safe_reply_text(
            query.message,
            f"{em['money']} <b>{html.escape(str(p_name))}</b> ka current price: <b>₹{cur_price}</b>\n"
            f"{em['star']} Naya price number likh kar bhejein (jaise <code>199</code>):",
        )
        return

    if data.startswith("set_color_slot:"):
        if not is_authorized_admin(caller.id, state):
            return
        idx = int(data.split(":", 1)[1])
        p_name = slots[idx].get("button_name") or f"Pack {idx + 1}"
        cur_style = BUTTON_STYLES.get(slots[idx].get("style") or "default", "Default")
        await safe_reply_text(
            query.message,
            f"{em['color']} <b>{html.escape(str(p_name))}</b> ka current color: <b>{cur_style}</b>\n"
            f"{em['star']} Naya color chunein:",
            reply_markup=build_color_picker_keyboard(idx),
        )
        return

    if data.startswith("apply_color:"):
        if not is_authorized_admin(caller.id, state):
            return
        parts = data.split(":")
        idx = int(parts[1])
        new_style = parts[2]
        state["slots"][idx]["style"] = new_style
        save_state(state)
        p_name = state["slots"][idx].get("button_name") or f"Pack {idx + 1}"
        await safe_reply_text(
            query.message,
            f"{em['check']} <b>{html.escape(str(p_name))}</b> ka button color <b>{BUTTON_STYLES.get(new_style, new_style)}</b> set ho gaya!",
        )
        return

    if data.startswith("set_qr:"):
        if not is_authorized_admin(caller.id, state):
            return
        target = data.split(":", 1)[1]
        context.user_data["adm_pending"] = {"mode": "qr", "target": target}
        title_txt = (
            "Global QR"
            if target == "global"
            else f"{slots[int(target)].get('button_name') or 'Pack'} QR"
        )
        await safe_reply_text(
            query.message,
            f"{em['qr']} Ab <b>{html.escape(str(title_txt))}</b> ke liye QR photo ya image URL bhejein:",
        )
        return

    if data.startswith("set_btn:"):
        if not is_authorized_admin(caller.id, state):
            return
        idx = int(data.split(":", 1)[1])
        context.user_data["adm_pending"] = {"mode": "btn", "target": idx}
        await safe_reply_text(
            query.message,
            f"{em['star']} Ab button ka naya naam likh kar bhejein:",
        )
        return

    if data.startswith("set_txt:"):
        if not is_authorized_admin(caller.id, state):
            return
        target = data.split(":", 1)[1]
        context.user_data["adm_pending"] = {"mode": "txt", "target": target}
        if target == "welcome":
            lbl = "Welcome Text"
        elif target == "guide":
            lbl = "How to Use Text"
        else:
            lbl = f"{slots[int(target)].get('button_name') or 'Pack'} Text"
        await safe_reply_text(
            query.message,
            f"{em['note']} Ab <b>{html.escape(str(lbl))}</b> ke liye naya text likh kar bhejein:",
        )
        return

    if data == "adm_reset":
        if not is_authorized_admin(caller.id, state):
            return
        save_state(json.loads(json.dumps(DEFAULT_STATE)))
        await safe_reply_text(
            query.message,
            f"{em['check']} Sabhi slots, colors, prices, products, chat ID aur text default par reset ho gaye.",
        )
        return

    if data.startswith("slot_pick:"):
        try:
            idx = int(data.split(":", 1)[1])
        except ValueError:
            idx = 0
        idx = max(0, min(4, idx))
        slot = slots[idx]
        btn_title = str(slot.get("button_name") or f"Pack {idx + 1}")
        slot_text = str(
            slot.get("text")
            or random.choice(
                [
                    "Selection ready. Tap payment below to view QR code.",
                    "Fresh drop loaded. Proceed to payment below.",
                ]
            )
        )
        price = int(slot.get("price") or PRICES[idx % len(PRICES)])

        tracked_ids: list[int] = []
        media_ids = await send_slot_custom_or_default_media(query.message, slot, em)
        tracked_ids.extend(media_ids)

        item_caption = (
            f"{em['box']} <b>{html.escape(btn_title)}</b> {em['fire']}\n\n"
            f"{em['note']} <b>Text:</b> {html.escape(slot_text)}\n"
            f"{em['money']} <b>Price:</b> <b>₹{price}</b>\n\n"
            f"{em['timer']} <i>Yeh media aur message 4 minute baad auto-delete ho jayenge.</i>"
        )
        info_msg = await safe_reply_text(
            query.message,
            text=item_caption,
            reply_markup=build_single_payment_button(idx, price, slot.get("style"), state),
        )
        if info_msg and info_msg.message_id:
            tracked_ids.append(info_msg.message_id)

        if tracked_ids:
            schedule_auto_delete(context, chat_id, tracked_ids, AUTO_DELETE_SECONDS)
        return

    if data.startswith("pay_slot:"):
        try:
            idx = int(data.split(":", 1)[1])
        except ValueError:
            idx = 0
        idx = max(0, min(4, idx))
        slot = slots[idx]
        title = str(slot.get("button_name") or f"Pack {idx + 1}")
        price = int(slot.get("price") or PRICES[idx % len(PRICES)])
        order_id = f"ORD{int(time.time())}{caller.id % 1000}"

        orders_store: dict = context.bot_data.setdefault("orders", {})
        orders_store[order_id] = {
            "order_id": order_id,
            "user_id": caller.id,
            "chat_id": chat_id,
            "full_name": caller.full_name,
            "username": caller.username or "Not set",
            "title": title,
            "price": price,
        }

        qr_media = get_qr_media(state, slot, price, order_id)
        upi_line = (
            f"{em['bank']} <b>UPI ID:</b> <code>{html.escape(UPI_ID)}</code>\n" if UPI_ID else ""
        )

        qr_text = (
            f"{em['qr']} <b>PAYMENT QR CODE</b> {em['crown']}\n\n"
            f"{em['order']} <b>Order ID:</b> <code>{html.escape(order_id)}</code>\n"
            f"{em['box']} <b>Option:</b> {html.escape(title)}\n"
            f"{em['money']} <b>Price:</b> <b>₹{price}</b>\n"
            f"{upi_line}"
            f"{em['note']} <b>Text:</b> QR scan karke payment karein aur neeche <b>Check Payment</b> dabayein, ya <b>Back</b> dabayein."
        )

        qr_kb = build_qr_back_check_keyboard(order_id, state)
        try:
            await query.message.reply_photo(
                photo=qr_media,
                caption=qr_text,
                parse_mode="HTML",
                reply_markup=qr_kb,
            )
        except Exception as e:
            logger.warning(f"QR media send fallback: {e}")
            await safe_reply_text(
                query.message,
                text=qr_text,
                reply_markup=qr_kb,
            )
        return

    if data.startswith("check_pay:"):
        order_id = data.split(":", 1)[1].strip()
        orders_store: dict = context.bot_data.get("orders") or {}
        order = orders_store.get(order_id) or {
            "order_id": order_id,
            "user_id": caller.id,
            "chat_id": chat_id,
            "full_name": caller.full_name,
            "username": caller.username or "Not set",
            "title": "Selected Pack",
            "price": random.choice(PRICES),
        }

        uname = (
            f"@{html.escape(str(order['username']))}"
            if order.get("username") and order.get("username") != "Not set"
            else "Not set"
        )
        safe_name = html.escape(str(order.get("full_name") or "User"))
        target_admin = get_target_admin_chat_id(state)

        if target_admin != 0:
            admin_msg = (
                f"{em['check']} <b>USER PAYMENT CHECK ALERT</b> {em['fire']}\n\n"
                f"User ne payment kar diya hai / check karne ke liye click kiya hai:\n\n"
                f"━━━━━━━━━━━━━━━━━━━━━━\n"
                f"{em['user']} <b>User:</b> {safe_name}\n"
                f"{em['globe']} <b>Username:</b> {uname}\n"
                f"{em['id']} <b>User ID:</b> <code>{order['user_id']}</code>\n"
                f"{em['id']} <b>Chat ID:</b> <code>{order['chat_id']}</code>\n"
                f"{em['order']} <b>Order ID:</b> <code>{html.escape(order_id)}</code>\n"
                f"{em['box']} <b>Pack:</b> {html.escape(str(order['title']))}\n"
                f"{em['money']} <b>Amount:</b> <b>₹{order['price']}</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━━━"
            )
            try:
                await context.bot.send_message(
                    chat_id=target_admin,
                    text=admin_msg,
                    parse_mode="HTML",
                )
            except Exception as e:
                logger.error(f"Admin payment alert failed: {e}")

        await safe_reply_text(
            query.message,
            f"{em['check']} <b>Payment Check Message Sent to Admin!</b>\n\n"
            f"{em['order']} Order ID: <code>{html.escape(order_id)}</code>\n"
            f"{em['money']} Amount: <b>₹{order['price']}</b>\n\n"
            f"{em['star']} Admin ko aapki payment request bhej di gayi hai.",
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        make_styled_button(
                            "Back",
                            "go_back",
                            "primary",
                            custom_emoji_id=PREMIUM_EMOJI_IDS[0],
                        ),
                    ]
                ]
            ),
        )


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.error("Unhandled exception:", exc_info=context.error)
    if isinstance(update, Update) and update.effective_message:
        try:
            await update.effective_message.reply_text(
                f"Error aa gaya: <code>{html.escape(str(context.error))}</code>",
                parse_mode="HTML",
            )
        except Exception:
            pass


async def post_init(application: Application) -> None:
    await application.bot.set_my_commands(
        [
            BotCommand("start", "Start menu (3x photos + buttons)"),
            BotCommand("admin", "Admin panel (Product, Price, Color, Chat ID, QR, Text)"),
        ]
    )


def main() -> None:
    if not BOT_TOKEN:
        raise ValueError("BOT_TOKEN missing!")

    start_24x7_server(PORT)
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    app = Application.builder().token(BOT_TOKEN).post_init(post_init).build()
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("admin", admin_command))
    app.add_handler(MessageHandler(filters.PHOTO, handle_admin_photo_input))
    app.add_handler(MessageHandler(filters.VIDEO, handle_admin_video_input))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.add_handler(CallbackQueryHandler(on_button_click))
    app.add_error_handler(error_handler)

    logger.info("24/7 Bot started cleanly...")
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)


if __name__ == "__main__":
    main()
