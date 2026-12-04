from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Tuple

from src.market_data.schemas import AssetClass


class RiskProfile(str, Enum):
    CONSERVATIVE = "CONSERVATIVE"
    MODERATE = "MODERATE"
    AGGRESSIVE = "AGGRESSIVE"


@dataclass(frozen=True)
class ClientMandate:
    account_id: str
    risk_profile: RiskProfile
    max_risk_score: int
    max_single_asset_weight: float
    max_equity_weight: float
    min_cash_weight: float
    rebalance_interval_days: int = 5
    allow_shorting: bool = False
    restricted_symbols: Tuple[str, ...] = ()
    restricted_classes: Tuple[AssetClass, ...] = ()


class OrderSide(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


@dataclass(frozen=True)
class ProposedTrade:
    idempotency_key: str
    account_id: str
    symbol: str
    side: OrderSide
    quantity: float
    rationale: str


@dataclass
class PortfolioState:
    mandate: ClientMandate
    cash: float
    positions: Dict[str, float] = field(default_factory=dict)
    executed_trades: int = 0
    rejected_trades: int = 0
    unsuitable_blocked: int = 0
    compliance_breaches: int = 0
    nav_history: List[float] = field(default_factory=list)

    def holdings_value(self, prices: Dict[str, float]) -> float:
        return sum(max(0.0, qty) * prices.get(sym, 0.0) for sym, qty in self.positions.items())

    def nav(self, prices: Dict[str, float]) -> float:
        return self.cash + self.holdings_value(prices)

    def cash_ratio(self, prices: Dict[str, float]) -> float:
        total = self.nav(prices)
        return (self.cash / total) if total > 0 else 1.0

    def asset_weights(self, prices: Dict[str, float]) -> Dict[str, float]:
        total = self.nav(prices)
        if total <= 0:
            return {sym: 0.0 for sym in prices}
        return {sym: (self.positions.get(sym, 0.0) * px) / total for sym, px in prices.items()}


def build_fifty_client_accounts(initial_capital: float = 100_000.0) -> List[PortfolioState]:
    """Builds 50 isolated client accounts across Conservative, Moderate, and Aggressive tiers."""
    accounts: List[PortfolioState] = []
    profiles = [RiskProfile.CONSERVATIVE, RiskProfile.MODERATE, RiskProfile.AGGRESSIVE]

    for idx in range(50):
        profile = profiles[idx % len(profiles)]
        spread = (idx // len(profiles)) % 5

        if profile == RiskProfile.CONSERVATIVE:
            mandate = ClientMandate(
                account_id=f"CLI-{idx + 1:03d}",
                risk_profile=profile,
                max_risk_score=3,
                max_single_asset_weight=round(min(0.48, 0.36 + spread * 0.02), 4),
                max_equity_weight=0.10,
                min_cash_weight=0.10,
                rebalance_interval_days=5,
                allow_shorting=False,
                restricted_symbols=("GRWTH_EQ",),
                restricted_classes=(AssetClass.EQUITY,),
            )
        elif profile == RiskProfile.MODERATE:
            mandate = ClientMandate(
                account_id=f"CLI-{idx + 1:03d}",
                risk_profile=profile,
                max_risk_score=6,
                max_single_asset_weight=round(min(0.45, 0.28 + spread * 0.02), 4),
                max_equity_weight=0.45,
                min_cash_weight=0.05,
                rebalance_interval_days=5,
                allow_shorting=False,
                restricted_symbols=(),
                restricted_classes=(),
            )
        else:
            mandate = ClientMandate(
                account_id=f"CLI-{idx + 1:03d}",
                risk_profile=profile,
                max_risk_score=8,
                max_single_asset_weight=round(min(0.50, 0.34 + spread * 0.02), 4),
                max_equity_weight=0.72,
                min_cash_weight=0.05,
                rebalance_interval_days=5,
                allow_shorting=False,
                restricted_symbols=(),
                restricted_classes=(),
            )

        accounts.append(PortfolioState(mandate=mandate, cash=initial_capital))

    return accounts