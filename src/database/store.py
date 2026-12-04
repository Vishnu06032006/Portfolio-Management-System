from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class LedgerRecord:
    idempotency_key: str
    run_id: str
    day_index: int
    trade_date: str
    account_id: str
    symbol: str
    side: str
    quantity: float
    price: float
    notional: float
    fee: float
    status: str
    reason: str


class AuditLedgerStore:
    """SQLite-backed atomic ledger and audit log supporting SQLite and local dev runs."""

    def __init__(self, db_path: str | Path = "reports/portfolio_ledger.db") -> None:
        self.db_path = Path(db_path)
        if str(self.db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS trade_ledger (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    idempotency_key TEXT UNIQUE NOT NULL,
                    run_id TEXT NOT NULL,
                    day_index INTEGER NOT NULL,
                    trade_date TEXT NOT NULL,
                    account_id TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    side TEXT NOT NULL,
                    quantity REAL NOT NULL,
                    price REAL NOT NULL,
                    notional REAL NOT NULL,
                    fee REAL NOT NULL,
                    status TEXT NOT NULL,
                    reason TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS compliance_audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    day_index INTEGER NOT NULL,
                    trade_date TEXT NOT NULL,
                    account_id TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    side TEXT NOT NULL,
                    approved INTEGER NOT NULL,
                    is_unsuitable INTEGER NOT NULL,
                    reason_code TEXT NOT NULL,
                    details_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS nav_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    day_index INTEGER NOT NULL,
                    trade_date TEXT NOT NULL,
                    account_id TEXT NOT NULL,
                    nav REAL NOT NULL,
                    cash REAL NOT NULL,
                    breaches INTEGER NOT NULL
                );
                """
            )

    def has_executed_key(self, idempotency_key: str) -> bool:
        cur = self._conn.execute(
            "SELECT 1 FROM trade_ledger WHERE idempotency_key = ? AND status = 'EXECUTED'",
            (idempotency_key,),
        )
        return cur.fetchone() is not None

    def record_trade(self, record: LedgerRecord) -> bool:
        """Inserts trade atomically; returns False if idempotency_key already executed."""
        with self._conn:
            cur = self._conn.execute(
                """
                INSERT OR IGNORE INTO trade_ledger (
                    idempotency_key, run_id, day_index, trade_date, account_id,
                    symbol, side, quantity, price, notional, fee, status, reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.idempotency_key,
                    record.run_id,
                    record.day_index,
                    record.trade_date,
                    record.account_id,
                    record.symbol,
                    record.side,
                    record.quantity,
                    record.price,
                    record.notional,
                    record.fee,
                    record.status,
                    record.reason,
                ),
            )
            return cur.rowcount > 0

    def record_compliance_event(
        self,
        run_id: str,
        day_index: int,
        trade_date: str,
        account_id: str,
        symbol: str,
        side: str,
        approved: bool,
        is_unsuitable: bool,
        reason_code: str,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO compliance_audit (
                    run_id, day_index, trade_date, account_id, symbol, side,
                    approved, is_unsuitable, reason_code, details_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    day_index,
                    trade_date,
                    account_id,
                    symbol,
                    side,
                    1 if approved else 0,
                    1 if is_unsuitable else 0,
                    reason_code,
                    json.dumps(details or {}),
                ),
            )

    def record_nav_snapshot(
        self,
        run_id: str,
        day_index: int,
        trade_date: str,
        account_id: str,
        nav: float,
        cash: float,
        breaches: int,
    ) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO nav_snapshots (
                    run_id, day_index, trade_date, account_id, nav, cash, breaches
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (run_id, day_index, trade_date, account_id, nav, cash, breaches),
            )

    def count_trades(self, run_id: str, status: Optional[str] = None) -> int:
        if status:
            row = self._conn.execute(
                "SELECT COUNT(*) AS c FROM trade_ledger WHERE run_id = ? AND status = ?",
                (run_id, status),
            ).fetchone()
        else:
            row = self._conn.execute(
                "SELECT COUNT(*) AS c FROM trade_ledger WHERE run_id = ?",
                (run_id,),
            ).fetchone()
        return int(row["c"]) if row else 0

    def close(self) -> None:
        self._conn.close()