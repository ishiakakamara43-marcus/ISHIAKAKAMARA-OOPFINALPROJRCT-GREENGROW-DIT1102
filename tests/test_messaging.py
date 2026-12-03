import smtplib
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import messaging as m


class _FakeSMTP:
    sent, refuse, fail_login = [], False, False

    def __init__(self, cfg=None):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def login(self, user, pw):
        if self.fail_login:
            raise smtplib.SMTPAuthenticationError(535, b"bad credentials")

    def send_message(self, msg):
        if self.refuse:
            return {msg["To"].split("<")[-1].strip(">"): (550, b"No such user")}
        _FakeSMTP.sent.append(msg)
        return {}


def _cfg(**kw):
    c = m.MessagingConfig()
    c.email.smtp_host, c.email.from_address = "smtp.test", "farm@test.com"
    c.whatsapp.access_token, c.whatsapp.phone_number_id = "tok", "123"
    return c


class ValidationTests(unittest.TestCase):
    def test_email(self):
        for good in ("a@b.com", "first.last+x@farm.co.uk"):
            self.assertTrue(m.validate_email(good))
        for bad in ("", None, "a@b", "a b@c.com", "@c.com", "a@@c.com"):
            self.assertFalse(m.validate_email(bad))

    def test_phone(self):
        self.assertEqual(m.normalize_phone("+232 76 123456"), "23276123456")
        self.assertEqual(m.normalize_phone("076123456", "232"), "23276123456")
        self.assertEqual(m.normalize_phone("0023276123456"), "23276123456")
        for bad in ("", None, "abc", "12", "+1"):
            self.assertIsNone(m.normalize_phone(bad, "232"))

    def test_check_recipient(self):
        cfg = _cfg()
        self.assertIn("no email", m.check_recipient(m.Recipient("A"), m.EMAIL, cfg))
        self.assertIn("invalid", m.check_recipient(m.Recipient("A", email="x"), m.EMAIL, cfg))
        self.assertIsNone(m.check_recipient(m.Recipient("A", email="a@b.com"), m.EMAIL, cfg))
        self.assertIn("no phone", m.check_recipient(m.Recipient("A"), m.WHATSAPP, cfg))
        self.assertIsNone(m.check_recipient(m.Recipient("A", phone="+23276123456"), m.WHATSAPP, cfg))


