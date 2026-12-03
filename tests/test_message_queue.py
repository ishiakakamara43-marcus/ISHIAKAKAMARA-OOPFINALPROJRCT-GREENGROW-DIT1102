"""Queue behaviour: persisted messages, offline waiting, retry with back-off, permanent failures, crash recovery.

PostgreSQL is replaced by SQLite through a tiny shim that accepts the same SQL (%s placeholders, SERIAL, NOW(), RETURNING),
so the queue logic - not the database engine - is what is exercised here.
"""
import smtplib
import sqlite3
import sys
import unittest
import urllib.error
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import message_queue as q
from app.services import messaging as m

sqlite3.register_adapter(datetime, lambda d: d.isoformat(" "))


class SqliteShim:
    def __init__(self):
        self.con = sqlite3.connect(":memory:", check_same_thread=False)
        self.con.row_factory = sqlite3.Row

    def execute(self, sql, params=None):
        sql = (sql.replace("SERIAL PRIMARY KEY", "INTEGER PRIMARY KEY AUTOINCREMENT")
               .replace("DEFAULT NOW()", "DEFAULT CURRENT_TIMESTAMP").replace("%s", "?"))
        if params is None and sql.count(";") > 1:
            self.con.executescript(sql)
            return []
        cur = self.con.execute(sql, params or ())
        rows = [dict(r) for r in cur.fetchall()] if cur.description else []
        self.con.commit()
        return rows


class Clock:
    def __init__(self):
        self.t = datetime(2026, 12, 1, 9, 0, 0)

    def __call__(self):
        return self.t

    def advance(self, **kw):
        self.t += timedelta(**kw)


def cfg():
    c = m.MessagingConfig()
    c.email = m.EmailConfig(smtp_host="smtp.test", smtp_port=587, username="farm@test.com", password="apppassword1234",
                            from_address="farm@test.com")
    c.whatsapp = m.WhatsAppConfig(access_token="t" * 30, phone_number_id="123456")
    return c


class FakeSMTP:
    """Behaviour is chosen per test through class attributes."""
    mode, sent = "ok", []

    def __init__(self, c=None):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def login(self, u, p):
        if FakeSMTP.mode == "auth":
            raise smtplib.SMTPAuthenticationError(535, b"5.7.8 bad")
        if FakeSMTP.mode == "temp":
            raise smtplib.SMTPResponseException(421, b"4.7.0 try later")

    def send_message(self, message):
        FakeSMTP.sent.append(message)
        return {}


def online(ch, c):
    return True


