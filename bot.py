import json
import os
import random
import re
import string
import threading
import time
import uuid
from typing import Any

import requests
import telebot
from flask import Flask
from telebot import types

# ==============================================================================
# ENVIRONMENT CONFIG (NO HARDCODED TOKENS)
# ==============================================================================

BOT_TOKEN = os.environ.get("9004896138:AAHyymJrQa43CisWOP2PKDbpPz7ClT5cNtg", "").strip()
if not BOT_TOKEN:
    raise RuntimeError("Missing BOT_TOKEN environment variable.")

OWNER_HANDLE = os.environ.get("OWNER_HANDLE", "@RAHU_LKING89").strip()
ALLOWED_USERS_RAW = os.environ.get("ALLOWED_USERS", "").strip()
ALLOWED_USER_IDS: set[int] = {
    int(x.strip()) for x in ALLOWED_USERS_RAW.split(",") if x.strip().isdigit()
}

OUTPUT_FILE = os.environ.get("OUTPUT_FILE", "/tmp/created_accounts.json")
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

ENCRYPTED_PASS = os.environ.get(
    "IG_ENCRYPTED_PASS",
    "#PWD_BROWSER:10:1795966556:"
    "AQZQAJqs//Asacv8uSbt+1WZOrabjDPZOIf10mcG2u68tbwchsbOaO99mZo2W/6g51Ryb1H70/"
    "wrGOftAXyY3Vu32Z8VWUd0r8vyhSU2JR+9nlVmrICqK03ZpiwzEEDuhx8g5KV8UdbBIZgjyg==",
)

FALLBACK_CATEGORIES = [
    {"category_id": "2700", "category_name": "Personal blog"},
    {"category_id": "2201", "category_name": "Product/service"},
    {"category_id": "2903", "category_name": "Art"},
    {"category_id": "180164648685982", "category_name": "Musician/band"},
    {"category_id": "200600219953504", "category_name": "Shopping & retail"},
    {"category_id": "2214", "category_name": "Health/beauty"},
    {"category_id": "150108431712141", "category_name": "Grocery Store"},
    {"category_id": "1601", "category_name": "Artist"},
]

FALLBACK_FB_DTSG = (
    "NAfxZWLcadiglewP1CO6JEkGe0w63G2X0BCosS4XstfS3kMyJY30f_A:17843669410156967:1795967533"
)

# ==============================================================================
# FLASK KEEP-ALIVE FOR RENDER
# ==============================================================================

app = Flask(__name__)


@app.route("/")
def health() -> tuple[str, int]:
    return "OK", 200


# ==============================================================================
# HELPERS & INSTAGRAM FLOW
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
    "sec-ch-ua-full-version-list": (
        '"Google Chrome";v="153.0.8010.52", '
        '"Not_A Brand";v="8.0.0.0", "Chromium";v="153.0.8010.52"'
    ),
    "sec-ch-ua-platform": '"Linux"',
    "sec-ch-ua": '"Google Chrome";v="153", "Not_A Brand";v="8", "Chromium";v="153"',
    "sec-ch-ua-model": '""',
    "sec-ch-ua-mobile": "?0",
    "x-ig-app-id": "936619743392459",
    "x-fb-lsd": "AdRYA7E0f_ibofbitCrstIkcdl8",
    "x-csrftoken": "",
    "x-ig-max-touch-points": "5",
    "x-asbd-id": "359341",
    "x-fb-entry-nonce": "wG1dXzsC",
    "sec-ch-prefers-color-scheme": "light",
    "sec-ch-ua-platform-version": '""',
    "accept": "*/*",
    "origin": "https://www.instagram.com",
    "sec-fetch-site": "same-origin",
    "sec-fetch-mode": "cors",
    "sec-fetch-dest": "empty",
    "referer": SIGNUP_URL,
    "accept-language": "en-IN,en-US;q=0.9,en;q=0.8",
    "priority": "u=1, i",
}

COMMON_FORM_FIELDS = {
    "av": "0",
    "__d": "www",
    "__user": "0",
    "__a": "1",
    "__hs": "20788.HYP:instagram_web_pkg.2.1...0",
    "dpr": "1",
    "__ccg": "GOOD",
    "__rev": "1056671928",
    "__s": "3kyovh:mbvvoe:f8c2o4",
    "__hsi": "7714316055260919643",
    "__comet_req": "7",
    "jazoest": "22460",
    "__spin_r": "1056671928",
    "__spin_b": "trunk",
    "__spin_t": "1796129172",
    "__crn": "comet.igweb.PolarisCAAIGRegistrationHomepageRoute",
    "fb_api_caller_class": "RelayModern",
    "server_timestamps": "true",
}