class SendTests(unittest.TestCase):
    def setUp(self):
        _FakeSMTP.sent, _FakeSMTP.refuse, _FakeSMTP.fail_login = [], False, False

    def test_email_success_personalised_and_skips_invalid(self):
        people = [m.Recipient("Amy", email="amy@x.com"), m.Recipient("Bob", email="nope"), m.Recipient("Cy")]
        res = m.send_messages(people, m.EMAIL, "Hi", "Hello {name}!", _cfg(), smtp_factory=_FakeSMTP)
        self.assertEqual([r.ok for r in res], [True, False, False])
        self.assertEqual(len(_FakeSMTP.sent), 1)
        self.assertIn("Hello Amy!", _FakeSMTP.sent[0].get_content())

    def test_email_failures_are_reported(self):
        _FakeSMTP.refuse = True
        r = m.send_messages([m.Recipient("Amy", email="amy@x.com")], m.EMAIL, "", "x", _cfg(), smtp_factory=_FakeSMTP)[0]
        self.assertFalse(r.ok)
        self.assertIn("550", r.detail)
        _FakeSMTP.refuse, _FakeSMTP.fail_login = False, True
        c = _cfg()
        c.email.username, c.email.password = "u", "pw"
        r = m.send_messages([m.Recipient("Amy", email="amy@x.com")], m.EMAIL, "", "x", c, smtp_factory=_FakeSMTP)[0]
        self.assertIn("login failed", r.detail)

    def test_whatsapp_text_and_template(self):
        calls = []

        def ok(url, headers, payload):
            calls.append((url, headers, payload))
            return 200, {"messages": [{"id": "wamid.1"}]}

        cfg = _cfg()
        r = m.send_messages([m.Recipient("Amy", phone="076123456")], m.WHATSAPP, "", "Hi {name}", cfg, http_post=ok)[0]
        self.assertTrue(r.ok)
        url, headers, payload = calls[0]
        self.assertTrue(url.endswith("/123/messages"))
        self.assertEqual(headers["Authorization"], "Bearer tok")
        self.assertEqual(payload["to"], "23276123456")
        self.assertEqual(payload["text"]["body"], "Hi Amy")
        cfg.whatsapp.template_name = "farm_notice"
        m.send_messages([m.Recipient("Amy", phone="076123456")], m.WHATSAPP, "", "a\nb", cfg, http_post=ok)
        self.assertEqual(calls[1][2]["type"], "template")
        self.assertEqual(calls[1][2]["template"]["components"][0]["parameters"][0]["text"], "a b")

    def test_whatsapp_api_error(self):
        def bad(url, headers, payload):
            return 400, {"error": {"message": "Re-engagement", "code": 131047}}

        r = m.send_messages([m.Recipient("Amy", phone="+23276123456")], m.WHATSAPP, "", "x", _cfg(), http_post=bad)[0]
        self.assertFalse(r.ok)
        self.assertIn("template_name", r.detail)

    def test_not_configured_and_empty_message(self):
        with self.assertRaises(m.MessagingError):
            m.send_messages([m.Recipient("A", email="a@b.com")], m.EMAIL, "", "x", m.MessagingConfig())
        with self.assertRaises(m.MessagingError):
            m.send_messages([m.Recipient("A", email="a@b.com")], m.EMAIL, "", "  ", _cfg())


