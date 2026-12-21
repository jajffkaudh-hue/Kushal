import json
import os
import random
import re
import string
import threading
import time
import uuid
import requests
from flask import Flask, jsonify
import telebot

BOT_TOKEN = "9004896138:AAHyymJrQa43CisWOP2PKDbpPz7ClT5cNtg"
OWNER_HANDLE = "@RAHU_LKING89"
# Apni Telegram numeric chat ID yahan daalo (e.g. {6632236983})
OWNER_CHAT_IDS: set[int] = set()

ACCESS_FILE = "access_users.json"
OUTPUT_FILE = "created_accounts.json"
AVATAR_DIR = "anime_avatars"
REQUEST_GAP_SEC = 1.0
MAX_USERNAME_RETRIES = 5
START_TIME = time.time()

SIGNUP_URL = "https://www.instagram.com/accounts/emailsignup/?next="
HOME_URL = "https://www.instagram.com/"
GRAPHQL_URL = "https://www.instagram.com/api/graphql"

ENCRYPTED_PASS = (
    "#PWD_BROWSER:10:1795966556:"
    "AQZQAJqs//Asacv8uSbt+1WZOrabjDPZOIf10mcG2u68tbwchsbOaO99mZo2W/6g51Ryb1H70/"
    "wrGOftAXyY3Vu32Z8VWUd0r8vyhSU2JR+9nlVmrICqK03ZpiwzEEDuhx8g5KV8UdbBIZgjyg=="
)

# Optional fallback anime image URLs (agar local anime_avatars folder khali ho)
FALLBACK_ANIME_URLS = [
    "https://images.unsplash.com/photo-1578632767115-351597cf2477?w=800",
    "https://images.unsplash.com/photo-1607604276583-eef5d076aa5f?w=800",
]

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

USER_SESSIONS: dict[int, dict] = {}
USER_MSG_HISTORY: dict[int, list[int]] = {}
SESSION_LOCK = threading.Lock()
STATS = {"updates": 0, "callbacks": 0, "created": 0}
STATS_LOCK = threading.Lock()

# ==============================================================================
# ACCESS & STORAGE HELPERS
# ==============================================================================

def load_allowed_ids() -> set[int]:
    ids = set(OWNER_CHAT_IDS)
    if os.path.exists(ACCESS_FILE):
        try:
            with open(ACCESS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    for x in data:
                        ids.add(int(x))
        except Exception:
            pass
    return ids


def save_allowed_ids(ids: set[int]) -> None:
    clean = sorted(int(x) for x in ids)
    with open(ACCESS_FILE, "w", encoding="utf-8") as f:
        json.dump(clean, f, indent=2)


def is_authorized(chat_id: int) -> bool:
    allowed = load_allowed_ids()
    if not allowed:
        # Pehli baar setup ke liye agar koi ID set nahi hai to owner set karne ka prompt aayega
        return False
    return chat_id in allowed


def is_owner(chat_id: int) -> bool:
    if OWNER_CHAT_IDS:
        return chat_id in OWNER_CHAT_IDS
    allowed = load_allowed_ids()
    return chat_id in allowed


# ==============================================================================
# WEB SERVICE (FLASK)
# ==============================================================================

app = Flask(__name__)


def format_uptime(seconds: float) -> str:
    total = int(max(0, seconds))
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{days}d {hours}h {minutes}m {secs}s"


@app.route("/")
@app.route("/health")
def health():
    return jsonify({
        "status": "online",
        "service": "web",
        "uptime": format_uptime(time.time() - START_TIME),
        "stats": STATS,
    }), 200


@app.route("/uptime")
def uptime_json():
    return jsonify({
        "online": True,
        "started_at": int(START_TIME),
        "uptime": format_uptime(time.time() - START_TIME),
        "created_accounts": STATS["created"],
    }), 200


def run_web_service() -> None:
    port = int(os.environ.get("PORT", "8080"))
    app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False)


# ==============================================================================
# TELEGRAM RAW API + AUTO-DELETE HELPERS
# ==============================================================================

def tg_api(method: str, payload: dict) -> dict:
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/{method}"
    try:
        resp = requests.post(url, json=payload, timeout=20)
        return resp.json() if resp.ok else {}
    except Exception:
        return {}


