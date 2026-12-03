"""Real e-mail (SMTP) and WhatsApp (Meta WhatsApp Cloud API) delivery. Pure Python, no Qt, so it can be tested.

Nothing here is simulated: ``send_email`` opens a genuine SMTP connection and ``send_whatsapp`` calls the
WhatsApp Business Cloud API over HTTPS.  Each call returns a :class:`DeliveryResult` that says whether the
service ACCEPTED the message, or exactly why it did not.

Setup lives in ``config.ini`` (see ``config.example.ini``); environment variables override the file.

    [email]      smtp_host, smtp_port, security (ssl | starttls | none), username, password,
                 from_address, from_name
    [whatsapp]   access_token, phone_number_id, api_version, default_country_code,
                 template_name, template_language

Notes on what "delivered" means
-------------------------------
* E-mail: success means the SMTP server accepted the message for that recipient (a later bounce can still
  happen, as with any e-mail).
* WhatsApp: success means the Cloud API accepted the message.  WhatsApp only lets a business send free text to
  a person who messaged the business number in the last 24 hours; otherwise an approved *template* is required.
  Set ``template_name`` (a template with one body variable ``{{1}}``) and the text is sent through it.
"""
from __future__ import annotations

import configparser
import http.client
import json
import os
import re
import smtplib
import socket
import ssl
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parents[2] / "config.ini"

SECURITY_MODES = ("ssl", "starttls", "none")
_LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")

EMAIL = "Email"
WHATSAPP = "WhatsApp"
CHANNELS = (EMAIL, WHATSAPP)

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-']+@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}$")


class MessagingError(Exception):
    """Raised with a message that is safe to show to the user."""


# ----------------------------------------------------------------------------- configuration
@dataclass
class EmailConfig:
    smtp_host: str = ""
    smtp_port: int = 587
    security: str = "starttls"          # ssl | starttls | none
    username: str = ""
    password: str = ""
    from_address: str = ""
    from_name: str = "GreenGrow Farm"

    def normalise(self) -> None:
        """Repair the usual hand-editing slips: spaces in a Gmail App password, port/security mismatch."""
        self.password = re.sub(r"\s+", "", self.password or "")        # Google shows App passwords as 'abcd efgh ijkl mnop'
        self.smtp_host = (self.smtp_host or "").strip()
        if self.security in ("ssl", "starttls"):
            if self.smtp_port == 465:
                self.security = "ssl"
            elif self.smtp_port == 587:
                self.security = "starttls"

    def problems(self) -> list[str]:
        out = []
        if not self.smtp_host:
            out.append("smtp_host")
        if _is_placeholder(self.username) or _is_placeholder(self.from_address) or _is_placeholder(self.password):
            out.append("username / password (still the example values - enter your real Gmail address and App password)")
        if not validate_email(self.from_address or self.username):
            out.append("from_address")
        if self.security not in SECURITY_MODES:       # a typo must never silently fall back to plain text
            out.append("security (use ssl, starttls or none)")
        elif self.username and self.security == "none" and self.smtp_host.lower() not in _LOCAL_HOSTS:
            out.append("security (a login over the internet needs ssl or starttls)")
        if self.username and not self.password:
            out.append("password (put it in config.ini or the GREENGROW_SMTP_PASSWORD environment variable)")
        return out


_PLACEHOLDERS = ("your.farm@gmail.com", "change_me", "changeme", "your_password", "your-app-password")


def _is_placeholder(value: str | None) -> bool:
    return (value or "").strip().lower() in _PLACEHOLDERS


@dataclass
class WhatsAppConfig:
    access_token: str = ""
    phone_number_id: str = ""
    api_version: str = "v23.0"
    default_country_code: str = "232"   # used for numbers typed without a country code (232 = Sierra Leone)
    template_name: str = ""
    template_language: str = "en"
    template_variable: bool = True      # False for templates with no {{1}} (e.g. Meta's "hello_world")

    def problems(self) -> list[str]:
        out = []
        if not self.access_token or _is_placeholder(self.access_token):
            out.append("access_token")
        if not self.phone_number_id or _is_placeholder(self.phone_number_id):
            out.append("phone_number_id")
        return out


