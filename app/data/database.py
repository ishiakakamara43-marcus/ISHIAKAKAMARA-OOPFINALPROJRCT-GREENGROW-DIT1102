"""PostgreSQL connection layer (psycopg2). No credentials are hard-coded."""
from __future__ import annotations

import configparser
import os
from dataclasses import dataclass, asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "config.ini"


@dataclass
class DatabaseConfig:
    host: str = "localhost"
    port: int = 5432
    dbname: str = "greengrow"
    user: str = "postgres"
    password: str = ""

    @classmethod
    def load(cls, path: Path = CONFIG_PATH) -> "DatabaseConfig":
        cfg = cls()
        parser = configparser.ConfigParser()
        if path.exists():
            parser.read(path)
            sec = parser["database"] if parser.has_section("database") else {}
            cfg = cls(sec.get("host", cfg.host), int(sec.get("port", cfg.port)),
                      sec.get("dbname", cfg.dbname), sec.get("user", cfg.user),
                      sec.get("password", cfg.password))
        # environment variables override the file
        cfg.host = os.getenv("GREENGROW_DB_HOST", cfg.host)
        cfg.port = int(os.getenv("GREENGROW_DB_PORT", cfg.port))
        cfg.dbname = os.getenv("GREENGROW_DB_NAME", cfg.dbname)
        cfg.user = os.getenv("GREENGROW_DB_USER", cfg.user)
        cfg.password = os.getenv("GREENGROW_DB_PASSWORD", cfg.password)
        return cfg

    def save(self, path: Path = CONFIG_PATH) -> None:
        parser = configparser.ConfigParser(interpolation=None)
        if path.exists():
            parser.read(path)          # keep other sections (e.g. [email], [whatsapp])
        parser["database"] = {k: str(v) for k, v in asdict(self).items()}
        with open(path, "w", encoding="utf-8") as fh:
            parser.write(fh)


class Database:
    """Thin wrapper around one psycopg2 connection."""

    def __init__(self, config: DatabaseConfig):
        self.config = config
        self._conn = None

    def connect(self) -> None:
        import psycopg2  # imported lazily so the models can be tested without it
        self._conn = psycopg2.connect(
            host=self.config.host, port=self.config.port, dbname=self.config.dbname,
            user=self.config.user, password=self.config.password, connect_timeout=5)

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def execute(self, sql: str, params=None) -> list[dict]:
        """Run one statement, commit, and return rows (if the statement returns any)."""
        from psycopg2.extras import RealDictCursor
        if self._conn is None:
            raise RuntimeError("Not connected to PostgreSQL.")
        with self._conn.cursor(cursor_factory=RealDictCursor) as cur:
            try:
                cur.execute(sql, params)
                rows = [dict(r) for r in cur.fetchall()] if cur.description else []
                self._conn.commit()
                return rows
            except Exception:
                self._conn.rollback()
                raise

    def run_script(self, path: Path) -> None:
        self.execute(Path(path).read_text(encoding="utf-8"))
