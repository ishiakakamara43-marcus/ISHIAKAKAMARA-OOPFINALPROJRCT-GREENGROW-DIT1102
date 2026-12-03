"""Background retry of queued messages (see app/services/message_queue.py).

While GreenGrow is open it looks at the PostgreSQL ``message_queue`` table every 30 seconds.  Anything that is waiting
(no connection earlier, server busy, ...) is sent as soon as the connection is back.  Messages left over from an earlier
session are picked up a few seconds after start-up.  The work runs in a thread with its own database connection, so the
window never freezes.
"""
from __future__ import annotations

from PyQt6.QtCore import QObject, QThread, QTimer, pyqtSignal

from ..services import message_queue as mq
from ..services import messaging as msg


class _DrainThread(QThread):
    delivered = pyqtSignal(int)

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self._db = db

    def run(self) -> None:
        worker = None
        try:
            worker = mq.open_worker_db(self._db)
            outcomes = mq.MessageQueue(worker).process(msg.MessagingConfig.load())
            sent = sum(1 for o in outcomes if o.ok)
            if sent:
                self.delivered.emit(sent)
        except Exception:
            pass                          # offline / database busy: the messages stay saved and are tried again later
        finally:
            if worker is not None:
                try:
                    worker.close()
                except Exception:
                    pass


class QueueRetryService(QObject):
    INTERVAL_MS = 30_000
    FIRST_RUN_MS = 4_000

    delivered = pyqtSignal(int)

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self._db = db
        self._thread: _DrainThread | None = None
        self._timer = QTimer(self)
        self._timer.setInterval(self.INTERVAL_MS)
        self._timer.timeout.connect(self.tick)

    def start(self) -> None:
        try:
            mq.MessageQueue(self._db).ensure_table()
        except Exception:
            pass
        QTimer.singleShot(self.FIRST_RUN_MS, self.tick)
        self._timer.start()

    def tick(self) -> None:
        if self._thread is not None and self._thread.isRunning():
            return
        try:
            waiting = mq.MessageQueue(self._db).pending_count()
        except Exception:
            return                        # table not reachable right now
        if not waiting:
            return
        self._thread = _DrainThread(self._db, self)
        self._thread.delivered.connect(self.delivered)
        self._thread.start()

    def stop(self) -> None:
        self._timer.stop()
        if self._thread is not None and self._thread.isRunning():
            self._thread.wait(8000)
