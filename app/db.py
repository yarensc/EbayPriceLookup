import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path


def stamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path

    def connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def init(self) -> None:
        connection = self.connect()
        try:
            with connection:
                connection.execute("PRAGMA journal_mode=WAL")
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS scans (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        code TEXT NOT NULL,
                        code_type TEXT NOT NULL,
                        title TEXT,
                        author TEXT,
                        cover_url TEXT,
                        scanned_at TEXT NOT NULL,
                        list_price REAL,
                        list_currency TEXT,
                        match_type TEXT NOT NULL,
                        listing_title TEXT,
                        listing_url TEXT,
                        listing_condition TEXT,
                        sold_status TEXT NOT NULL,
                        sold_price REAL,
                        sold_currency TEXT
                    )
                    """
                )
                connection.execute("CREATE INDEX IF NOT EXISTS scans_code_time ON scans (code, scanned_at)")
        finally:
            connection.close()

    def insert(self, row: dict) -> dict:
        columns = [
            "code",
            "code_type",
            "title",
            "author",
            "cover_url",
            "scanned_at",
            "list_price",
            "list_currency",
            "match_type",
            "listing_title",
            "listing_url",
            "listing_condition",
            "sold_status",
            "sold_price",
            "sold_currency",
        ]
        connection = self.connect()
        try:
            with connection:
                cursor = connection.execute(
                    f"INSERT INTO scans ({', '.join(columns)}) VALUES ({', '.join('?' for _ in columns)})",
                    [row.get(column) for column in columns],
                )
                saved = connection.execute("SELECT * FROM scans WHERE id = ?", (cursor.lastrowid,)).fetchone()
            return dict(saved)
        finally:
            connection.close()

    def latest_within(self, code: str, *, now: datetime, hours: int) -> dict | None:
        cutoff = stamp(now - timedelta(hours=hours))
        connection = self.connect()
        try:
            row = connection.execute(
                """
                SELECT * FROM scans
                WHERE code = ? AND scanned_at >= ?
                ORDER BY scanned_at DESC, id DESC
                LIMIT 1
                """,
                (code, cutoff),
            ).fetchone()
            return dict(row) if row else None
        finally:
            connection.close()

    def recent(self, limit: int) -> list[dict]:
        connection = self.connect()
        try:
            rows = connection.execute(
                "SELECT * FROM scans ORDER BY scanned_at DESC, id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            connection.close()

    def get(self, scan_id: int) -> dict | None:
        connection = self.connect()
        try:
            row = connection.execute("SELECT * FROM scans WHERE id = ?", (scan_id,)).fetchone()
            return dict(row) if row else None
        finally:
            connection.close()