@dataclass
class MessagingConfig:
    email: EmailConfig = field(default_factory=EmailConfig)
    whatsapp: WhatsAppConfig = field(default_factory=WhatsAppConfig)

    @classmethod
    def load(cls, path: Path | None = None) -> "MessagingConfig":
        path = path or CONFIG_PATH
        parser = configparser.ConfigParser(interpolation=None)
        try:
            if Path(path).exists():
                parser.read(path, encoding="utf-8")
        except (OSError, configparser.Error):
            pass

        def get(section: str, key: str, default: str, env: str) -> str:
            val = os.getenv(env)
            if val is None and parser.has_section(section):
                val = parser[section].get(key)
            return (val if val is not None else default).strip()

        e, w = EmailConfig(), WhatsAppConfig()
        e.smtp_host = get("email", "smtp_host", e.smtp_host, "GREENGROW_SMTP_HOST")
        try:
            e.smtp_port = int(get("email", "smtp_port", str(e.smtp_port), "GREENGROW_SMTP_PORT"))
        except ValueError:
            pass
        e.security = get("email", "security", e.security, "GREENGROW_SMTP_SECURITY").lower()
        e.username = get("email", "username", e.username, "GREENGROW_SMTP_USER")
        e.password = get("email", "password", e.password, "GREENGROW_SMTP_PASSWORD")
        e.from_address = get("email", "from_address", e.from_address, "GREENGROW_SMTP_FROM")
        e.from_name = get("email", "from_name", e.from_name, "GREENGROW_SMTP_FROM_NAME")
        e.normalise()
        w.access_token = re.sub(r"^bearer\s+", "", get("whatsapp", "access_token", w.access_token, "GREENGROW_WA_TOKEN"),
                               flags=re.I)
        w.access_token = re.sub(r"\s+", "", w.access_token)
        w.phone_number_id = get("whatsapp", "phone_number_id", w.phone_number_id, "GREENGROW_WA_PHONE_ID")
        w.api_version = get("whatsapp", "api_version", w.api_version, "GREENGROW_WA_API_VERSION") or "v23.0"
        if not w.api_version.lower().startswith("v"):
            w.api_version = "v" + w.api_version
        w.default_country_code = re.sub(
            r"\D", "", get("whatsapp", "default_country_code", w.default_country_code, "GREENGROW_WA_COUNTRY"))
        w.template_name = get("whatsapp", "template_name", w.template_name, "GREENGROW_WA_TEMPLATE")
        w.template_language = get("whatsapp", "template_language", w.template_language, "GREENGROW_WA_TEMPLATE_LANG")
        w.template_variable = get("whatsapp", "template_variable", "true", "GREENGROW_WA_TEMPLATE_VAR").lower() \
            not in ("false", "0", "no", "off")
        return cls(e, w)

    def problems(self, channel: str) -> list[str]:
        return self.email.problems() if channel == EMAIL else self.whatsapp.problems()

    def setup_hint(self, channel: str) -> str:
        missing = ", ".join(self.problems(channel))
        section = "[email]" if channel == EMAIL else "[whatsapp]"
        extra = " Use the \"WhatsApp settings...\" button, or" if channel == WHATSAPP else ""
        return (f"{channel} is not set up yet.{extra} add the missing or invalid value(s) ({missing}) under {section} in "
                f"config.ini - see config.example.ini.")


# ----------------------------------------------------------------------------- validation
def validate_email(address: str | None) -> bool:
    address = (address or "").strip()
    return bool(address) and len(address) <= 254 and bool(_EMAIL_RE.match(address))


def normalize_phone(raw: str | None, default_country_code: str = "") -> str | None:
    """Return the number as digits in international format (no '+'), or None if it cannot be a valid number.

    "+232 76 123456" -> "23276123456";  "076123456" with default code 232 -> "23276123456".
    """
    text = (raw or "").strip()
    if not text or not re.fullmatch(r"\+?[\d\s\-().]{6,25}", text):
        return None
    digits = re.sub(r"\D", "", text)
    if text.startswith("+"):
        pass
    elif text.startswith("00"):
        digits = digits[2:]
    elif digits.startswith("0") and default_country_code:
        digits = default_country_code + digits.lstrip("0")
    elif default_country_code and not digits.startswith(default_country_code) and len(digits) <= 9:
        digits = default_country_code + digits
    cc = default_country_code
    if cc and digits.startswith(cc + "0") and len(digits) > len(cc) + 8:
        digits = cc + digits[len(cc) + 1:]            # "+232 (0)76 123456": the 0 is a local trunk prefix
    return digits if 8 <= len(digits) <= 15 and digits[0] != "0" else None