class WhatsAppSetupTests(unittest.TestCase):
    TOKEN = "EAAB" + "x" * 40

    def test_format_checks(self):
        self.assertIsNone(m.check_whatsapp_credentials(self.TOKEN, "109876543210987"))
        self.assertIn("token", m.check_whatsapp_credentials("short", "109876543210987"))
        self.assertIn("digits", m.check_whatsapp_credentials(self.TOKEN, "+232 76 123456"))

    def test_verify_ok_and_bad_token(self):
        ok = lambda url, headers: (200, {"id": "1098765", "verified_name": "GreenGrow", "display_phone_number": "+232 76 000000"})
        good, text = m.verify_whatsapp(self.TOKEN, "109876543210987", http_get=ok)
        self.assertTrue(good)
        self.assertIn("GreenGrow", text)
        bad = lambda url, headers: (401, {"error": {"message": "Invalid OAuth access token", "code": 190}})
        good, text = m.verify_whatsapp(self.TOKEN, "109876543210987", http_get=bad)
        self.assertFalse(good)
        self.assertIn("expired", text)

    def test_save_keeps_other_sections_and_crlf(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "config.ini"
            p.write_bytes(b"[database]\r\nhost = h\r\npassword = pw\r\n\r\n[whatsapp]\r\naccess_token = \r\nphone_number_id = \r\ndefault_country_code = 232\r\n")
            m.save_whatsapp_config(self.TOKEN, "109876543210987", p)
            raw = p.read_bytes().decode()
            self.assertIn("\r\n", raw)
            self.assertNotIn("\r\r", raw)
            cfg = m.MessagingConfig.load(p)
            self.assertEqual((cfg.whatsapp.access_token, cfg.whatsapp.phone_number_id), (self.TOKEN, "109876543210987"))
            self.assertEqual(cfg.whatsapp.default_country_code, "232")
            self.assertEqual(cfg.whatsapp.problems() , [])
            from app.data.database import DatabaseConfig
            self.assertEqual(DatabaseConfig.load(p).password, "pw")
            with self.assertRaises(m.MessagingError):
                m.save_whatsapp_config("bad", "abc", p)

    def test_hello_world_template_has_no_variable(self):
        calls = []
        cfg = m.WhatsAppConfig(access_token="t" * 30, phone_number_id="123456", template_name="hello_world")
        m.send_whatsapp(cfg, "A", "+23276123456", "hi", http_post=lambda u, h, p: (calls.append(p) or (200, {"messages": [{"id": "1"}]})))
        self.assertNotIn("components", calls[0]["template"])


class ConfigTests(unittest.TestCase):
    def test_load_and_database_save_keeps_sections(self):
        from app.data.database import DatabaseConfig
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "config.ini"
            p.write_text("[database]\nhost=h\n[email]\nsmtp_host=smtp.x\nsmtp_port=465\nsecurity=ssl\n"
                         "[whatsapp]\naccess_token=t\nphone_number_id=9\n")
            DatabaseConfig(host="newhost").save(p)             # must not wipe [email] / [whatsapp]
            cfg = m.MessagingConfig.load(p)
            self.assertEqual((cfg.email.smtp_host, cfg.email.smtp_port, cfg.email.security), ("smtp.x", 465, "ssl"))
            self.assertEqual(cfg.whatsapp.phone_number_id, "9")
            self.assertEqual(DatabaseConfig.load(p).host, "newhost")


class _MiniSMTPHandler:
    """Tiny but real SMTP server (EHLO / AUTH PLAIN / MAIL / RCPT / DATA) used to test genuine socket delivery."""
    inbox: list = []
    users = {"farm@test.com": "app-pass"}


def _serve_smtp():
    import base64
    import socketserver
    import threading

    class H(socketserver.StreamRequestHandler):
        def _w(self, line):
            self.wfile.write((line + "\r\n").encode())

        def handle(self):
            self._w("220 test ESMTP")
            authed, rcpt, sender = False, [], ""
            while True:
                line = self.rfile.readline().decode().rstrip("\r\n")
                if not line:
                    return
                cmd = line.upper()
                if cmd.startswith("EHLO"):
                    self.wfile.write(b"250-test\r\n250 AUTH PLAIN\r\n")
                elif cmd.startswith("AUTH PLAIN"):
                    _, user, pw = base64.b64decode(line.split()[2]).decode().split("\0")
                    authed = _MiniSMTPHandler.users.get(user) == pw
                    self._w("235 ok" if authed else "535 5.7.8 bad credentials")
                elif cmd.startswith("MAIL FROM"):
                    sender = line.split(":", 1)[1].strip()
                    self._w("250 ok")
                elif cmd.startswith("RCPT TO"):
                    addr = line.split(":", 1)[1].strip().strip("<>")
                    if addr.startswith("nobody@"):
                        self._w("550 No such user")
                    else:
                        rcpt.append(addr)
                        self._w("250 ok")
                elif cmd == "DATA":
                    self._w("354 go")
                    data = []
                    while True:
                        ln = self.rfile.readline().decode()
                        if ln in (".\r\n", ".\n"):
                            break
                        data.append(ln)
                    _MiniSMTPHandler.inbox.append({"from": sender, "to": list(rcpt), "authed": authed, "data": "".join(data)})
                    rcpt = []
                    self._w("250 queued")
                elif cmd == "QUIT":
                    self._w("221 bye")
                    return
                else:
                    self._w("250 ok")

    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), H)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