def offline(ch, c):
    return False


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.db, self.clock = SqliteShim(), Clock()
        self.mq = q.MessageQueue(self.db, self.clock)
        FakeSMTP.mode, FakeSMTP.sent = "ok", []
        self.amy = m.Recipient("Amy", email="amy@x.com", phone="076123456")

    def status(self, qid=1):
        return self.db.execute("SELECT * FROM message_queue WHERE id=%s", (qid,))[0]

    def test_enqueue_saves_rows_and_skips_unreachable_people(self):
        ids, skipped = self.mq.enqueue([self.amy, m.Recipient("Bob"), m.Recipient("Cy", email="bad")], m.EMAIL,
                                       "Hi", "Hello {name}", cfg(), created_by="admin", audience="Workers")
        self.assertEqual(ids, [1])
        self.assertEqual([(s.recipient, s.state) for s in skipped], [("Bob", "Failed"), ("Cy", "Failed")])
        row = self.status()
        self.assertEqual((row["status"], row["body"], row["target"], row["attempts"]), ("Pending", "Hello Amy", "amy@x.com", 0))

    def test_success(self):
        ids, _ = self.mq.enqueue([self.amy], m.EMAIL, "s", "b", cfg())
        out = self.mq.process(cfg(), ids, probe=online, smtp_factory=FakeSMTP)
        self.assertEqual([o.state for o in out], ["Sent"])
        self.assertEqual(self.status()["status"], "Sent")
        self.assertEqual(len(FakeSMTP.sent), 1)
        self.assertEqual(self.mq.process(cfg(), probe=online, smtp_factory=FakeSMTP), [])      # nothing is sent twice
        self.assertEqual(len(FakeSMTP.sent), 1)

    def test_offline_message_waits_without_using_retries_then_sends_when_back(self):
        ids, _ = self.mq.enqueue([self.amy], m.EMAIL, "s", "b", cfg())
        for _ in range(10):                                   # a long outage: many failed checks
            out = self.mq.process(cfg(), probe=offline, smtp_factory=FakeSMTP)
            self.clock.advance(seconds=31)
        self.assertEqual(out[0].state, "Queued")
        self.assertEqual((self.status()["status"], self.status()["attempts"]), ("Pending", 0))
        self.assertEqual(FakeSMTP.sent, [])
        out = self.mq.process(cfg(), probe=online, smtp_factory=FakeSMTP)                         # connection returns
        self.assertEqual([o.state for o in out], ["Sent"])
        self.assertEqual(self.status()["status"], "Sent")

    def test_temporary_server_error_is_retried_with_backoff(self):
        self.mq.enqueue([self.amy], m.EMAIL, "s", "b", cfg())
        FakeSMTP.mode = "temp"
        out = self.mq.process(cfg(), probe=online, smtp_factory=FakeSMTP)
        self.assertEqual(out[0].state, "Queued")
        self.assertIn("retry in 1 min", out[0].detail)
        self.assertEqual(self.mq.process(cfg(), probe=online, smtp_factory=FakeSMTP), [])         # not due yet
        self.clock.advance(seconds=61)
        FakeSMTP.mode = "ok"
        self.assertEqual([o.state for o in self.mq.process(cfg(), probe=online, smtp_factory=FakeSMTP)], ["Sent"])
        self.assertEqual(self.status()["attempts"], 2)

    def test_gives_up_after_max_attempts(self):
        self.mq.enqueue([self.amy], m.EMAIL, "s", "b", cfg())
        FakeSMTP.mode = "temp"
        for _ in range(q.MAX_ATTEMPTS):
            self.mq.process(cfg(), probe=online, smtp_factory=FakeSMTP)
            self.clock.advance(hours=13)
        row = self.status()
        self.assertEqual(row["status"], "Failed")
        self.assertIn("gave up", row["last_error"])

    def test_permanent_error_fails_immediately(self):
        self.mq.enqueue([self.amy], m.EMAIL, "s", "b", cfg())
        FakeSMTP.mode = "auth"
        out = self.mq.process(cfg(), probe=online, smtp_factory=FakeSMTP)
        self.assertEqual(out[0].state, "Failed")
        self.assertEqual(self.status()["status"], "Failed")
        self.clock.advance(days=1)
        self.assertEqual(self.mq.process(cfg(), probe=online, smtp_factory=FakeSMTP), [])

    def test_crashed_sender_claim_is_released_and_old_messages_expire(self):
        self.mq.enqueue([self.amy], m.EMAIL, "s", "b", cfg())
        self.db.execute("UPDATE message_queue SET status='Sending', last_attempt_at=%s", (self.clock(),))
        self.assertEqual(self.mq.process(cfg(), probe=online, smtp_factory=FakeSMTP), [])        # still claimed
        self.clock.advance(minutes=6)
        self.assertEqual([o.state for o in self.mq.process(cfg(), probe=online, smtp_factory=FakeSMTP)], ["Sent"])
        self.mq.enqueue([self.amy], m.EMAIL, "s", "b", cfg())
        self.clock.advance(hours=73)
        self.mq.process(cfg(), probe=offline)
        self.assertEqual(self.status(2)["status"], "Failed")

    def test_unconfigured_channel_keeps_messages_waiting(self):
        self.mq.enqueue([self.amy], m.EMAIL, "s", "b", cfg())
        out = self.mq.process(m.MessagingConfig(), probe=online, smtp_factory=FakeSMTP)
        self.assertEqual(out[0].state, "Queued")
        self.assertEqual(self.status()["status"], "Pending")

    def test_whatsapp_retry_and_permanent(self):
        ids, _ = self.mq.enqueue([self.amy], m.WHATSAPP, "", "hi", cfg())
        responses = iter([(500, {}), (200, {"messages": [{"id": "wamid.1"}]})])
        post = lambda u, h, p: next(responses)
        self.assertEqual(self.mq.process(cfg(), ids, probe=online, http_post=post)[0].state, "Queued")
        self.clock.advance(seconds=61)
        self.assertEqual(self.mq.process(cfg(), ids, probe=online, http_post=post)[0].state, "Sent")
        ids, _ = self.mq.enqueue([self.amy], m.WHATSAPP, "", "hi", cfg())
        bad = lambda u, h, p: (400, {"error": {"code": 131047, "message": "Re-engagement"}})
        self.assertEqual(self.mq.process(cfg(), ids, probe=online, http_post=bad)[0].state, "Failed")

    def test_whatsapp_connection_drop_mid_send_is_not_a_failure(self):
        ids, _ = self.mq.enqueue([self.amy], m.WHATSAPP, "", "hi", cfg())

        def drop(u, h, p):
            raise urllib.error.URLError("network unreachable")

        out = self.mq.process(cfg(), ids, probe=online, http_post=drop)
        self.assertEqual(out[0].state, "Queued")
        self.assertEqual(self.status()["attempts"], 0)


class RealSocketOutageTests(unittest.TestCase):
    """Real TCP: the mail server is down when the message is queued, then comes up; the queued mail is delivered."""

    def test_outage_then_recovery_over_real_smtp(self):
        import socket
        from tests.test_messaging import _MiniSMTPHandler, _serve_smtp
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()                                              # a port with nothing listening = "internet down"
        c = m.MessagingConfig()
        c.email = m.EmailConfig(smtp_host="127.0.0.1", smtp_port=port, security="none", username="farm@test.com",
                                password="app-pass", from_address="farm@test.com")
        db, clock = SqliteShim(), Clock()
        mq = q.MessageQueue(db, clock)
        _MiniSMTPHandler.inbox = []
        ids, _ = mq.enqueue([m.Recipient("Amy", email="amy@x.com")], m.EMAIL, "Harvest", "Hello {name}", c)
        out = mq.process(c, ids)                               # real can_connect probe
        self.assertEqual(out[0].state, "Queued")
        self.assertEqual(_MiniSMTPHandler.inbox, [])
        real = _serve_smtp()                                   # server comes up on its own port ...
        c.email.smtp_port = real.server_address[1]             # ... and the config points at it
        clock.advance(seconds=31)
        out = mq.process(c)
        real.shutdown()
        real.server_close()
        self.assertEqual([o.state for o in out], ["Sent"], [o.detail for o in out])
        self.assertEqual(_MiniSMTPHandler.inbox[0]["to"], ["amy@x.com"])
        self.assertIn("Hello Amy", _MiniSMTPHandler.inbox[0]["data"])


if __name__ == "__main__":
    unittest.main()
