"""
SQLite-based lightweight storage for historical market data.

Goals:
- Simple: single file DB under data/market.db
- Fast enough: WAL mode + tuned pragmas + batched upserts
- Thread-safe: allow writes from WS thread via a lock
"""

from __future__ import annotations

import os
import sqlite3
import threading
from typing import Iterable, List, Optional, Tuple, Dict


class MarketDB:
    def __init__(self, path: str):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        # check_same_thread=False to allow writes from WS thread
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.execute("PRAGMA journal_mode=WAL;")
        self.conn.execute("PRAGMA synchronous=NORMAL;")
        self.conn.execute("PRAGMA temp_store=MEMORY;")
        self.conn.execute("PRAGMA cache_size=-200000;")  # ~200MB cache
        self.lock = threading.Lock()
        self._init_schema()

    def close(self):
        try:
            self.conn.close()
        except Exception:
            pass

    def _init_schema(self):
        with self.conn:
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS klines (
                    market      TEXT    NOT NULL,
                    symbol      TEXT    NOT NULL,
                    interval    TEXT    NOT NULL,
                    ts          INTEGER NOT NULL,
                    open        REAL,
                    high        REAL,
                    low         REAL,
                    close       REAL,
                    volume      REAL,
                    is_closed   INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (symbol, interval, ts)
                )
                """
            )
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_klines_sym_int_ts ON klines(symbol, interval, ts DESC);")

    def upsert_kline(self, market: str, symbol: str, interval: str, ts_ms: int,
                      o: float, h: float, l: float, c: float, v: float, is_closed: bool):
        sql = (
            "INSERT INTO klines(market,symbol,interval,ts,open,high,low,close,volume,is_closed) "
            "VALUES(?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(symbol,interval,ts) DO UPDATE SET open=excluded.open, high=excluded.high, "
            "low=excluded.low, close=excluded.close, volume=excluded.volume, is_closed=excluded.is_closed"
        )
        with self.lock:
            self.conn.execute(sql, (market, symbol, interval, ts_ms, o, h, l, c, v, 1 if is_closed else 0))
            self.conn.commit()

    def upsert_klines_bulk(self, rows: Iterable[Tuple[str, str, str, int, float, float, float, float, float, bool]]):
        sql = (
            "INSERT INTO klines(market,symbol,interval,ts,open,high,low,close,volume,is_closed) "
            "VALUES(?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(symbol,interval,ts) DO UPDATE SET open=excluded.open, high=excluded.high, "
            "low=excluded.low, close=excluded.close, volume=excluded.volume, is_closed=excluded.is_closed"
        )
        with self.lock:
            self.conn.executemany(sql, [
                (m, s, i, t, o, h, l, c, v, 1 if ic else 0) for (m, s, i, t, o, h, l, c, v, ic) in rows
            ])
            self.conn.commit()

    def query_klines(self, symbol: str, interval: str, limit: int = 500) -> List[Tuple[int, float, float, float, float, float, int]]:
        sql = (
            "SELECT ts, open, high, low, close, volume, is_closed FROM klines "
            "WHERE symbol=? AND interval=? ORDER BY ts DESC LIMIT ?"
        )
        with self.lock:
            cur = self.conn.execute(sql, (symbol, interval, limit))
            rows = cur.fetchall()
        return rows[::-1]  # return ascending by ts