class RealSmtpSocketTests(unittest.TestCase):
    """Sends through a real TCP SMTP conversation (no fake smtplib) to prove delivery works end to end."""

    @classmethod
    def setUpClass(cls):
        cls.srv = _serve_smtp()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        _MiniSMTPHandler.inbox = []
        c = m.MessagingConfig()
        c.email = m.EmailConfig(smtp_host="127.0.0.1", smtp_port=self.srv.server_address[1], security="none",
                                username="farm@test.com", password="app-pass", from_address="farm@test.com",
                                from_name="GreenGrow Farm")
        self.cfg = c

    def test_delivers_to_selected_people_with_login(self):
        people = [m.Recipient("Amy Farmer", email="amy@x.com"), m.Recipient("Bob Worker", email="bob@x.com")]
        res = m.send_messages(people, m.EMAIL, "Harvest", "Hello {name}, harvest starts Monday.", self.cfg)
        self.assertEqual([r.ok for r in res], [True, True], [r.detail for r in res])
        self.assertEqual([i["to"] for i in _MiniSMTPHandler.inbox], [["amy@x.com"], ["bob@x.com"]])
        self.assertTrue(all(i["authed"] for i in _MiniSMTPHandler.inbox))
        self.assertIn("Hello Bob Worker, harvest starts Monday.", _MiniSMTPHandler.inbox[1]["data"])
        self.assertIn("Subject: Harvest", _MiniSMTPHandler.inbox[0]["data"])

    def test_wrong_password_and_rejected_recipient_are_reported(self):
        self.cfg.email.password = "wrong"
        r = m.send_messages([m.Recipient("Amy", email="amy@x.com")], m.EMAIL, "", "x", self.cfg)[0]
        self.assertFalse(r.ok)
        self.assertIn("login failed", r.detail)
        self.cfg.email.password = "app-pass"
        r = m.send_messages([m.Recipient("Ghost", email="nobody@x.com")], m.EMAIL, "", "x", self.cfg)[0]
        self.assertFalse(r.ok)
        self.assertIn("550", r.detail)
        self.assertEqual(_MiniSMTPHandler.inbox, [])

    def test_unreachable_server_is_reported(self):
        self.cfg.email.smtp_port = 1          # nothing listens here
        r = m.send_messages([m.Recipient("Amy", email="amy@x.com")], m.EMAIL, "", "x", self.cfg)[0]
        self.assertFalse(r.ok)
        self.assertIn("Could not reach", r.detail)

    def test_send_test_email_defaults_to_sender(self):
        r = m.send_test_email(self.cfg.email)
        self.assertTrue(r.ok, r.detail)
        self.assertEqual(_MiniSMTPHandler.inbox[0]["to"], ["farm@test.com"])


