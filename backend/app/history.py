import sqlite3
import threading
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

_SCHEMA = """
CREATE TABLE IF NOT EXISTS downloads (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at       TEXT NOT NULL,   -- horário de São Paulo, 'AAAA-MM-DD HH:MM:SS'
    finished_at      TEXT NOT NULL,
    url              TEXT NOT NULL,
    video_id         TEXT,
    title            TEXT,
    duration_seconds REAL,
    size_bytes       INTEGER,
    status           TEXT NOT NULL,   -- COMPLETED | FAILED
    error            TEXT,
    elapsed_seconds  REAL NOT NULL,   -- tempo total de download + conversão
    batch_id         TEXT
);
CREATE INDEX IF NOT EXISTS idx_downloads_started_at ON downloads(started_at);
"""

COLUMNS = [
    "id", "started_at", "finished_at", "url", "video_id", "title", "duration_seconds",
    "size_bytes", "status", "error", "elapsed_seconds", "batch_id",
]


@dataclass
class DownloadRecord:
    started_at: datetime
    finished_at: datetime
    url: str
    status: str
    elapsed_seconds: float
    video_id: str | None = None
    title: str | None = None
    duration_seconds: float | None = None
    size_bytes: int | None = None
    error: str | None = None
    batch_id: str | None = None


class HistoryStore:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30)
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def add(self, record: DownloadRecord) -> None:
        row = asdict(record)
        for key in ("started_at", "finished_at"):
            row[key] = row[key].strftime("%Y-%m-%d %H:%M:%S")
        cols = ", ".join(row)
        marks = ", ".join(f":{k}" for k in row)
        with self._lock, self._connect() as conn:
            conn.execute(f"INSERT INTO downloads ({cols}) VALUES ({marks})", row)

    @staticmethod
    def _range_where(start: date | None, end: date | None) -> tuple[str, tuple]:
        clauses, params = [], []
        if start is not None:
            clauses.append("started_at >= ?")
            params.append(f"{start.isoformat()} 00:00:00")
        if end is not None:
            clauses.append("started_at < ?")
            params.append(f"{(end + timedelta(days=1)).isoformat()} 00:00:00")
        return (" WHERE " + " AND ".join(clauses)) if clauses else "", tuple(params)

    def count(self, start: date | None = None, end: date | None = None) -> int:
        where, params = self._range_where(start, end)
        with self._connect() as conn:
            return conn.execute(f"SELECT COUNT(*) FROM downloads{where}", params).fetchone()[0]

    def delete(self, start: date | None = None, end: date | None = None) -> int:
        where, params = self._range_where(start, end)
        with self._lock, self._connect() as conn:
            return conn.execute(f"DELETE FROM downloads{where}", params).rowcount

    def dataframe(self, since: datetime | None = None) -> pd.DataFrame:
        query = "SELECT * FROM downloads"
        params: tuple = ()
        if since is not None:
            query += " WHERE started_at >= ?"
            params = (since.strftime("%Y-%m-%d %H:%M:%S"),)
        query += " ORDER BY started_at DESC, id DESC"

        with self._connect() as conn:
            df = pd.read_sql_query(query, conn, params=params)

        if df.empty:
            df = pd.DataFrame(columns=COLUMNS)
        for col in ("started_at", "finished_at"):
            df[col] = pd.to_datetime(df[col])
        return df