@dataclass
class Recipient:
    name: str
    email: str = ""
    phone: str = ""


def check_recipient(r: Recipient, channel: str, cfg: MessagingConfig) -> str | None:
    """None when this person can be contacted on *channel*, otherwise the reason they cannot."""
    if channel == EMAIL:
        if not (r.email or "").strip():
            return "no email address on record"
        if not validate_email(r.email):
            return f"invalid email address ({r.email})"
    else:
        if not (r.phone or "").strip():
            return "no phone number on record"
        if normalize_phone(r.phone, cfg.whatsapp.default_country_code) is None:
            return f"invalid phone number ({r.phone})"
    return None


# ----------------------------------------------------------------------------- results
@dataclass
class DeliveryResult:
    recipient: str
    channel: str
    target: str            # the address or number that was used
    ok: bool
    detail: str            # message-id on success, reason on failure
    retryable: bool = False   # True when trying again later may succeed (network down, server busy, rate limit)
    offline: bool = False     # True when the failure was "could not connect" - not the message's fault


# ----------------------------------------------------------------------------- e-mail (SMTP)
def _clean_header(text: str) -> str:
    return " ".join((text or "").split())             # a line break in a header would be an injection hole


def send_email(cfg: EmailConfig, name: str, to_address: str, subject: str, body: str,
               smtp_factory=None) -> DeliveryResult:
    to_address = (to_address or "").strip()
    cfg.normalise()
    try:
        msg = EmailMessage()
        sender = cfg.from_address or cfg.username
        msg["From"] = formataddr((cfg.from_name, sender)) if cfg.from_name else sender
        msg["To"] = formataddr((_clean_header(name), to_address)) if name else to_address
        msg["Subject"] = _clean_header(subject)
        msg["Date"] = formatdate(localtime=True)
        msg["Message-ID"] = make_msgid(domain=(sender.split("@")[-1] or None))
        msg.set_content(body)
        if smtp_factory is not None:
            server = smtp_factory(cfg)
        elif cfg.security == "ssl":
            server = smtplib.SMTP_SSL(cfg.smtp_host, cfg.smtp_port, timeout=20, context=ssl.create_default_context())
        else:
            server = smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=20)
        with server:
            if smtp_factory is None and cfg.security == "starttls":
                server.starttls(context=ssl.create_default_context())
            if cfg.username:
                server.login(cfg.username, cfg.password)
            refused = server.send_message(msg)
        if refused:
            code, text = refused.get(to_address, (0, b""))
            text = text.decode("utf-8", "replace") if isinstance(text, bytes) else str(text)
            return DeliveryResult(name, EMAIL, to_address, False, f"Rejected by the mail server ({code} {text})".strip(),
                                  retryable=400 <= int(code or 0) < 500)
        return DeliveryResult(name, EMAIL, to_address, True, "Accepted by the mail server")
    except smtplib.SMTPAuthenticationError as exc:
        hint = (" - Gmail needs an App password (Google Account > Security > 2-Step Verification > App passwords), "
                "not your normal password" if "gmail" in cfg.smtp_host.lower() else "")
        return DeliveryResult(name, EMAIL, to_address, False,
                              f"Mail login failed - check the username / password{hint}", retryable=False)
    except smtplib.SMTPRecipientsRefused as exc:
        reason = _first(exc.recipients)
        temp = reason[:1] == "4"
        return DeliveryResult(name, EMAIL, to_address, False, f"Address rejected by the mail server: {reason}",
                              retryable=temp)
    except (smtplib.SMTPServerDisconnected, smtplib.SMTPConnectError) as exc:
        return DeliveryResult(name, EMAIL, to_address, False, f"Could not reach the mail server: {exc}",
                              retryable=True, offline=True)
    except smtplib.SMTPResponseException as exc:
        return DeliveryResult(name, EMAIL, to_address, False, f"Mail server error: {exc.smtp_code} {_text(exc.smtp_error)}",
                              retryable=400 <= exc.smtp_code < 500)
    except smtplib.SMTPException as exc:
        return DeliveryResult(name, EMAIL, to_address, False, f"Mail server error: {exc}", retryable=False)
    except ssl.SSLError as exc:
        return DeliveryResult(name, EMAIL, to_address, False, f"Secure connection to the mail server failed: {exc}",
                              retryable=False)
    except (OSError, socket.timeout) as exc:
        return DeliveryResult(name, EMAIL, to_address, False, f"Could not reach the mail server: {exc}",
                              retryable=True, offline=True)


