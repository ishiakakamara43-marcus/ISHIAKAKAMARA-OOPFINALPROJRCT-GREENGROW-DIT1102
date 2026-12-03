"""Reliable message queue for Notify Workers / Notify Farmers.  Pure Python (no Qt) so it can be tested.

Every message is first SAVED in the PostgreSQL table ``message_queue`` and only then delivered.  So nothing is lost
if the internet is down, the mail/WhatsApp service is busy, or the application is closed in the middle of sending:

    Pending  -> waiting to be sent (or to be retried)
    Sending  -> claimed by one sender right now (a crashed sender's claim is released after 5 minutes)
    Sent     -> the mail server / WhatsApp accepted it
    Failed   -> will never succeed (wrong password, bad address, rejected) or gave up after too many tries / 72 h

Retry rules
* "Could not connect" (no internet, DNS, timeout) never uses up a retry: the message simply waits and is sent
  as soon as the connection is back (the app checks every 30 seconds).
* Temporary server answers (SMTP 4xx, HTTP 5xx / 429, WhatsApp rate limits) are retried after 1 min, 5 min, 15 min,
  1 h, 4 h, then 12 h, up to ``MAX_ATTEMPTS`` tries.
* Permanent answers (535 login refused, 550 no such user, invalid token ...) are marked Failed at once.
"""
from __future__ import annotations

import socket
from dataclasses import dataclass
from datetime import datetime, timedelta

from . import messaging as msg

MAX_ATTEMPTS = 6
EXPIRE_AFTER = timedelta(hours=72)
STALE_CLAIM = timedelta(minutes=5)
OFFLINE_RECHECK = timedelta(seconds=30)
BACKOFF_SECONDS = (60, 300, 900, 3600, 4 * 3600, 12 * 3600)

PENDING, SENDING, SENT, FAILED = "Pending", "Sending", "Sent", "Failed"

QUEUE_DDL = """
CREATE TABLE IF NOT EXISTS message_queue (
    id              SERIAL PRIMARY KEY,
    created_at      TIMESTAMP    NOT NULL DEFAULT NOW(),
    created_by      VARCHAR(60),
    audience        VARCHAR(30),
    person_id       INTEGER,
    recipient_name  VARCHAR(160) NOT NULL,
    channel         VARCHAR(20)  NOT NULL CHECK (channel IN ('Email','WhatsApp')),
    target          VARCHAR(254) NOT NULL,
    subject         VARCHAR(300),
    body            TEXT         NOT NULL,
    status          VARCHAR(20)  NOT NULL DEFAULT 'Pending' CHECK (status IN ('Pending','Sending','Sent','Failed')),
    attempts        INTEGER      NOT NULL DEFAULT 0,
    next_attempt_at TIMESTAMP    NOT NULL DEFAULT NOW(),
    last_attempt_at TIMESTAMP,
    sent_at         TIMESTAMP,
    last_error      TEXT
);
CREATE INDEX IF NOT EXISTS idx_message_queue_due ON message_queue(status, next_attempt_at);
"""


@dataclass
class Outcome:
    """What the person sees for one recipient: state is Sent, Queued (will be retried) or Failed."""
    queue_id: int | None
    recipient: str
    channel: str
    target: str
    state: str
    detail: str

    @property
    def ok(self) -> bool:
        return self.state == "Sent"


def can_connect(channel: str, cfg: msg.MessagingConfig, timeout: float = 5.0) -> bool:
    """Cheap reachability probe: can we open a TCP connection to the service this channel uses?"""
    host, port = ((cfg.email.smtp_host, cfg.email.smtp_port) if channel == msg.EMAIL
                  else ("graph.facebook.com", 443))
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def open_worker_db(db):
    """A second, private connection for background threads (a psycopg2 connection must not be shared by threads)."""
    from ..data.database import Database
    worker = Database(db.config)
    worker.connect()
    return worker