class SecureEmailConfigTests(unittest.TestCase):
    def test_shipped_style_config_has_host_and_from_address(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "config.ini"
            p.write_text("[email]\nsmtp_host = smtp.gmail.com\nsmtp_port = 587\nsecurity = starttls\n"
                         "username = a@b.com\nfrom_address = a@b.com\npassword =\n")
            e = m.MessagingConfig.load(p).email
            self.assertEqual((e.smtp_host, e.from_address), ("smtp.gmail.com", "a@b.com"))
            self.assertTrue(any("password" in x for x in e.problems()))       # empty password is flagged, not sent
            import os
            os.environ["GREENGROW_SMTP_PASSWORD"] = "from-env"
            try:
                e = m.MessagingConfig.load(p).email
            finally:
                del os.environ["GREENGROW_SMTP_PASSWORD"]
            self.assertEqual((e.password, e.problems()), ("from-env", []))

    def test_insecure_or_mistyped_security_is_refused(self):
        e = m.EmailConfig(smtp_host="smtp.gmail.com", username="a@b.com", password="p", from_address="a@b.com", security="none")
        self.assertTrue(any("security" in x for x in e.problems()))
        e.security = "tls"                                                    # typo must not silently mean "plain text"
        self.assertTrue(any("security" in x for x in e.problems()))
        e.security = "starttls"
        self.assertEqual(e.problems(), [])
        local = m.EmailConfig(smtp_host="localhost", security="none", from_address="a@b.com")
        self.assertEqual(local.problems(), [])

    def test_starttls_is_negotiated_before_login_with_certificate_checking(self):
        calls = []

        class Rec:
            def __init__(self, host, port, timeout=None):
                calls.append(("connect", host, port))

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def starttls(self, context=None):
                calls.append(("starttls", context.verify_mode.name, context.check_hostname))

            def login(self, u, p):
                calls.append(("login", u))

            def send_message(self, msg):
                calls.append(("send",))
                return {}

        e = m.EmailConfig(smtp_host="smtp.gmail.com", username="a@b.com", password="p", from_address="a@b.com")
        orig = m.smtplib.SMTP
        m.smtplib.SMTP = Rec
        try:
            r = m.send_email(e, "Amy", "amy@x.com", "s", "b")
        finally:
            m.smtplib.SMTP = orig
        self.assertTrue(r.ok)
        self.assertEqual([c[0] for c in calls], ["connect", "starttls", "login", "send"])
        self.assertEqual(calls[1][1:], ("CERT_REQUIRED", True))


class GmailWhatsAppFixTests(unittest.TestCase):
    def test_gmail_app_password_spaces_and_port_mismatch_are_repaired(self):
        e = m.EmailConfig(smtp_host="smtp.gmail.com", smtp_port=465, security="starttls", username="a@gmail.com",
                          password="abcd efgh ijkl mnop", from_address="a@gmail.com")
        e.normalise()
        self.assertEqual((e.password, e.security), ("abcdefghijklmnop", "ssl"))
        e.smtp_port, e.security = 587, "ssl"
        e.normalise()
        self.assertEqual(e.security, "starttls")

    def test_example_values_are_reported_not_sent(self):
        e = m.EmailConfig(smtp_host="smtp.gmail.com", username="your.farm@gmail.com", password="x", from_address="your.farm@gmail.com")
        self.assertTrue(any("example" in x for x in e.problems()))
        self.assertTrue(m.WhatsAppConfig(access_token="CHANGE_ME", phone_number_id="CHANGE_ME").problems())

    def test_hello_world_uses_en_US_and_trunk_zero_is_dropped(self):
        calls = []
        cfg = m.WhatsAppConfig(access_token="t" * 30, phone_number_id="123456", template_name="hello_world")
        m.send_whatsapp(cfg, "A", "+23276123456", "hi", http_post=lambda u, h, p: (calls.append(p) or (200, {"messages": [{"id": "1"}]})))
        self.assertEqual(calls[0]["template"]["language"]["code"], "en_US")
        self.assertEqual(m.normalize_phone("+232 (0)76 123456", "232"), "23276123456")

    def test_failures_say_whether_a_retry_can_help(self):
        down = lambda u, h, p: (_ for _ in ()).throw(OSError("network unreachable"))
        r = m.send_whatsapp(m.WhatsAppConfig(access_token="t" * 30, phone_number_id="123456"), "A", "+23276123456", "x", http_post=down)
        self.assertTrue(r.retryable and r.offline)
        busy = lambda u, h, p: (503, {})
        self.assertTrue(m.send_whatsapp(m.WhatsAppConfig(access_token="t" * 30, phone_number_id="123456"), "A", "+23276123456", "x", http_post=busy).retryable)
        bad = lambda u, h, p: (401, {"error": {"code": 190, "message": "expired"}})
        self.assertFalse(m.send_whatsapp(m.WhatsAppConfig(access_token="t" * 30, phone_number_id="123456"), "A", "+23276123456", "x", http_post=bad).retryable)

    def test_save_email_config_keeps_other_sections(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "config.ini"
            p.write_bytes(b"[database]\r\npassword = pw\r\n[email]\r\nsmtp_host = smtp.gmail.com\r\n")
            m.save_email_config("farm@gmail.com", "abcd efgh ijkl mnop", path=p)
            c = m.MessagingConfig.load(p)
            self.assertEqual((c.email.username, c.email.password, c.email.from_address), ("farm@gmail.com", "abcdefghijklmnop", "farm@gmail.com"))
            self.assertEqual(c.email.problems(), [])
            self.assertIn(b"password = pw", p.read_bytes())


if __name__ == "__main__":
    unittest.main()
