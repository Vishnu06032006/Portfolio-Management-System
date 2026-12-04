from __future__ import annotations

from datetime import date

from src.compliance.engine import ComplianceEngine
from src.database.store import AuditLedgerStore
from src.execution.executor import TradeExecutor
from src.market_data.schemas import AssetClass, AssetMetadata
from src.portfolio.models import OrderSide, ProposedTrade, build_fifty_client_accounts


def test_duplicate_idempotency_key_cannot_double_execute() -> None:
    ledger = AuditLedgerStore(":memory:")
    compliance = ComplianceEngine()
    executor = TradeExecutor(compliance, ledger, fee_bps=0.0)
    universe = {"TBILL3M": AssetMetadata("TBILL3M", AssetClass.CASH_EQUIVALENT, risk_score=1, min_trade_notional=10.0)}
    acc = build_fifty_client_accounts(10_000.0)[0]

    order = ProposedTrade(
        idempotency_key="dup-key-001",
        account_id=acc.mandate.account_id,
        symbol="TBILL3M",
        side=OrderSide.BUY,
        quantity=5.0,
        rationale="test",
    )
    first = executor.submit_order("r1", 1, date(2024, 1, 3), acc, order, universe["TBILL3M"], {"TBILL3M": 100.0}, universe)
    second = executor.submit_order("r1", 1, date(2024, 1, 3), acc, order, universe["TBILL3M"], {"TBILL3M": 100.0}, universe)

    assert first is True
    assert second is False
    assert acc.executed_trades == 1
    assert acc.cash == 9500.0
    ledger.close()