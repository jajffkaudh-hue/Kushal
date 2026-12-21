import json
import os
import random
import re
import string
import threading
import time
import uuid
import requests
import telebot
from telebot import types

BOT_TOKEN = "9004896138:AAHyymJrQa43CisWOP2PKDbpPz7ClT5cNtg"
OWNER_HANDLE = "@RAHU_LKING89"
OUTPUT_FILE = "created_accounts.json"
REQUEST_GAP_SEC = 1.0
MAX_USERNAME_RETRIES = 5

SIGNUP_URL = "https://www.instagram.com/accounts/emailsignup/?next="
HOME_URL = "https://www.instagram.com/"
GRAPHQL_URL = "https://www.instagram.com/api/graphql"
CATEGORIES_URL = "https://www.instagram.com/api/v1/business/account/get_suggested_categories/"
NUX_URL = (
    "https://www.instagram.com/api/v1/business/account/"
    "get_professional_conversion_nux_configuration?is_professional_signup_flow=false"
)
CONVERT_URL = "https://www.instagram.com/api/v1/business/account/convert_account/"
CONVERT_PAGE_URL = "https://www.instagram.com/accounts/convert_to_professional_account/"

ENCRYPTED_PASS = (
    "#PWD_BROWSER:10:1795966556:"
    "AQZQAJqs//Asacv8uSbt+1WZOrabjDPZOIf10mcG2u68tbwchsbOaO99mZo2W/6g51Ryb1H70/"
    "wrGOftAXyY3Vu32Z8VWUd0r8vyhSU2JR+9nlVmrICqK03ZpiwzEEDuhx8g5KV8UdbBIZgjyg=="
)

FALLBACK_CATEGORIES = [
    {"category_id": "2700", "category_name": "Personal blog"},
    {"category_id": "2201", "category_name": "Product/service"},
    {"category_id": "2903", "category_name": "Art"},
    {"category_id": "180164648685982", "category_name": "Musician/band"},
    {"category_id": "200600219953504", "category_name": "Shopping & retail"},
]

FALLBACK_FB_DTSG = (
    "NAfxZWLcadiglewP1CO6JEkGe0w63G2X0BCosS4XstfS3kMyJY30f_A:17843669410156967:1795967533"
)

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

# user_id -> state dict
USER_SESSIONS: dict[int, dict] = {}
SESSION_LOCK = threading.Lock()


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


def parse_proxy(raw_proxy: str) -> dict[str, str] | None:
    raw = (raw_proxy or "").strip()
    if not raw or raw.lower() in {"skip", "none", "-", "no"}:
        return None
    scheme = "http"
    rest = raw
    if "://" in raw:
        scheme, rest = raw.split("://", 1)
        scheme = scheme.lower().strip()
    if "@" not in rest:
        parts = rest.split(":")
        if len(parts) == 4:
            host, port, user, password = parts
            rest = f"{user}:{password}@{host}:{port}"
        elif len(parts) == 2:
            host, port = parts
            rest = f"{host}:{port}"
        else:
            raise ValueError("Invalid proxy format. Use ip:port or user:pass@ip:port")
    if scheme == "socks5":
        scheme = "socks5h"
    elif scheme == "socks4":
        scheme = "socks4a"
    proxy_url = f"{scheme}://{rest}"
    return {"http": proxy_url, "https": proxy_url}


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
        return True
    except OSError:
        return False


def do_request(session, method, url, headers, proxies, data=None, timeout=25):
    time.sleep(REQUEST_GAP_SEC)
    try:
        resp = session.request(method=method, url=url, headers=headers, data=data, proxies=proxies, timeout=timeout)
        if resp.status_code in (429,) or resp.status_code >= 500:
            return None
        return resp
    except requests.RequestException:
        return None


def fetch_fresh_session(session, headers, form_fields, proxies):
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
        resp = do_request(session, "GET", target, get_headers, proxies)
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


def post_graphql(session, friendly_name, req_num, doc_id, variables, qpl_flows, headers, form_fields, proxies):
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
    resp = do_request(session, "POST", GRAPHQL_URL, req_headers, proxies, data=payload)
    if resp is not None:
        headers["Cookie"] = sync_cookies(headers["Cookie"], resp)
    return resp


def main_menu_keyboard() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("⚡ Indo Create", callback_data="indo_create"))
    kb.add(types.InlineKeyboardButton("📂 Saved Records", callback_data="saved_records"))
    return kb


@bot.message_handler(commands=["start"])
def handle_start(message: types.Message):
    text = (
        "<b>🛡️ Admission / Admin Panel</b>\n\n"
        f"Welcome, <b>{message.from_user.first_name or 'User'}</b>!\n"
        f"Owner: <code>{OWNER_HANDLE}</code>\n\n"
        "Neeche <b>Indo Create</b> button dabakar process start karo."
    )
    bot.send_message(message.chat.id, text, reply_markup=main_menu_keyboard())


@bot.callback_query_handler(func=lambda call: call.data == "saved_records")
def handle_saved_records(call: types.CallbackQuery):
    if not os.path.exists(OUTPUT_FILE):
        bot.answer_callback_query(call.id, "Abhi koi record save nahi hai.")
        return
    with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip()]
    bot.answer_callback_query(call.id, f"Total records: {len(lines)}")
    bot.send_message(call.chat.id, f"📂 Total saved entries in <code>{OUTPUT_FILE}</code>: <b>{len(lines)}</b>")