def parse_proxy(raw_proxy: str) -> dict[str, str] | None:
    raw = raw_proxy.strip()
    if not raw or raw.lower() in {"skip", "none", "-"}:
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
            raise ValueError(f"Unsupported proxy format: {raw_proxy}")
    if scheme == "socks5":
        scheme = "socks5h"
    elif scheme == "socks4":
        scheme = "socks4a"
    proxy_url = f"{scheme}://{rest}"
    return {"http": proxy_url, "https": proxy_url}


def parse_contactpoint(raw_value: str) -> tuple[str, str] | None:
    val = raw_value.strip()
    if "@" in val and re.match(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$", val):
        return "EMAIL", val
    digits = re.sub(r"\D", "", val)
    if len(digits) >= 7:
        return "PHONE", digits
    return None


def parse_cookies(cookie_str: str) -> dict[str, str]:
    parsed: dict[str, str] = {}
    for item in cookie_str.split(";"):
        if "=" in item:
            k, v = item.strip().split("=", 1)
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


def is_suspended(resp: requests.Response | None, parsed: dict | None = None) -> bool:
    if not resp:
        return False
    urls = [str(resp.url or "")] + [str(h.url or "") for h in resp.history]
    if resp.headers.get("location"):
        urls.append(resp.headers["location"])
    if "suspended" in " ".join(urls).lower():
        return True
    if parsed is not None:
        cp_url = str(parsed.get("checkpoint_url") or "")
        if "suspended" in cp_url.lower():
            return True
        return bool(
            re.search(
                r'(?i)(/accounts/suspended|/suspended|is_suspended|account_suspended|"suspended")',
                json.dumps(parsed, ensure_ascii=False),
            )
        )
    return bool(
        re.search(r"(?i)(/accounts/suspended|/suspended|is_suspended|account_suspended)", resp.text or "")
    )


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


def make_profile(contact_type: str, contact_value: str) -> dict[str, Any]:
    firsts = ["Aarav", "Rohan", "Kabir", "Vikram", "Aditya", "Nikhil", "Dev", "Riya", "Ananya", "Karan"]
    lasts = ["Sharma", "Verma", "Patel", "Gupta", "Yadav", "Nair", "Joshi", "Mehta", "Rao", "Singh"]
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


def save_account(record: dict[str, Any]) -> bool:
    try:
        os.makedirs(os.path.dirname(OUTPUT_FILE) or ".", exist_ok=True)
        with open(OUTPUT_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        return True
    except OSError:
        return False


def do_request(
    session: requests.Session,
    method: str,
    url: str,
    headers: dict,
    proxies: dict | None,
    data: dict | None = None,
    timeout: int = 30,
) -> requests.Response | None:
    time.sleep(REQUEST_GAP_SEC)
    try:
        resp = session.request(method=method, url=url, headers=headers, data=data, proxies=proxies, timeout=timeout)
        if resp.status_code == 429 or resp.status_code >= 500:
            return None
        return resp
    except requests.RequestException:
        return None


def fetch_fresh_session(
    session: requests.Session, headers: dict, form_fields: dict, proxies: dict | None
) -> tuple[str, bool]:
    session.cookies.clear()
    get_headers = {
        "User-Agent": headers["User-Agent"],
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": headers["accept-language"],
        "Accept-Encoding": _safe_accept_encoding(),
        "Upgrade-Insecure-Requests": "1",
    }
    html_parts: list[str] = []
    got_live = False
    for target in (SIGNUP_URL, HOME_URL):
        resp = do_request(session, "GET", target, get_headers, proxies, timeout=25)
        if resp and resp.text:
            html_parts.append(resp.text)
            got_live = True
        if session.cookies.get("csrftoken"):
            got_live = True
            break
    html = "\n".join(html_parts)
    jar = requests.utils.dict_from_cookiejar(session.cookies)
    csrf = jar.get("csrftoken") or extract_first([r'"csrf_token":"([^"]+)"'], html) or uuid.uuid4().hex[:32]
    datr = jar.get("datr") or extract_first([r'"datr":"([^"]+)"', r'"_js_datr":"([^"]+)"'], html) or ""
    ig_did = jar.get("ig_did") or str(uuid.uuid4()).upper()
    mid = jar.get("mid") or extract_first([r'"machine_id":"([^"]+)"', r'"mid":"([^"]+)"'], html) or uuid.uuid4().hex[:24]
    lsd = extract_first([r'"LSD",\[\],{"token":"([^"]+)"', r'"lsd":"([^"]+)"', r'name="lsd"\s+value="([^"]+)"'], html)
    if lsd:
        headers["x-fb-lsd"] = lsd
        form_fields["lsd"] = lsd
    rev = extract_first([r'"server_revision":(\d+)', r'"__spin_r":(\d+)'], html)
    if rev:
        form_fields["__rev"] = rev
        form_fields["__spin_r"] = rev
    hsi = extract_first([r'"hsi":"(\d+)"', r'"__hsi":"(\d+)"'], html)
    if hsi:
        form_fields["__hsi"] = hsi
    cookie_map = {
        "csrftoken": csrf,
        "datr": datr,
        "ig_did": ig_did,
        "mid": mid,
        "dpr": "1.8562500476837158",
        "wd": "980x1917",
    }
    headers["x-csrftoken"] = csrf
    headers["Cookie"] = format_cookies(cookie_map)
    return mid, got_live


def post_graphql(
    session: requests.Session,
    friendly_name: str,
    req_num: str,
    doc_id: str,
    variables: dict,
    qpl_flows: str,
    headers: dict,
    form_fields: dict,
    proxies: dict | None,
) -> requests.Response | None:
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
        "fb_api_analytics_tags": json.dumps([f"qpl_active_flow_ids={qpl_flows}"]),
    })
    resp = do_request(session, "POST", GRAPHQL_URL, req_headers, proxies, data=payload)
    if resp is not None:
        headers["Cookie"] = sync_cookies(headers["Cookie"], resp)
    return resp