def _text(value) -> str:
    return value.decode("utf-8", "replace") if isinstance(value, bytes) else str(value)


def verify_smtp(cfg: EmailConfig, smtp_factory=None) -> tuple[bool, str]:
    """Connect and log in WITHOUT sending anything - proves host, port, security and App password work together."""
    cfg.normalise()
    why = cfg.problems()
    if why:
        return False, "E-mail is not set up: " + ", ".join(why)
    try:
        if smtp_factory is not None:
            server = smtp_factory(cfg)
        elif cfg.security == "ssl":
            server = smtplib.SMTP_SSL(cfg.smtp_host, cfg.smtp_port, timeout=15, context=ssl.create_default_context())
        else:
            server = smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=15)
        with server:
            if smtp_factory is None and cfg.security == "starttls":
                server.starttls(context=ssl.create_default_context())
            if cfg.username:
                server.login(cfg.username, cfg.password)
        return True, f"Connected and logged in as {cfg.username or cfg.from_address}"
    except smtplib.SMTPAuthenticationError:
        return False, ("Login refused. For Gmail use an App password (2-Step Verification must be on), "
                       "and the username must be your full Gmail address.")
    except (smtplib.SMTPException, ssl.SSLError, OSError) as exc:
        return False, f"Could not connect: {exc}"


def save_email_config(username: str, password: str, from_name: str | None = None, path: Path | None = None) -> None:
    """Write the Gmail address + App password into [email] of config.ini, leaving everything else as it was."""
    username = (username or "").strip()
    password = re.sub(r"\s+", "", password or "")
    if not validate_email(username):
        raise MessagingError("Enter your full e-mail address (for Gmail, e.g. yourfarm@gmail.com).")
    if not password:
        raise MessagingError("Enter the App password (16 letters, spaces are fine).")
    path = Path(path or CONFIG_PATH)
    raw = open(path, encoding="utf-8", newline="").read() if path.exists() else ""
    nl = "\r\n" if "\r\n" in raw else "\n"
    parser = configparser.ConfigParser(interpolation=None)
    parser.read_string(raw)
    if not parser.has_section("email"):
        parser.add_section("email")
    sec = parser["email"]
    sec["username"], sec["password"], sec["from_address"] = username, password, username
    sec.setdefault("smtp_host", "smtp.gmail.com")
    sec.setdefault("smtp_port", "587")
    sec.setdefault("security", "starttls")
    if from_name:
        sec["from_name"] = from_name.strip()
    import io
    buf = io.StringIO()
    parser.write(buf)
    try:
        path.write_text(buf.getvalue().replace("\n", nl), encoding="utf-8", newline="")
    except OSError as exc:
        raise MessagingError(f"Could not save config.ini: {exc}") from None


def send_test_email(cfg: EmailConfig, to_address: str | None = None, smtp_factory=None) -> DeliveryResult:
    """Send one short test message (to *to_address*, or to the configured sender) to prove the SMTP set-up works."""
    why = cfg.problems()
    target = (to_address or cfg.from_address or cfg.username or "").strip()
    if why:
        return DeliveryResult("Test", EMAIL, target, False, "E-mail is not set up: " + ", ".join(why))
    if not validate_email(target):
        return DeliveryResult("Test", EMAIL, target, False, f"Invalid e-mail address ({target or 'none given'})")
    return send_email(cfg, "GreenGrow test", target, "GreenGrow e-mail test",
                      "This is a test message from GreenGrow Farm.\nIf you can read it, e-mail delivery works.",
                      smtp_factory)