@bot.callback_query_handler(func=lambda call: call.data == "indo_create")
def handle_indo_create(call: types.CallbackQuery):
    uid = call.from_user.id
    with SESSION_LOCK:
        USER_SESSIONS[uid] = {"step": "WAIT_CONTACT"}
    bot.answer_callback_query(call.id, "Indo Create started")
    bot.send_message(
        call.chat.id,
        "📩 <b>Email ya Phone Number bhejo</b> (jisme OTP aayega):",
    )


@bot.message_handler(func=lambda msg: True)
def handle_flow_messages(message: types.Message):
    uid = message.from_user.id
    with SESSION_LOCK:
        state = USER_SESSIONS.get(uid)
    if not state:
        bot.send_message(message.chat.id, "Pehle /start dabao.", reply_markup=main_menu_keyboard())
        return

    step = state.get("step")
    text = (message.text or "").strip()

    if step == "WAIT_CONTACT":
        cp = parse_contactpoint(text)
        if not cp:
            bot.send_message(message.chat.id, "❌ Valid Email ya Phone number bhejo.")
            return
        state["contact_type"], state["contact_value"] = cp
        state["step"] = "WAIT_PROXY"
        bot.send_message(
            message.chat.id,
            "🌐 <b>Proxy bhejo</b> (e.g. <code>ip:port</code> ya <code>user:pass@ip:port</code>) ya skip karne ke liye <code>skip</code> likho:",
        )
        return

    if step == "WAIT_PROXY":
        try:
            proxies = parse_proxy(text)
        except ValueError as err:
            bot.send_message(message.chat.id, f"❌ {err}")
            return
        state["proxies"] = proxies
        state["step"] = "PROCESSING_INIT"
        status_msg = bot.send_message(message.chat.id, "⏳ Session init aur registration request bhej raha hoon...")
        threading.Thread(target=worker_send_otp, args=(message.chat.id, uid, status_msg.message_id), daemon=True).start()
        return

    if step == "WAIT_OTP":
        if not text:
            bot.send_message(message.chat.id, "❌ 6-digit OTP empty nahi ho sakta.")
            return
        state["otp"] = text
        state["step"] = "PROCESSING_OTP"
        status_msg = bot.send_message(message.chat.id, "⏳ OTP verify aur account finalize kar raha hoon...")
        threading.Thread(target=worker_verify_otp, args=(message.chat.id, uid, status_msg.message_id), daemon=True).start()


def worker_send_otp(chat_id: int, uid: int, status_msg_id: int):
    with SESSION_LOCK:
        state = USER_SESSIONS.get(uid, {})
    contact_type = state.get("contact_type")
    contact_value = state.get("contact_value")
    proxies = state.get("proxies")

    session = requests.Session()
    headers = dict(BASE_HEADERS)
    form_fields = dict(COMMON_FORM_FIELDS)

    machine_id, got_live = fetch_fresh_session(session, headers, form_fields, proxies)
    if not got_live:
        bot.edit_message_text("❌ Session init fail ho gaya (Proxy/Network check karo).", chat_id, status_msg_id)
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
            variables1, "250359044,516759801", headers, form_fields, proxies,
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
        bot.edit_message_text(
            "⚠️ Registration reject/block hua (Instagram anti-bot check ya invalid session).",
            chat_id,
            status_msg_id,
        )
        return

    resp2 = post_graphql(
        session, "CAAConfirmationFormDesktopQuery", "r", "29460993553532058",
        {"args": {"context": ntf_context}, "scale": 1}, "516759801", headers, form_fields, proxies,
    )
    if not resp2 or resp2.status_code >= 400:
        bot.edit_message_text("❌ OTP request fail ho gaya.", chat_id, status_msg_id)
        return

    with SESSION_LOCK:
        USER_SESSIONS[uid] = {
            "step": "WAIT_OTP",
            "session": session,
            "headers": headers,
            "form_fields": form_fields,
            "proxies": proxies,
            "machine_id": machine_id,
            "ntf_context": ntf_context,
            "profile": profile,
            "contact_type": contact_type,
            "contact_value": contact_value,
        }
    bot.edit_message_text(
        f"✅ OTP bhej diya gaya hai (<code>{contact_value}</code>).\nAb <b>6-digit OTP</b> bhejo:",
        chat_id,
        status_msg_id,
    )


def worker_verify_otp(chat_id: int, uid: int, status_msg_id: int):
    with SESSION_LOCK:
        state = USER_SESSIONS.get(uid, {})
    otp = state.get("otp")
    session = state.get("session")
    headers = state.get("headers")
    form_fields = state.get("form_fields")
    proxies = state.get("proxies")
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
        variables3, "250360002,516759801", headers, form_fields, proxies,
    )
    parsed3 = safe_json(resp3) or {}
    node3 = ((parsed3.get("data") or {}).get("xfb_caa_registration_confirmation_submit")) or {}
    cookies_now = parse_cookies(headers.get("Cookie", ""))
    sessionid = cookies_now.get("sessionid")
    user_id = cookies_now.get("ds_user_id") or node3.get("created_user_id")

    if not sessionid:
        bot.edit_message_text("❌ OTP verify nahi hua ya sessionid nahi mila.", chat_id, status_msg_id)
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
        "<b>🎉 Indo Create Complete</b>\n\n"
        f"• Username: <code>@{record['username']}</code>\n"
        f"• Name: <code>{record['fullname']}</code>\n"
        f"• User ID: <code>{user_id}</code>\n"
        f"• Saved: <code>{OUTPUT_FILE}</code>"
    )
    bot.edit_message_text(summary, chat_id, status_msg_id)
    with SESSION_LOCK:
        USER_SESSIONS.pop(uid, None)


if __name__ == "__main__":
    print(f"Bot running for {OWNER_HANDLE}...")
    bot.infinity_polling(skip_pending=True)