def track_message(chat_id: int, message_id: int | None) -> None:
    if not message_id:
        return
    with SESSION_LOCK:
        USER_MSG_HISTORY.setdefault(chat_id, []).append(message_id)


def clear_previous_messages(chat_id: int, keep_last: int = 0) -> None:
    with SESSION_LOCK:
        msgs = USER_MSG_HISTORY.get(chat_id, [])
        if keep_last > 0:
            to_delete = msgs[:-keep_last]
            USER_MSG_HISTORY[chat_id] = msgs[-keep_last:]
        else:
            to_delete = list(msgs)
            USER_MSG_HISTORY[chat_id] = []
    for mid in to_delete:
        tg_api("deleteMessage", {"chat_id": chat_id, "message_id": mid})


def main_keyboard(include_admin: bool = False) -> dict:
    rows = [
        [{"text": "⚡ INDO CREATE ⚡", "callback_data": "indo_create", "style": "primary"}],
        [{"text": "📊 UPTIME REPORT 📊", "callback_data": "uptime_report", "style": "primary"}],
    ]
    if include_admin:
        rows.append([{"text": "🔐 ADMIN PANEL 🔐", "callback_data": "admin_panel", "style": "primary"}])
    return {"inline_keyboard": rows}


def admin_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "➕ ADD CHAT ID", "callback_data": "admin_add", "style": "primary"}],
            [{"text": "➖ REMOVE CHAT ID", "callback_data": "admin_del", "style": "primary"}],
            [{"text": "📋 LIST CHAT IDS", "callback_data": "admin_list", "style": "primary"}],
            [{"text": "⬅️ BACK TO MENU", "callback_data": "back_menu", "style": "primary"}],
        ]
    }


def pick_random_anime_photo() -> tuple[str, object] | None:
    if os.path.isdir(AVATAR_DIR):
        files = [
            os.path.join(AVATAR_DIR, f)
            for f in os.listdir(AVATAR_DIR)
            if f.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))
        ]
        if files:
            chosen = random.choice(files)
            return ("file", open(chosen, "rb"))
    if FALLBACK_ANIME_URLS:
        return ("url", random.choice(FALLBACK_ANIME_URLS))
    return None


def send_welcome_with_anime(chat_id: int, first_name: str, is_adm: bool) -> None:
    caption = (
        f"<b>✨ WELCOME, {first_name.upper()} ✨</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"<b>PRIVATE ACCESS ACTIVE</b>\n"
        f"Owner: <code>{OWNER_HANDLE}</code>"
    )
    markup = main_keyboard(include_admin=is_adm)
    picked = pick_random_anime_photo()
    res = {}
    if picked and picked[0] == "file":
        fh = picked[1]
        try:
            r = requests.post(
                f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto",
                data={"chat_id": chat_id, "caption": caption, "parse_mode": "HTML", "reply_markup": json.dumps(markup)},
                files={"photo": fh},
                timeout=25,
            )
            res = r.json() if r.ok else {}
        finally:
            fh.close()
    elif picked and picked[0] == "url":
        res = tg_api("sendPhoto", {
            "chat_id": chat_id,
            "photo": picked[1],
            "caption": caption,
            "parse_mode": "HTML",
            "reply_markup": markup,
        })
    if not res.get("ok"):
        res = tg_api("sendMessage", {
            "chat_id": chat_id,
            "text": caption,
            "parse_mode": "HTML",
            "reply_markup": markup,
        })
    msg_id = (res.get("result") or {}).get("message_id")
    track_message(chat_id, msg_id)


def send_tracked_message(chat_id: int, text: str, reply_markup: dict | None = None) -> int | None:
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    if reply_markup:
        payload["reply_markup"] = reply_markup
    res = tg_api("sendMessage", payload)
    mid = (res.get("result") or {}).get("message_id")
    track_message(chat_id, mid)
    return mid


def answer_callback(callback_id: str, text: str = "") -> None:
    tg_api("answerCallbackQuery", {"callback_query_id": callback_id, "text": text[:200], "show_alert": False})