def _first(recipients: dict) -> str:
    for code, text in recipients.values():
        text = text.decode("utf-8", "replace") if isinstance(text, bytes) else str(text)
        return f"{code} {text}"
    return "unknown reason"


# ----------------------------------------------------------------------------- WhatsApp (Cloud API)
def _http_post_json(url: str, headers: dict, payload: dict, timeout: int = 20) -> tuple[int, dict]:
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read().decode("utf-8") or "{}")
        except ValueError:
            return exc.code, {}


_WA_RETRY_CODES = {1, 2, 4, 17, 32, 613, 80007, 130429, 131000, 131016, 131056, 133016}   # busy / rate limited / unavailable


def send_whatsapp(cfg: WhatsAppConfig, name: str, phone: str, body: str, http_post=None) -> DeliveryResult:
    number = normalize_phone(phone, cfg.default_country_code)
    if number is None:
        return DeliveryResult(name, WHATSAPP, phone or "", False, f"Invalid phone number ({phone})")
    url = f"https://graph.facebook.com/{cfg.api_version}/{cfg.phone_number_id}/messages"
    headers = {"Authorization": f"Bearer {cfg.access_token}", "Content-Type": "application/json"}
    if cfg.template_name:
        text = " ".join(body.split())          # template variables may not contain line breaks
        lang = cfg.template_language or "en"
        if cfg.template_name == "hello_world" and lang.lower() == "en":
            lang = "en_US"                      # Meta's sample template exists only as en_US
        template = {"name": cfg.template_name, "language": {"code": lang}}
        if cfg.template_variable and cfg.template_name != "hello_world":
            template["components"] = [{"type": "body", "parameters": [{"type": "text", "text": text[:1024]}]}]
        payload = {"messaging_product": "whatsapp", "to": number, "type": "template", "template": template}
    else:
        payload = {"messaging_product": "whatsapp", "to": number, "type": "text",
                   "text": {"preview_url": False, "body": body}}
    try:
        status, data = (http_post or _http_post_json)(url, headers, payload)
    except (urllib.error.URLError, OSError, http.client.HTTPException, ValueError) as exc:
        return DeliveryResult(name, WHATSAPP, number, False, f"Could not reach WhatsApp: {getattr(exc, 'reason', exc)}",
                              retryable=True, offline=not isinstance(exc, ValueError))
    if 200 <= status < 300 and data.get("messages"):
        return DeliveryResult(name, WHATSAPP, number, True, f"Accepted by WhatsApp (id {data['messages'][0].get('id', '?')})")
    err = (data.get("error") or {})
    code = err.get("code")
    reason = err.get("error_data", {}).get("details") or err.get("message") or f"HTTP {status}"
    if code == 131047:
        reason += " - this person has not messaged you in the last 24 h; set an approved template_name in config.ini"
    elif code == 131030:
        reason += " - while the WhatsApp app is in test mode, add this number under API Setup > 'To' (recipient list)"
    elif code == 190:
        reason += " - the access token is invalid or expired; create a permanent System User token"
    elif code == 132001:
        reason += " - template name/language not found; check template_name and template_language in config.ini"
    retry = status >= 500 or status == 429 or code in _WA_RETRY_CODES
    return DeliveryResult(name, WHATSAPP, number, False, f"WhatsApp rejected the message: {reason}", retryable=retry)


# ----------------------------------------------------------------------------- WhatsApp set-up helpers
def _http_get_json(url: str, headers: dict, timeout: int = 12) -> tuple[int, dict]:
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read().decode("utf-8") or "{}")
        except ValueError:
            return exc.code, {}


def check_whatsapp_credentials(access_token: str, phone_number_id: str) -> str | None:
    """Format check only (no network). Returns a message for the user, or None when both look right."""
    token, pid = (access_token or "").strip(), (phone_number_id or "").strip()
    if not token or re.search(r"\s", token) or len(token) < 20:
        return "The access token looks wrong. Paste the whole token from Meta (no spaces)."
    if not re.fullmatch(r"\d{6,20}", pid):
        return "The Phone number ID must be digits only (it is NOT your phone number - copy it from Meta's API Setup page)."
    return None


