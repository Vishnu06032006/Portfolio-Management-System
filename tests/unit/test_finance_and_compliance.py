from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from src.compliance.engine import ComplianceEngine
from src.market_data.schemas import AssetClass, AssetMetadata
from src.portfolio.models import OrderSide, PortfolioState, ProposedTrade, RiskProfile, build_fifty_client_accounts


def test_fifty_accounts_isolation_and_tiers(fifty_accounts: list[PortfolioState]) -> None:
    assert len(fifty_accounts) == 50
    ids = [acc.mandate.account_id for acc in fifty_accounts]
    assert len(set(ids)) == 50

    tiers = {acc.mandate.risk_profile for acc in fifty_accounts}
    assert RiskProfile.CONSERVATIVE in tiers
    assert RiskProfile.MODERATE in tiers
    assert RiskProfile.AGGRESSIVE in tiers

    fifty_accounts[0].cash = 1.0
    assert fifty_accounts[1].cash == 100_000.0


def test_compliance_blocks_restricted_and_high_risk_orders() -> None:
    universe = {
        "TBILL3M": AssetMetadata("TBILL3M", AssetClass.CASH_EQUIVALENT, risk_score=1),
        "GRWTH_EQ": AssetMetadata("GRWTH_EQ", AssetClass.EQUITY, risk_score=8),
    }
    conservative = build_fifty_client_accounts(100_000.0)[0]
    engine = ComplianceEngine()

    bad_trade = ProposedTrade(
        idempotency_key="t-1",
        account_id=conservative.mandate.account_id,
        symbol="GRWTH_EQ",
        side=OrderSide.BUY,
        quantity=10.0,
        rationale="test",
    )
    decision = engine.validate_trade(conservative, bad_trade, universe["GRWTH_EQ"], {"GRWTH_EQ": 200.0}, universe)
    assert not decision.approved
    assert decision.is_unsuitable
    assert decision.reason_code in {"RESTRICTED_SYMBOL", "RESTRICTED_ASSET_CLASS", "RISK_CEILING_EXCEEDED"}


@given(qty=st.floats(min_value=-1000.0, max_value=0.0, allow_nan=False, allow_infinity=False))
@settings(max_examples=25)
def test_non_positive_quantities_rejected(qty: float) -> None:
    universe = {"TBILL3M": AssetMetadata("TBILL3M", AssetClass.CASH_EQUIVALENT, risk_score=1)}
    acc = PortfolioState(
        mandate=build_fifty_client_accounts(10_000.0)[0].mandate,
        cash=10_000.0,
    )
    trade = ProposedTrade("k", acc.mandate.account_id, "TBILL3M", OrderSide.BUY, qty, "prop")
    res = ComplianceEngine().validate_trade(acc, trade, universe["TBILL3M"], {"TBILL3M": 100.0}, universe)
    assert not res.approved