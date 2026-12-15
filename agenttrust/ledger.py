"""SIMULATED escrow ledger — double-entry, SQLite, no real money.

This ledger exists so the protocol can be developed and demonstrated end to
end without touching real funds. Every movement is a pair of entries that
sum to zero (debit one account, credit another), tied to a deal id and the
flight-recorder event hash that authorized it.

Invariants enforced on every write:
  * No account except the labelled simulated faucet may go negative.
  * Entries of a transaction always sum to zero (conservation of funds).
  * A movement either commits completely or not at all (SQL transaction).

In production AgentTrust must never hold customer money itself. In India,
pooling/holding customer funds is the regulated business of an
RBI-authorised payment aggregator or a bank; AgentTrust would send a
verified release/refund *signal* to that licensed partner, whose records —
not this ledger — are the source of truth for money.
"""

from __future__ import annotations

import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from typing import Optional

from .errors import InsufficientFundsError, ValidationError

FAUCET_ACCOUNT = "external:simulated_faucet"


def agent_account(agent_id: str) -> str:
    return f"agent:{agent_id}"


def escrow_account(deal_id: str) -> str:
    return f"escrow:{deal_id}"


class SimulatedLedger:
    """Double-entry ledger over SQLite. Amounts are integer minor units."""

    def __init__(self, db_path: str = ":memory:") -> None:
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock, self._conn:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS accounts (
                    account_id TEXT NOT NULL,
                    currency   TEXT NOT NULL,
                    balance_minor INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (account_id, currency)
                );
                CREATE TABLE IF NOT EXISTS entries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tx_id TEXT NOT NULL,
                    account_id TEXT NOT NULL,
                    currency TEXT NOT NULL,
                    delta_minor INTEGER NOT NULL,
                    kind TEXT NOT NULL,
                    deal_id TEXT,
                    event_hash TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_entries_deal ON entries(deal_id);
                CREATE INDEX IF NOT EXISTS idx_entries_tx ON entries(tx_id);
                """
            )

    # -- internal helpers -------------------------------------------------

    def _balance_locked(self, account_id: str, currency: str) -> int:
        row = self._conn.execute(
            "SELECT balance_minor FROM accounts WHERE account_id=? AND currency=?",
            (account_id, currency),
        ).fetchone()
        return int(row["balance_minor"]) if row else 0

    def _apply_locked(
        self,
        movements: list[tuple[str, int]],
        currency: str,
        kind: str,
        deal_id: Optional[str],
        event_hash: Optional[str],
    ) -> str:
        """Apply a balanced set of (account, delta) movements atomically."""
        if sum(delta for _, delta in movements) != 0:
            raise ValidationError("ledger movements must sum to zero")
        # Check resulting balances before writing anything.
        projected: dict[str, int] = {}
        for account_id, delta in movements:
            projected[account_id] = projected.get(
                account_id, self._balance_locked(account_id, currency)
            ) + delta
        for account_id, balance in projected.items():
            if balance < 0 and account_id != FAUCET_ACCOUNT:
                raise InsufficientFundsError(
                    f"account {account_id} has insufficient simulated funds "
                    f"in {currency}"
                )
        tx_id = f"tx_{uuid.uuid4().hex}"
        now = datetime.now(timezone.utc).isoformat()
        for account_id, delta in movements:
            if delta == 0:
                continue
            self._conn.execute(
                """
                INSERT INTO accounts (account_id, currency, balance_minor)
                VALUES (?, ?, ?)
                ON CONFLICT(account_id, currency)
                DO UPDATE SET balance_minor = balance_minor + excluded.balance_minor
                """,
                (account_id, currency, delta),
            )
            self._conn.execute(
                """
                INSERT INTO entries
                    (tx_id, account_id, currency, delta_minor, kind,
                     deal_id, event_hash, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (tx_id, account_id, currency, delta, kind, deal_id, event_hash, now),
            )
        return tx_id

    @staticmethod
    def _check_amount(amount_minor: int) -> None:
        if not isinstance(amount_minor, int) or amount_minor <= 0:
            raise ValidationError("amount_minor must be a positive integer")

    # -- public API ---------------------------------------------------------

    def fund_agent(
        self, agent_id: str, amount_minor: int, currency: str = "INR"
    ) -> str:
        """Top up an agent from the simulated faucet. Demo money only."""
        self._check_amount(amount_minor)
        with self._lock, self._conn:
            return self._apply_locked(
                [(FAUCET_ACCOUNT, -amount_minor), (agent_account(agent_id), amount_minor)],
                currency.upper(),
                kind="simulated_funding",
                deal_id=None,
                event_hash=None,
            )

    def hold(
        self,
        deal_id: str,
        buyer_agent_id: str,
        amount_minor: int,
        currency: str,
        event_hash: Optional[str] = None,
    ) -> str:
        """Move buyer funds into the deal's escrow account."""
        self._check_amount(amount_minor)
        with self._lock, self._conn:
            return self._apply_locked(
                [
                    (agent_account(buyer_agent_id), -amount_minor),
                    (escrow_account(deal_id), amount_minor),
                ],
                currency.upper(),
                kind="escrow_hold",
                deal_id=deal_id,
                event_hash=event_hash,
            )

    def release(
        self,
        deal_id: str,
        seller_agent_id: str,
        amount_minor: int,
        currency: str,
        event_hash: Optional[str] = None,
    ) -> str:
        self._check_amount(amount_minor)
        with self._lock, self._conn:
            return self._apply_locked(
                [
                    (escrow_account(deal_id), -amount_minor),
                    (agent_account(seller_agent_id), amount_minor),
                ],
                currency.upper(),
                kind="escrow_release",
                deal_id=deal_id,
                event_hash=event_hash,
            )

    def refund(
        self,
        deal_id: str,
        buyer_agent_id: str,
        amount_minor: int,
        currency: str,
        event_hash: Optional[str] = None,
    ) -> str:
        self._check_amount(amount_minor)
        with self._lock, self._conn:
            return self._apply_locked(
                [
                    (escrow_account(deal_id), -amount_minor),
                    (agent_account(buyer_agent_id), amount_minor),
                ],
                currency.upper(),
                kind="escrow_refund",
                deal_id=deal_id,
                event_hash=event_hash,
            )

    def partial_split(
        self,
        deal_id: str,
        buyer_agent_id: str,
        seller_agent_id: str,
        seller_amount_minor: int,
        buyer_amount_minor: int,
        currency: str,
        event_hash: Optional[str] = None,
    ) -> str:
        """Split the escrowed amount between seller and buyer atomically."""
        if seller_amount_minor < 0 or buyer_amount_minor < 0:
            raise ValidationError("split amounts cannot be negative")
        total = seller_amount_minor + buyer_amount_minor
        self._check_amount(total)
        with self._lock, self._conn:
            return self._apply_locked(
                [
                    (escrow_account(deal_id), -total),
                    (agent_account(seller_agent_id), seller_amount_minor),
                    (agent_account(buyer_agent_id), buyer_amount_minor),
                ],
                currency.upper(),
                kind="escrow_partial_split",
                deal_id=deal_id,
                event_hash=event_hash,
            )

    def balance(self, account_id: str, currency: str = "INR") -> int:
        with self._lock:
            return self._balance_locked(account_id, currency.upper())

    def agent_balance(self, agent_id: str, currency: str = "INR") -> int:
        return self.balance(agent_account(agent_id), currency)

    def escrow_balance(self, deal_id: str, currency: str = "INR") -> int:
        return self.balance(escrow_account(deal_id), currency)

    def entries_for_deal(self, deal_id: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM entries WHERE deal_id=? ORDER BY id", (deal_id,)
            ).fetchall()
        return [dict(row) for row in rows]

    def conservation_check(self) -> bool:
        """True if every currency's entries sum to zero (nothing created or
        destroyed outside the labelled faucet pair)."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT currency, SUM(delta_minor) AS total FROM entries "
                "GROUP BY currency"
            ).fetchall()
        return all(int(row["total"]) == 0 for row in rows)

    def close(self) -> None:
        with self._lock:
            self._conn.close()