def verify_whatsapp(access_token: str, phone_number_id: str, api_version: str = "v23.0", http_get=None) -> tuple[bool, str]:
    """Ask the WhatsApp Cloud API about this phone number ID. Proves the token and ID work together."""
    why = check_whatsapp_credentials(access_token, phone_number_id)
    if why:
        return False, why
    url = (f"https://graph.facebook.com/{api_version}/{phone_number_id.strip()}"
           f"?fields=display_phone_number,verified_name")
    try:
        status, data = (http_get or _http_get_json)(url, {"Authorization": f"Bearer {access_token.strip()}"})
    except (urllib.error.URLError, OSError, http.client.HTTPException, ValueError) as exc:
        return False, f"Could not reach WhatsApp: {getattr(exc, 'reason', exc)}"
    if 200 <= status < 300 and data.get("id"):
        name = data.get("verified_name") or "your WhatsApp number"
        return True, f"Connected: {name} ({data.get('display_phone_number', 'number hidden')})"
    err = data.get("error") or {}
    reason = err.get("message") or f"HTTP {status}"
    if err.get("code") == 190:
        reason += " - the token is invalid or has expired (temporary tokens last 24 hours; create a permanent System User token)"
    return False, f"WhatsApp rejected these credentials: {reason}"


def save_whatsapp_config(access_token: str, phone_number_id: str, path: Path | None = None) -> None:
    """Write the two values into [whatsapp] of config.ini, leaving every other section and setting as it was."""
    why = check_whatsapp_credentials(access_token, phone_number_id)
    if why:
        raise MessagingError(why)
    path = Path(path or CONFIG_PATH)
    raw = open(path, encoding="utf-8", newline="").read() if path.exists() else ""   # newline="": keep CRLF visible
    nl = "\r\n" if "\r\n" in raw else "\n"
    parser = configparser.ConfigParser(interpolation=None)
    parser.read_string(raw)
    if not parser.has_section("whatsapp"):
        parser.add_section("whatsapp")
    parser["whatsapp"]["access_token"] = access_token.strip()
    parser["whatsapp"]["phone_number_id"] = phone_number_id.strip()
    import io
    buf = io.StringIO()
    parser.write(buf)
    try:
        path.write_text(buf.getvalue().replace("\n", nl), encoding="utf-8", newline="")
    except OSError as exc:
        raise MessagingError(f"Could not save config.ini: {exc}") from None


# ----------------------------------------------------------------------------- batch
def send_messages(recipients: list[Recipient], channel: str, subject: str, body: str,
                  cfg: MessagingConfig | None = None, progress=None, smtp_factory=None, http_post=None) -> list[DeliveryResult]:
    """Validate every recipient, then really send to each valid one. Never raises for a single bad recipient."""
    cfg = cfg or MessagingConfig.load()
    if channel not in CHANNELS:
        raise MessagingError("Choose Email or WhatsApp.")
    if not (body or "").strip():
        raise MessagingError("Please write a message first.")
    if cfg.problems(channel):
        raise MessagingError(cfg.setup_hint(channel))
    results: list[DeliveryResult] = []
    for i, r in enumerate(recipients):
        personal = body.replace("{name}", r.name)      # "Hello {name}," becomes each person's own name
        why = check_recipient(r, channel, cfg)
        if why:
            results.append(DeliveryResult(r.name, channel, (r.email if channel == EMAIL else r.phone) or "", False, why))
        elif channel == EMAIL:
            results.append(send_email(cfg.email, r.name, r.email, (subject or "").strip() or "Message from GreenGrow Farm",
                                      personal, smtp_factory))
        else:
            results.append(send_whatsapp(cfg.whatsapp, r.name, r.phone, personal, http_post))
        if progress:
            progress(i + 1, len(recipients), results[-1])
    return results


if __name__ == "__main__":      # python -m app.services.messaging you@example.com   -> sends a real test e-mail
    import sys

    _cfg = MessagingConfig.load()
    _res = send_test_email(_cfg.email, sys.argv[1] if len(sys.argv) > 1 else None)
    print(("SENT to " if _res.ok else "FAILED for ") + f"{_res.target}: {_res.detail}")
    sys.exit(0 if _res.ok else 1)