def build_uptime_report() -> str:
    with STATS_LOCK:
        updates = STATS["updates"]
        callbacks = STATS["callbacks"]
        created = STATS["created"]
    with SESSION_LOCK:
        active = len(USER_SESSIONS)
    return (
        "<b>📊 UPTIME REPORT</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• Status: <code>ONLINE</code>\n"
        f"• Uptime: <code>{format_uptime(time.time() - START_TIME)}</code>\n"
        f"• Active Flows: <code>{active}</code>\n"
        f"• Messages: <code>{updates}</code>\n"
        f"• Clicks: <code>{callbacks}</code>\n"
        f"• Saved: <code>{created}</code>"
    )


# ==============================================================================
# INSTAGRAM / INDO FLOW HELPERS (NO PROXY)
# ==============================================================================

def _safe_accept_encoding() -> str:
    encs = ["gzip", "deflate"]
    for mod, label in (("brotli", "br"), ("zstandard", "zstd")):
        try:
            __import__(mod)
            encs.append(label)
        except Exception:
            pass
    return ", ".join(encs)


BASE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/153.0.0.0 Safari/537.36"
    ),
    "Accept-Encoding": _safe_accept_encoding(),
    "x-ig-app-id": "936619743392459",
    "x-fb-lsd": "AdRYA7E0f_ibofbitCrstIkcdl8",
    "x-csrftoken": "",
    "x-ig-max-touch-points": "5",
    "x-asbd-id": "359341",
    "x-fb-entry-nonce": "wG1dXzsC",
    "accept": "*/*",
    "origin": "https://www.instagram.com",
    "referer": SIGNUP_URL,
    "accept-language": "en-IN,en-US;q=0.9,en;q=0.8",
}

COMMON_FORM_FIELDS = {
    "av": "0",
    "__d": "www",
    "__user": "0",
    "__a": "1",
    "__comet_req": "7",
    "jazoest": "22460",
    "fb_api_caller_class": "RelayModern",
    "server_timestamps": "true",
}