class MessageQueue:
    def __init__(self, db, clock=datetime.now):
        self.db = db
        self._now = clock

    # ------------------------------------------------------------------ storage
    def ensure_table(self) -> None:
        self.db.execute(QUEUE_DDL)

    def enqueue(self, recipients: list[msg.Recipient], channel: str, subject: str, body: str, cfg: msg.MessagingConfig,
                created_by: str = "", audience: str = "", person_ids: dict[str, int] | None = None
                ) -> tuple[list[int], list[Outcome]]:
        """Save one row per reachable recipient.  Returns (queue ids, outcomes for people who cannot be contacted)."""
        if channel not in msg.CHANNELS:
            raise msg.MessagingError("Choose Email or WhatsApp.")
        if not (body or "").strip():
            raise msg.MessagingError("Please write a message first.")
        self.ensure_table()
        now, ids, skipped = self._now(), [], []
        subject = (subject or "").strip() or "Message from GreenGrow Farm"
        for r in recipients:
            why = msg.check_recipient(r, channel, cfg)
            if why:
                skipped.append(Outcome(None, r.name, channel, (r.email if channel == msg.EMAIL else r.phone) or "",
                                       FAILED, why))
                continue
            target = r.email.strip() if channel == msg.EMAIL else msg.normalize_phone(r.phone, cfg.whatsapp.default_country_code)
            rows = self.db.execute(
                "INSERT INTO message_queue (created_at, created_by, audience, person_id, recipient_name, channel, target, "
                "subject, body, status, attempts, next_attempt_at) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'Pending', 0, %s) RETURNING id",
                (now, created_by[:60] or None, audience[:30] or None, (person_ids or {}).get(r.name), r.name[:160],
                 channel, target, subject[:300], body.replace("{name}", r.name), now))
            ids.append(rows[0]["id"])
        return ids, skipped

    def counts(self) -> dict[str, int]:
        rows = self.db.execute("SELECT status, COUNT(*) AS n FROM message_queue GROUP BY status")
        return {r["status"]: int(r["n"]) for r in rows}

    def pending_count(self) -> int:
        c = self.counts()
        return c.get(PENDING, 0) + c.get(SENDING, 0)

    # ------------------------------------------------------------------ delivery
    def process(self, cfg: msg.MessagingConfig | None = None, ids: list[int] | None = None, progress=None,
                probe=can_connect, smtp_factory=None, http_post=None) -> list[Outcome]:
        """Try to deliver every message that is due (or only *ids*).  Never raises for a delivery problem."""
        cfg = cfg or msg.MessagingConfig.load()
        self.ensure_table()
        now = self._now()
        self.db.execute("UPDATE message_queue SET status='Pending' WHERE status='Sending' AND last_attempt_at < %s",
                        (now - STALE_CLAIM,))
        self.db.execute("UPDATE message_queue SET status='Failed', last_error=%s WHERE status='Pending' AND created_at < %s",
                        (f"Gave up: not delivered within {int(EXPIRE_AFTER.total_seconds() // 3600)} hours", now - EXPIRE_AFTER))
        sql = "SELECT * FROM message_queue WHERE status='Pending' AND next_attempt_at <= %s"
        params: list = [now]
        if ids is not None:
            if not ids:
                return []
            sql += " AND id IN (" + ",".join(["%s"] * len(ids)) + ")"
            params += list(ids)
        due = self.db.execute(sql + " ORDER BY id", tuple(params))

        outcomes: list[Outcome] = []

        def report(o: Outcome) -> None:
            outcomes.append(o)
            if progress:
                progress(len(outcomes), len(due), o)

        reachable: dict[str, bool] = {}
        for row in due:
            ch = row["channel"]
            if cfg.problems(ch):                      # nothing can be sent until the set-up is fixed: keep waiting
                self._waiting(row, cfg.setup_hint(ch), now)
                report(Outcome(row["id"], row["recipient_name"], ch, row["target"], "Queued", cfg.setup_hint(ch)))
                continue
            if ch not in reachable:
                reachable[ch] = bool(probe(ch, cfg))
            if not reachable[ch]:
                text = "No connection - saved and will be sent automatically when the connection is back"
                self._waiting(row, text, now)
                report(Outcome(row["id"], row["recipient_name"], ch, row["target"], "Queued", text))
                continue
            claimed = self.db.execute("UPDATE message_queue SET status='Sending', last_attempt_at=%s "
                                      "WHERE id=%s AND status='Pending' RETURNING id", (now, row["id"]))
            if not claimed:                           # another sender took it
                continue
            if ch == msg.EMAIL:
                res = msg.send_email(cfg.email, row["recipient_name"], row["target"], row["subject"] or "", row["body"],
                                     smtp_factory)
            else:
                res = msg.send_whatsapp(cfg.whatsapp, row["recipient_name"], row["target"], row["body"], http_post)
            report(self._record(row, res, now))
        return outcomes

    def _waiting(self, row: dict, text: str, now: datetime) -> None:
        self.db.execute("UPDATE message_queue SET last_error=%s, next_attempt_at=%s WHERE id=%s",
                        (text, now + OFFLINE_RECHECK, row["id"]))

    def _record(self, row: dict, res: msg.DeliveryResult, now: datetime) -> Outcome:
        qid, tries = row["id"], int(row["attempts"] or 0)
        who = (qid, row["recipient_name"], row["channel"], res.target or row["target"])
        if res.ok:
            self.db.execute("UPDATE message_queue SET status='Sent', attempts=%s, sent_at=%s, last_error=NULL WHERE id=%s",
                            (tries + 1, now, qid))
            return Outcome(*who, "Sent", res.detail)
        if res.offline:                                # connection dropped mid-send: does not use up a retry
            self.db.execute("UPDATE message_queue SET status='Pending', last_error=%s, next_attempt_at=%s WHERE id=%s",
                            (res.detail, now + OFFLINE_RECHECK, qid))
            return Outcome(*who, "Queued", res.detail + " - will retry automatically")
        tries += 1
        if res.retryable and tries < MAX_ATTEMPTS:
            wait = BACKOFF_SECONDS[min(tries - 1, len(BACKOFF_SECONDS) - 1)]
            self.db.execute("UPDATE message_queue SET status='Pending', attempts=%s, last_error=%s, next_attempt_at=%s "
                            "WHERE id=%s", (tries, res.detail, now + timedelta(seconds=wait), qid))
            return Outcome(*who, "Queued", f"{res.detail} - will retry in {_human(wait)}")
        detail = res.detail + (f" - gave up after {tries} tries" if res.retryable else "")
        self.db.execute("UPDATE message_queue SET status='Failed', attempts=%s, last_error=%s WHERE id=%s",
                        (tries, detail, qid))
        return Outcome(*who, "Failed", detail)


def _human(seconds: int) -> str:
    return f"{seconds // 3600} h" if seconds >= 3600 else f"{max(1, seconds // 60)} min"