def switch_to_professional(session: requests.Session, headers: dict, proxies: dict | None) -> tuple[dict | None, bool]:
    cookies = parse_cookies(headers.get("Cookie", ""))
    csrf = cookies.get("csrftoken") or headers.get("x-csrftoken", "")
    web_session_id = ":".join("".join(random.choices(string.ascii_lowercase + string.digits, k=6)) for _ in range(3))
    api_headers = dict(headers)
    api_headers["x-requested-with"] = "XMLHttpRequest"
    api_headers["referer"] = CONVERT_PAGE_URL
    api_headers["x-web-session-id"] = web_session_id
    if csrf:
        api_headers["x-csrftoken"] = csrf

    resp_cat = do_request(session, "GET", CATEGORIES_URL, api_headers, proxies)
    if resp_cat is None:
        return None, False
    headers["Cookie"] = sync_cookies(headers["Cookie"], resp_cat)
    api_headers["Cookie"] = headers["Cookie"]
    parsed_cat = safe_json(resp_cat)
    if resp_cat.status_code == 400 or is_suspended(resp_cat, parsed_cat):
        return None, True
    categories = parsed_cat.get("categories") if parsed_cat and isinstance(parsed_cat.get("categories"), list) and parsed_cat["categories"] else FALLBACK_CATEGORIES
    chosen = random.choice(categories)

    resp_nux = do_request(session, "GET", NUX_URL, api_headers, proxies)
    if resp_nux is not None:
        headers["Cookie"] = sync_cookies(headers["Cookie"], resp_nux)
        api_headers["Cookie"] = headers["Cookie"]

    page_headers = dict(api_headers)
    page_headers["accept"] = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
    page_headers.pop("content-type", None)
    page_headers.pop("x-requested-with", None)
    resp_page = do_request(session, "GET", CONVERT_PAGE_URL, page_headers, proxies, timeout=20)
    fb_dtsg = FALLBACK_FB_DTSG
    if resp_page is not None:
        headers["Cookie"] = sync_cookies(headers["Cookie"], resp_page)
        if resp_page.status_code == 400 or is_suspended(resp_page):
            return None, True
        token = extract_first([r'"dtsg":\{"token":"([^"]+)"', r'"fb_dtsg":"([^"]+)"', r'name="fb_dtsg"\s+value="([^"]+)"'], resp_page.text or "")
        if token:
            fb_dtsg = token

    updated_cookies = parse_cookies(headers.get("Cookie", ""))
    conv_headers = dict(api_headers)
    conv_headers["content-type"] = "application/x-www-form-urlencoded"
    conv_headers["x-instagram-ajax"] = "1056517510"
    if updated_cookies.get("csrftoken"):
        conv_headers["x-csrftoken"] = updated_cookies["csrftoken"]

    conv_payload = {
        "category_id": str(chosen.get("category_id", "2700")),
        "create_business_id": "true",
        "entry_point": "ig_web_settings",
        "set_public": "true",
        "should_bypass_contact_check": "true",
        "should_show_category": "0",
        "to_account_type": "3",
        "jazoest": "26158",
        "fb_dtsg": fb_dtsg,
    }
    resp_conv = do_request(session, "POST", CONVERT_URL, conv_headers, proxies, data=conv_payload)
    if resp_conv is None:
        return None, False
    headers["Cookie"] = sync_cookies(headers["Cookie"], resp_conv)
    parsed_conv = safe_json(resp_conv)
    if resp_conv.status_code == 400 or is_suspended(resp_conv, parsed_conv):
        return None, True
    if resp_conv.status_code >= 400 or not parsed_conv or parsed_conv.get("status") != "ok":
        return None, False
    return {"category_id": str(chosen.get("category_id", "2700")), "category_name": str(chosen.get("category_name", "Personal blog"))}, False

