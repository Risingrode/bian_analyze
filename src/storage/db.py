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
import logging


class MarketDB:
    os.makedirs(os.path.dirname(path), exist_ok=True)
        # check_same_thread=False to allow writes from WS thread
        self.conn = sqlite3.connect(path, check_same_thread=False)
        
        # 应用PRAGMA配置
        for pragma, value in config.SQLITE_PRAGMAS.items():
            self.conn.execute(f"PRAGMA {pragma}={value};")
            
        self.lock = threading.Lock()
        self._init_schema()
        self.logger = logging.getLogger(__name__)

    def close(self):
        try:
            self.conn.close()
        except Exception as e:
            self.logger.error(f"❌ 关闭SQLite数据库失败: {e}")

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

            self.conn.execute( # 添加 alerts 表
                """
                CREATE TABLE IF NOT EXISTS alerts (
                    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol              TEXT    NOT NULL,
                    interval            TEXT    NOT NULL,
                    timestamp           INTEGER NOT NULL,
                    percentage_change   REAL    NOT NULL,
                    alert_message       TEXT    NOT NULL,
                    created_at          INTEGER NOT NULL DEFAULT (strftime('%s', 'now'))
                )
                """
            )
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_alerts_sym_int_ts ON alerts(symbol, interval, timestamp DESC);")

    row = (market, symbol, interval, ts_ms, o, h, l, c, v, is_closed)
        self.upsert_klines_bulk([row])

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

    def insert_alert(self, symbol: str, interval: str, timestamp: int, percentage_change: float, alert_message: str):
        sql = (
            "INSERT INTO alerts(symbol, interval, timestamp, percentage_change, alert_message) "
            "VALUES(?,?,?,?,?)"
        )
        with self.lock:
            self.conn.execute(sql, (symbol, interval, timestamp, percentage_change, alert_message))
            self.conn.commit()

    def query_alerts(self, limit: int = 100) -> List[Dict]:
        """查询最近的警报数据"""
        sql = (
            "SELECT id, symbol, interval, timestamp, percentage_change, alert_message, created_at FROM alerts "
            "ORDER BY created_at DESC LIMIT ?"
        )
        with self.lock:
            cur = self.conn.execute(sql, (limit,))
            rows = cur.fetchall()
        
        # 将查询结果转换为字典列表
        alerts = []
        for row in rows:
            alerts.append({
                'id': row[0],
                'symbol': row[1],
                'interval': row[2],
                'timestamp': row[3],
                'percentage_change': row[4],
                'alert_message': row[5],
                'created_at': row[6]
            })
        return alerts

