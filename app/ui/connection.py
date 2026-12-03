"""Dialog where the user enters PostgreSQL settings, tests them and prepares the database."""
from __future__ import annotations

from PyQt6.QtWidgets import (
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from ..data.database import ROOT, Database, DatabaseConfig
from .icons import make_pixmap


class ConnectionDialog(QDialog):
    def __init__(self, config: DatabaseConfig, message: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle("GreenGrow - PostgreSQL Connection")
        self.setMinimumWidth(490)
        self.config = config

        header = QFrame()
        header.setStyleSheet(
            "QFrame { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #14532D, stop:1 #169B46); "
            "border-radius: 12px; }"
        )
        hl = QHBoxLayout(header)
        hl.setContentsMargins(14, 12, 14, 12)
        ic = QLabel()
        ic.setPixmap(make_pixmap("leaf", 34, "#FFFFFF"))
        ic.setStyleSheet("background: transparent;")
        ht = QLabel(
            "<b style='color:#FFFFFF;font-size:13pt;'>GreenGrow Database Setup</b><br>"
            "<span style='color:#DDF7E4;font-size:8.5pt;'>Connect to your local or remote PostgreSQL server</span>"
        )
        ht.setStyleSheet("background: transparent;")
        hl.addWidget(ic)
        hl.addWidget(ht, 1)

        intro = QLabel("Enter the settings of the PostgreSQL database you created in pgAdmin.")
        intro.setWordWrap(True)
        intro.setObjectName("muted")

        self.host = QLineEdit(config.host)
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(config.port)
        self.dbname = QLineEdit(config.dbname)
        self.user = QLineEdit(config.user)
        self.password = QLineEdit(config.password)
        self.password.setEchoMode(QLineEdit.EchoMode.Password)

        form = QFormLayout()
        form.setSpacing(8)
        for text, w in (("Host", self.host), ("Port", self.port), ("Database", self.dbname),
                        ("User", self.user), ("Password", self.password)):
            form.addRow(text, w)

        self.note = QLabel(message)
        self.note.setWordWrap(True)
        self.note.setStyleSheet("color:#C93636; font-weight:600;")
        if not message:
            self.note.hide()

        test = QPushButton("Test connection")
        schema = QPushButton("Create tables")
        sample = QPushButton("Load sample data")
        test.clicked.connect(self.test)
        schema.clicked.connect(lambda: self.run_sql("schema.sql", "All GreenGrow tables created/verified."))
        sample.clicked.connect(lambda: self.run_sql("sample_data.sql", "Demo data & default user accounts loaded."))
        tools = QHBoxLayout()
        for b in (test, schema, sample):
            tools.addWidget(b)

        connect = QPushButton("Save && Connect")
        connect.setObjectName("primary")
        connect.setDefault(True)
        connect.clicked.connect(self.accept_settings)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        bottom = QHBoxLayout()
        bottom.addStretch()
        bottom.addWidget(cancel)
        bottom.addWidget(connect)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)
        layout.addWidget(header)
        layout.addWidget(intro)
        layout.addLayout(form)
        layout.addWidget(self.note)
        layout.addLayout(tools)
        layout.addLayout(bottom)

    def _read(self) -> DatabaseConfig:
        return DatabaseConfig(
            self.host.text().strip(),
            self.port.value(),
            self.dbname.text().strip(),
            self.user.text().strip(),
            self.password.text(),
        )

    def _open(self):
        db = Database(self._read())
        db.connect()
        return db

    def test(self):
        try:
            self._open().close()
            QMessageBox.information(self, "Connected", "PostgreSQL connection successful.")
        except Exception as exc:
            QMessageBox.critical(self, "Connection failed", str(exc))

    def run_sql(self, filename, done):
        try:
            db = self._open()
            db.run_script(ROOT / "database" / filename)
            db.close()
            QMessageBox.information(self, "Done", done)
        except Exception as exc:
            QMessageBox.critical(self, "Database error", str(exc))

    def accept_settings(self):
        self.config = self._read()
        self.config.save()
        self.accept()