# ==============================================================================
# TELEGRAM BOT HANDLERS
# ==============================================================================

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")
SESSIONS: dict[int, dict[str, Any]] = {}


def is_authorized(user_id: int) -> bool:
    return True if not ALLOWED_USER_IDS else user_id in ALLOWED_USER_IDS


@bot.message_handler(commands=["start", "help"])
def cmd_start(message: types.Message) -> None:
    if not is_authorized(message.from_user.id):
        bot.reply_to(message, f"Access denied. Owner: <code>{OWNER_HANDLE}</code>")
        return
    SESSIONS.pop(message.from_user.id, None)
    bot.reply_to(
        message,
        f"<b>IG Pro Bot Ready</b>\nOwner: <code>{OWNER_HANDLE}</code>\n\n"
        "Commands:\n"
        "/new — Start flow (Email/Phone bhejo)\n"
        "/cancel — Current session cancel",
    )


@bot.message_handler(commands=["cancel"])
def cmd_cancel(message: types.Message) -> None:
    SESSIONS.pop(message.from_user.id, None)
    bot.reply_to(message, "Session cancelled.")


@bot.message_handler(commands=["new"])
def cmd_new(message: types.Message) -> None:
    if not is_authorized(message.from_user.id):
        bot.reply_to(message, f"Access denied. Owner: <code>{OWNER_HANDLE}</code>")
        return
    SESSIONS[message.from_user.id] = {"step": "WAIT_CONTACT"}
    bot.reply_to(message, "Email ya Phone number bhejo:")