def parse_contactpoint(raw_value: str) -> tuple[str, str] | None:
    val = (raw_value or "").strip()
    if "@" in val:
        if re.match(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$", val):
            return "EMAIL", val
        return None
    digits = re.sub(r"\D", "", val)
    if len(digits) >= 7:
        return "PHONE", digits
    return None


def parse_cookies(cookie_str: str) -> dict[str, str]:
    parsed: dict[str, str] = {}
    for item in cookie_str.split(";"):
        if "=" in item:
            k, v = item.split("=", 1)
            parsed[k.strip()] = v.strip()
    return parsed


def format_cookies(cookies: dict[str, str]) -> str:
    return "; ".join(f"{k}={v}" for k, v in cookies.items() if v != "")


def sync_cookies(cookie_str: str, resp: requests.Response) -> str:
    cookies = parse_cookies(cookie_str)
    for c in resp.cookies:
        if c.value:
            cookies[c.name] = c.value
    return format_cookies(cookies)


def extract_first(patterns: list[str], text: str) -> str | None:
    for pat in patterns:
        m = re.search(pat, text)
        if m:
            return m.group(1)
    return None


def safe_json(resp: requests.Response | None) -> dict | None:
    if not resp or not resp.text:
        return None
    try:
        data = json.loads(resp.text)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def build_username(first: str, last: str) -> str:
    f_clean = re.sub(r"[^a-z]", "", first.lower()) or "user"
    l_clean = re.sub(r"[^a-z]", "", last.lower()) or "ig"
    rand_let = "".join(random.choices(string.ascii_lowercase, k=4))
    rand_num = "".join(random.choices(string.digits, k=6))
    patterns = [
        f"{f_clean}.{l_clean[:5]}_{rand_num[:5]}",
        f"{f_clean}_{rand_let}{rand_num}",
        f"{f_clean}{l_clean[:4]}_{rand_num[:5]}",
        f"{rand_let}_{f_clean}_{rand_num[:4]}",
    ]
    return random.choice(patterns).strip("._")[:30]


def make_profile(contact_type: str, contact_value: str) -> dict:
    firsts = ["Aarav", "Rohan", "Kabir", "Vikram", "Aditya", "Nikhil", "Dev", "Arjun"]
    lasts = ["Sharma", "Verma", "Patel", "Gupta", "Yadav", "Nair", "Joshi", "Mehta"]
    first = random.choice(firsts)
    last = random.choice(lasts)
    return {
        "contactpoint_type": contact_type,
        "contactpoint_value": contact_value,
        "email": contact_value if contact_type == "EMAIL" else None,
        "phone": contact_value if contact_type == "PHONE" else None,
        "first": first,
        "last": last,
        "fullname": f"{first} {last}",
        "username": build_username(first, last),
        "day": random.randint(1, 28),
        "month": random.randint(1, 12),
        "year": random.randint(1991, 2004),
        "mutation_id": str(uuid.uuid4()),
        "waterfall_id": str(uuid.uuid4()),
    }


def save_account(record: dict) -> bool:
    try:
        with open(OUTPUT_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        with STATS_LOCK:
            STATS["created"] += 1
        return True
    except OSError:
        return False


def do_request(session, method, url, headers, data=None, timeout=25):
    time.sleep(REQUEST_GAP_SEC)
    try:
        resp = session.request(method=method, url=url, headers=headers, data=data, timeout=timeout)
        if resp.status_code == 429 or resp.status_code >= 500:
            return None
        return resp
    except requests.RequestException:
        return None


def fetch_fresh_session(session, headers, form_fields):
    session.cookies.clear()
    get_headers = {
        "User-Agent": headers["User-Agent"],
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": headers["accept-language"],
        "Accept-Encoding": _safe_accept_encoding(),
    }
    html_parts = []
    got_live = False
    for target in (SIGNUP_URL, HOME_URL):
        resp = do_request(session, "GET", target, get_headers)
        if resp and resp.text:
            html_parts.append(resp.text)
            got_live = True
        if session.cookies.get("csrftoken"):
            got_live = True
            break
    html = "\n".join(html_parts)
    jar = requests.utils.dict_from_cookiejar(session.cookies)
    csrf = jar.get("csrftoken") or extract_first([r'"csrf_token":"([^"]+)"'], html) or uuid.uuid4().hex[:32]
    datr = jar.get("datr") or ""
    ig_did = jar.get("ig_did") or str(uuid.uuid4()).upper()
    mid = jar.get("mid") or str(uuid.uuid4()).replace("-", "")[:24]
    lsd = extract_first([r'"LSD",\[\],{"token":"([^"]+)"', r'"lsd":"([^"]+)"'], html)
    if lsd:
        headers["x-fb-lsd"] = lsd
        form_fields["lsd"] = lsd
    cookie_map = {"csrftoken": csrf, "datr": datr, "ig_did": ig_did, "mid": mid}
    headers["x-csrftoken"] = csrf
    headers["Cookie"] = format_cookies(cookie_map)
    return mid, got_live


def post_graphql(session, friendly_name, req_num, doc_id, variables, qpl_flows, headers, form_fields):
    cookies = parse_cookies(headers.get("Cookie", ""))
    req_headers = dict(headers)
    req_headers["x-fb-friendly-name"] = friendly_name
    req_headers["content-type"] = "application/x-www-form-urlencoded"
    if cookies.get("csrftoken"):
        req_headers["x-csrftoken"] = cookies["csrftoken"]
    payload = dict(form_fields)
    payload.update({
        "__req": req_num,
        "qpl_active_flow_ids": qpl_flows,
        "fb_api_req_friendly_name": friendly_name,
        "variables": json.dumps(variables, separators=(",", ":")),
        "doc_id": doc_id,
    })
    resp = do_request(session, "POST", GRAPHQL_URL, req_headers, data=payload)
    if resp is not None:
        headers["Cookie"] = sync_cookies(headers["Cookie"], resp)
    return resp


def worker_send_otp(chat_id: int, uid: int, status_msg_id: int) -> None:
    with SESSION_LOCK:
        state = dict(USER_SESSIONS.get(uid, {}))
    contact_type = state.get("contact_type")
    contact_value = state.get("contact_value")

    session = requests.Session()
    headers = dict(BASE_HEADERS)
    form_fields = dict(COMMON_FORM_FIELDS)

    machine_id, got_live = fetch_fresh_session(session, headers, form_fields)
    if not got_live:
        bot.edit_message_text("Session init failed. Network check karo.", chat_id, status_msg_id)
        return

    profile = make_profile(contact_type, contact_value)
    ntf_context = None

    for _ in range(MAX_USERNAME_RETRIES + 1):
        variables1 = {
            "input": {
                "actor_id": "0",
                "client_mutation_id": profile["mutation_id"],
                "machine_id": machine_id,
                "next_uri": None,
                "reg_data": {
                    "birthday_day": profile["day"],
                    "birthday_month": profile["month"],
                    "birthday_year": profile["year"],
                    "contactpoint": {"sensitive_string_value": profile["contactpoint_value"]},
                    "contactpoint_type": profile["contactpoint_type"],
                    "custom_gender": "",
                    "did_use_age": False,
                    "firstname": {"sensitive_string_value": ""},
                    "fullname": {"sensitive_string_value": profile["fullname"]},
                    "ig_age_block_data": None,
                    "lastname": {"sensitive_string_value": ""},
                    "preferred_pronoun": None,
                    "reg_passwd__": {"sensitive_string_value": ENCRYPTED_PASS},
                    "sex": None,
                    "use_custom_gender": False,
                    "username": {"sensitive_string_value": profile["username"]},
                },
                "sk_pipa_consent_given": None,
                "waterfall_id": profile["waterfall_id"],
            }
        }
        resp1 = post_graphql(
            session, "useCAARegistrationFormSubmitMutation", "u", "28427496896889974",
            variables1, "250359044,516759801", headers, form_fields,
        )
        parsed1 = safe_json(resp1) or {}
        node1 = ((parsed1.get("data") or {}).get("caa_registration_homepage_submit")) or {}
        errs1 = ((node1.get("errors") or {}).get("creation_errors")) or []
        if any(isinstance(e, dict) and e.get("field") == "USERNAME" for e in errs1):
            profile["username"] = build_username(profile["first"], profile["last"])
            profile["mutation_id"] = str(uuid.uuid4())
            continue
        ntf_context = (node1.get("context") or {}).get("ntf_context")
        break

    if not ntf_context:
        bot.edit_message_text("Registration rejected or blocked.", chat_id, status_msg_id)
        return

    resp2 = post_graphql(
        session, "CAAConfirmationFormDesktopQuery", "r", "29460993553532058",
        {"args": {"context": ntf_context}, "scale": 1}, "516759801", headers, form_fields,
    )
    if not resp2 or resp2.status_code >= 400:
        bot.edit_message_text("OTP request failed.", chat_id, status_msg_id)
        return

    with SESSION_LOCK:
        USER_SESSIONS[uid] = {
            "step": "WAIT_OTP",
            "session": session,
            "headers": headers,
            "form_fields": form_fields,
            "machine_id": machine_id,
            "ntf_context": ntf_context,
            "profile": profile,
            "contact_type": contact_type,
            "contact_value": contact_value,
        }
    bot.edit_message_text(f"OTP sent to <code>{contact_value}</code>. Send 6-digit OTP:", chat_id, status_msg_id)


def worker_verify_otp(chat_id: int, uid: int, status_msg_id: int) -> None:
    with SESSION_LOCK:
        state = dict(USER_SESSIONS.get(uid, {}))
    otp = state.get("otp")
    session = state.get("session")
    headers = state.get("headers")
    form_fields = state.get("form_fields")
    machine_id = state.get("machine_id")
    ntf_context = state.get("ntf_context")
    profile = state.get("profile")

    variables3 = {
        "input": {
            "actor_id": "0",
            "client_mutation_id": str(uuid.uuid4()),
            "conf_code": {"sensitive_string_value": otp},
            "ig_reg_data": ntf_context,
            "machine_id": machine_id,
            "sk_pipa_consent_given": None,
            "waterfall_id": str(uuid.uuid4()),
            "youth_consent_decision_time": None,
        }
    }
    resp3 = post_graphql(
        session, "useCAAFBConfirmationFormSubmitMutation", "w", "24050931851170558",
        variables3, "250360002,516759801", headers, form_fields,
    )
    parsed3 = safe_json(resp3) or {}
    node3 = ((parsed3.get("data") or {}).get("xfb_caa_registration_confirmation_submit")) or {}
    cookies_now = parse_cookies(headers.get("Cookie", ""))
    sessionid = cookies_now.get("sessionid")
    user_id = cookies_now.get("ds_user_id") or node3.get("created_user_id")

    if not sessionid:
        bot.edit_message_text("OTP verification failed or sessionid missing.", chat_id, status_msg_id)
        return

    record = {
        "fullname": profile["fullname"],
        "username": profile["username"],
        "contact": state.get("contact_value"),
        "user_id": user_id,
        "sessionid": sessionid,
        "owner": OWNER_HANDLE,
    }
    save_account(record)

    summary = (
        "<b>🎉 INDO CREATE COMPLETE</b>\n\n"
        f"• Username: <code>@{record['username']}</code>\n"
        f"• Name: <code>{record['fullname']}</code>\n"
        f"• User ID: <code>{user_id}</code>\n"
        f"• Saved: <code>{OUTPUT_FILE}</code>"
    )
    bot.edit_message_text(summary, chat_id, status_msg_id)
    with SESSION_LOCK:
        USER_SESSIONS.pop(uid, None)


# ==============================================================================
# TELEGRAM HANDLERS
# ==============================================================================

@bot.message_handler(commands=["start"])
def handle_start(message):
    with STATS_LOCK:
        STATS["updates"] += 1
    chat_id = message.chat.id
    first_name = message.from_user.first_name or "User"

    # First-time bootstrap: agar koi bhi allowed ID set nahi hai to sender ko owner set kar sakte hain
    if not load_allowed_ids():
        save_allowed_ids({chat_id})
        OWNER_CHAT_IDS.add(chat_id)

    if not is_authorized(chat_id):
        clear_previous_messages(chat_id)
        send_tracked_message(chat_id, f"Private access required. Chat ID: <code>{chat_id}</code>")
        return

    clear_previous_messages(chat_id)
    send_welcome_with_anime(chat_id, first_name, is_adm=is_owner(chat_id))


@bot.message_handler(commands=["addid", "delid", "listids"])
def handle_admin_cmds(message):
    chat_id = message.chat.id
    if not is_owner(chat_id):
        return
    parts = (message.text or "").split()
    cmd = parts[0].lower()
    allowed = load_allowed_ids()

    if cmd == "/listids":
        clear_previous_messages(chat_id)
        send_tracked_message(chat_id, "<b>Allowed Chat IDs</b>\n" + "\n".join(f"• <code>{x}</code>" for x in sorted(allowed)), admin_keyboard())
        return

    if len(parts) < 2:
        send_tracked_message(chat_id, "Usage: <code>/addid 123456789</code> ya <code>/delid 123456789</code>")
        return

    try:
        target_id = int(parts[1])
    except ValueError:
        send_tracked_message(chat_id, "Invalid Chat ID.")
        return

    if cmd == "/addid":
        allowed.add(target_id)
        save_allowed_ids(allowed)
        clear_previous_messages(chat_id)
        send_tracked_message(chat_id, f"Added: <code>{target_id}</code>", admin_keyboard())
    elif cmd == "/delid":
        allowed.discard(target_id)
        save_allowed_ids(allowed)
        clear_previous_messages(chat_id)
        send_tracked_message(chat_id, f"Removed: <code>{target_id}</code>", admin_keyboard())


@bot.callback_query_handler(func=lambda call: True)
def handle_callbacks(call):
    with STATS_LOCK:
        STATS["callbacks"] += 1
    uid = call.from_user.id
    chat_id = call.message.chat.id
    data = call.data

    if not is_authorized(chat_id):
        answer_callback(call.id, "Access denied")
        return

    clear_previous_messages(chat_id)

    if data == "indo_create":
        with SESSION_LOCK:
            USER_SESSIONS[uid] = {"step": "WAIT_CONTACT"}
        answer_callback(call.id, "Indo Create")
        send_tracked_message(chat_id, "<b>📩 Email ya Phone Number bhejo:</b>")
        return

    if data == "uptime_report":
        answer_callback(call.id, "Uptime Report")
        send_tracked_message(chat_id, build_uptime_report(), main_keyboard(include_admin=is_owner(chat_id)))
        return

    if data == "admin_panel" and is_owner(chat_id):
        answer_callback(call.id, "Admin Panel")
        send_tracked_message(chat_id, "<b>🔐 ADMIN PANEL</b>\nChat ID access manage karo:", admin_keyboard())
        return

    if data == "admin_add" and is_owner(chat_id):
        with SESSION_LOCK:
            USER_SESSIONS[uid] = {"step": "ADMIN_ADD_ID"}
        answer_callback(call.id)
        send_tracked_message(chat_id, "<b>➕ Add karne ke liye Chat ID bhejo:</b>")
        return

    if data == "admin_del" and is_owner(chat_id):
        with SESSION_LOCK:
            USER_SESSIONS[uid] = {"step": "ADMIN_DEL_ID"}
        answer_callback(call.id)
        send_tracked_message(chat_id, "<b>➖ Remove karne ke liye Chat ID bhejo:</b>")
        return

    if data == "admin_list" and is_owner(chat_id):
        allowed = sorted(load_allowed_ids())
        answer_callback(call.id)
        send_tracked_message(chat_id, "<b>📋 ALLOWED CHAT IDS</b>\n" + "\n".join(f"• <code>{x}</code>" for x in allowed), admin_keyboard())
        return

    if data == "back_menu":
        answer_callback(call.id)
        send_welcome_with_anime(chat_id, call.from_user.first_name or "User", is_adm=is_owner(chat_id))
        return

    answer_callback(call.id)


@bot.message_handler(func=lambda msg: True)
def handle_flow(message):
    with STATS_LOCK:
        STATS["updates"] += 1
    uid = message.from_user.id
    chat_id = message.chat.id
    text = (message.text or "").strip()

    if not is_authorized(chat_id):
        return

    track_message(chat_id, message.message_id)

    with SESSION_LOCK:
        state = USER_SESSIONS.get(uid)

    if not state:
        clear_previous_messages(chat_id)
        send_welcome_with_anime(chat_id, message.from_user.first_name or "User", is_adm=is_owner(chat_id))
        return

    step = state.get("step")

    if step == "ADMIN_ADD_ID" and is_owner(chat_id):
        try:
            target = int(text)
            allowed = load_allowed_ids()
            allowed.add(target)
            save_allowed_ids(allowed)
            with SESSION_LOCK:
                USER_SESSIONS.pop(uid, None)
            clear_previous_messages(chat_id)
            send_tracked_message(chat_id, f"✅ Added Chat ID: <code>{target}</code>", admin_keyboard())
        except ValueError:
            send_tracked_message(chat_id, "❌ Valid numeric Chat ID bhejo.")
        return

    if step == "ADMIN_DEL_ID" and is_owner(chat_id):
        try:
            target = int(text)
            allowed = load_allowed_ids()
            allowed.discard(target)
            save_allowed_ids(allowed)
            with SESSION_LOCK:
                USER_SESSIONS.pop(uid, None)
            clear_previous_messages(chat_id)
            send_tracked_message(chat_id, f"✅ Removed Chat ID: <code>{target}</code>", admin_keyboard())
        except ValueError:
            send_tracked_message(chat_id, "❌ Valid numeric Chat ID bhejo.")
        return

    if step == "WAIT_CONTACT":
        cp = parse_contactpoint(text)
        if not cp:
            send_tracked_message(chat_id, "❌ Valid Email ya Phone number bhejo.")
            return
        with SESSION_LOCK:
            USER_SESSIONS[uid] = {"step": "PROCESSING_INIT", "contact_type": cp[0], "contact_value": cp[1]}
        clear_previous_messages(chat_id)
        status_mid = send_tracked_message(chat_id, "⏳ Session init aur OTP request bhej raha hoon...")
        threading.Thread(target=worker_send_otp, args=(chat_id, uid, status_mid), daemon=True).start()
        return

    if step == "WAIT_OTP":
        if not text:
            send_tracked_message(chat_id, "❌ 6-digit OTP empty nahi ho sakta.")
            return
        with SESSION_LOCK:
            USER_SESSIONS[uid]["otp"] = text
            USER_SESSIONS[uid]["step"] = "PROCESSING_OTP"
        clear_previous_messages(chat_id)
        status_mid = send_tracked_message(chat_id, "⏳ OTP verify kar raha hoon...")
        threading.Thread(target=worker_verify_otp, args=(chat_id, uid, status_mid), daemon=True).start()


if __name__ == "__main__":
    os.makedirs(AVATAR_DIR, exist_ok=True)
    threading.Thread(target=run_web_service, daemon=True).start()
    bot.infinity_polling(skip_pending=True, timeout=30, long_polling_timeout=25)