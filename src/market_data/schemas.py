from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from typing import Dict, List


class AssetClass(str, Enum):
    EQUITY = "EQUITY"
    ETF = "ETF"
    FIXED_INCOME = "FIXED_INCOME"
    CASH_EQUIVALENT = "CASH_EQUIVALENT"


class MarketRegime(str, Enum):
    NORMAL = "NORMAL"
    BULL = "BULL"
    BEAR = "BEAR"
    HIGH_VOLATILITY = "HIGH_VOLATILITY"
    SHOCK = "SHOCK"


@dataclass(frozen=True)
class AssetMetadata:
    symbol: str
    asset_class: AssetClass
    risk_score: int
    min_trade_notional: float = 100.0
    daily_liquidity_cap: float = 5_000_000.0


@dataclass(frozen=True)
class MarketBar:
    trade_date: date
    symbol: str
    asset_class: AssetClass
    open: float
    high: float
    low: float
    close: float
    volume: float
    risk_score: int
    spread_bps: float = 5.0
    regime: MarketRegime = MarketRegime.NORMAL
    is_imputed: bool = False


@dataclass
class MarketDatasetBundle:
    source_type: str
    source_label: str
    seed: int
    bars: List[MarketBar]
    dates: List[date]
    symbols: List[str]
    asset_metadata: Dict[str, AssetMetadata]
    warnings: List[str] = field(default_factory=list)

    def prices_on_index(self, day_index: int) -> Dict[str, float]:
        if not self.dates:
            return {}
        clamped = max(0, min(day_index, len(self.dates) - 1))
        target = self.dates[clamped]
        return {b.symbol: b.close for b in self.bars if b.trade_date == target}