@bot.message_handler(func=lambda m: True)
def handle_flow(message: types.Message) -> None:
    uid = message.from_user.id
    if not is_authorized(uid):
        return
    state = SESSIONS.get(uid)
    if not state:
        return

    text = (message.text or "").strip()
    step = state.get("step")

    if step == "WAIT_CONTACT":
        parsed = parse_contactpoint(text)
        if not parsed:
            bot.reply_to(message, "Valid email ya phone number bhejo.")
            return
        state["contact_type"], state["contact_value"] = parsed
        state["step"] = "WAIT_PROXY"
        bot.reply_to(message, "Proxy bhejo (ya <code>skip</code> likho):")
        return

    if step == "WAIT_PROXY":
        try:
            proxies = parse_proxy(text)
        except ValueError as err:
            bot.reply_to(message, f"Proxy error: {err}")
            return

        status_msg = bot.reply_to(message, "Session init & OTP request chal raha hai...")
        session = requests.Session()
        headers = dict(BASE_HEADERS)
        form_fields = dict(COMMON_FORM_FIELDS)

        machine_id, got_live = fetch_fresh_session(session, headers, form_fields, proxies)
        if not got_live:
            machine_id, got_live = fetch_fresh_session(session, headers, form_fields, proxies)
        if not got_live:
            SESSIONS.pop(uid, None)
            bot.edit_message_text("Session init failed.", message.chat.id, status_msg.message_id)
            return

        profile = make_profile(state["contact_type"], state["contact_value"])
        ntf_context = None

        for attempt in range(1, MAX_USERNAME_RETRIES + 2):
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
            resp1 = post_graphql(session, "useCAARegistrationFormSubmitMutation", "u", "28427496896889974", variables1, "250359044,516759801", headers, form_fields, proxies)
            parsed1 = safe_json(resp1)
            if is_suspended(resp1, parsed1):
                SESSIONS.pop(uid, None)
                bot.edit_message_text("Alert: Account suspended / checkpoint.", message.chat.id, status_msg.message_id)
                return
            if not resp1 or resp1.status_code >= 400 or not parsed1:
                SESSIONS.pop(uid, None)
                bot.edit_message_text("Registration submit failed.", message.chat.id, status_msg.message_id)
                return
            node1 = ((parsed1.get("data") or {}).get("caa_registration_homepage_submit")) or {}
            errs1 = ((node1.get("errors") or {}).get("creation_errors")) or []
            if any(isinstance(e, dict) and (e.get("code") == "USER_REGISTER_USERNAME_ERROR" or e.get("field") == "USERNAME") for e in errs1) and attempt <= MAX_USERNAME_RETRIES:
                profile["username"] = build_username(profile["first"], profile["last"])
                profile["mutation_id"] = str(uuid.uuid4())
                continue
            ntf_context = (node1.get("context") or {}).get("ntf_context")
            if node1.get("status") != "SUCCESS" or not ntf_context or parsed1.get("errors") or errs1:
                SESSIONS.pop(uid, None)
                bot.edit_message_text("Registration rejected.", message.chat.id, status_msg.message_id)
                return
            break

        resp2 = post_graphql(session, "CAAConfirmationFormDesktopQuery", "r", "29460993553532058", {"args": {"context": ntf_context}, "scale": 1}, "516759801", headers, form_fields, proxies)
        parsed2 = safe_json(resp2)
        if not resp2 or resp2.status_code >= 400 or not parsed2 or parsed2.get("errors") or is_suspended(resp2, parsed2):
            SESSIONS.pop(uid, None)
            bot.edit_message_text("OTP request failed.", message.chat.id, status_msg.message_id)
            return

        state.update({
            "step": "WAIT_OTP",
            "session": session,
            "headers": headers,
            "form_fields": form_fields,
            "proxies": proxies,
            "machine_id": machine_id,
            "profile": profile,
            "ntf_context": ntf_context,
        })
        bot.edit_message_text(
            f"OTP bhej diya gaya hai: <code>{state['contact_value']}</code>\n6-digit OTP bhejo:",
            message.chat.id,
            status_msg.message_id,
        )
        return

    if step == "WAIT_OTP":
        otp = text
        if not otp:
            bot.reply_to(message, "OTP empty nahi ho sakta.")
            return
        session = state["session"]
        headers = state["headers"]
        form_fields = state["form_fields"]
        proxies = state["proxies"]
        profile = state["profile"]

        variables3 = {
            "input": {
                "actor_id": "0",
                "client_mutation_id": str(uuid.uuid4()),
                "conf_code": {"sensitive_string_value": otp},
                "ig_reg_data": state["ntf_context"],
                "machine_id": state["machine_id"],
                "sk_pipa_consent_given": None,
                "waterfall_id": str(uuid.uuid4()),
                "youth_consent_decision_time": None,
            }
        }
        resp3 = post_graphql(session, "useCAAFBConfirmationFormSubmitMutation", "w", "24050931851170558", variables3, "250360002,516759801", headers, form_fields, proxies)
        parsed3 = safe_json(resp3)
        node3 = ((parsed3 or {}).get("data") or {}).get("xfb_caa_registration_confirmation_submit")
        cookies_now = parse_cookies(headers["Cookie"])
        sessionid = cookies_now.get("sessionid")
        if not resp3 or resp3.status_code >= 400 or not parsed3 or parsed3.get("errors") or not node3 or not sessionid:
            SESSIONS.pop(uid, None)
            bot.reply_to(message, "OTP verification failed.")
            return

        user_id = cookies_now.get("ds_user_id") or (str(node3.get("created_user_id")) if node3.get("created_user_id") else None)
        pro_info, susp_pro = switch_to_professional(session, headers, proxies)
        if susp_pro:
            SESSIONS.pop(uid, None)
            bot.reply_to(message, "Account created, lekin Pro switch mein suspend/400 aaya.")
            return

        dob_str = f"{profile['year']:04d}-{profile['month']:02d}-{profile['day']:02d}"
        record = {
            "contactpoint_type": state["contact_type"],
            "contactpoint": state["contact_value"],
            "fullname": profile["fullname"],
            "username": profile["username"],
            "dob": dob_str,
            "user_id": user_id,
            "sessionid": sessionid,
            "account_type": "professional" if pro_info else "personal",
            "category": pro_info["category_name"] if pro_info else None,
            "category_id": pro_info["category_id"] if pro_info else None,
        }
        save_account(record)
        SESSIONS.pop(uid, None)

        bot.reply_to(
            message,
            "<b>Done!</b>\n"
            f"Username: <code>@{record['username']}</code>\n"
            f"User ID: <code>{record['user_id']}</code>\n"
            f"Mode: <code>{record['account_type']}</code>\n"
            f"SessionID: <code>{record['sessionid']}</code>",
        )


def _poll_bot() -> None:
    bot.infinity_polling(skip_pending=True, timeout=20, long_polling_timeout=20)


threading.Thread(target=_poll_bot, daemon=True).start()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "10000"))
    app.run(host="0.0.0.0", port=port)