from __future__ import annotations

import csv
import math
import random
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, List, Optional

from src.market_data.schemas import AssetClass, AssetMetadata, MarketBar, MarketRegime

DEFAULT_UNIVERSE: Dict[str, AssetMetadata] = {
    "TBILL3M": AssetMetadata("TBILL3M", AssetClass.CASH_EQUIVALENT, risk_score=1, min_trade_notional=100.0, daily_liquidity_cap=50_000_000.0),
    "GOVBOND": AssetMetadata("GOVBOND", AssetClass.FIXED_INCOME, risk_score=3, min_trade_notional=100.0, daily_liquidity_cap=15_000_000.0),
    "NIFTYETF": AssetMetadata("NIFTYETF", AssetClass.ETF, risk_score=5, min_trade_notional=100.0, daily_liquidity_cap=10_000_000.0),
    "QUALIND": AssetMetadata("QUALIND", AssetClass.EQUITY, risk_score=6, min_trade_notional=100.0, daily_liquidity_cap=6_000_000.0),
    "GRWTH_EQ": AssetMetadata("GRWTH_EQ", AssetClass.EQUITY, risk_score=8, min_trade_notional=100.0, daily_liquidity_cap=3_500_000.0),
}


def _trading_days(start_date: date, count: int) -> List[date]:
    out: List[date] = []
    cur = start_date
    while len(out) < count:
        if cur.weekday() < 5:
            out.append(cur)
        cur += timedelta(days=1)
    return out


def generate_synthetic_24m_bars(
    trading_days: int = 504,
    seed: int = 42,
    start_date: date = date(2024, 1, 2),
    shock_day_index: Optional[int] = 252,
    universe: Dict[str, AssetMetadata] = DEFAULT_UNIVERSE,
) -> List[MarketBar]:
    if trading_days < 2:
        raise ValueError("trading_days must be >= 2")

    rng = random.Random(seed)
    dates = _trading_days(start_date, trading_days)
    init_px = {
        "TBILL3M": 100.0,
        "GOVBOND": 104.0,
        "NIFTYETF": 210.0,
        "QUALIND": 165.0,
        "GRWTH_EQ": 240.0,
    }
    drift_map = {
        AssetClass.CASH_EQUIVALENT: 0.00024,
        AssetClass.FIXED_INCOME: 0.00032,
        AssetClass.ETF: 0.00050,
        AssetClass.EQUITY: 0.00060,
    }
    vol_map = {
        AssetClass.CASH_EQUIVALENT: 0.0006,
        AssetClass.FIXED_INCOME: 0.0032,
        AssetClass.ETF: 0.0105,
        AssetClass.EQUITY: 0.0155,
    }

    spot = {sym: init_px.get(sym, 100.0) for sym in universe}
    bars: List[MarketBar] = []

    for idx, d in enumerate(dates):
        cycle = math.sin(2.0 * math.pi * idx / 126.0)
        is_shock = shock_day_index is not None and abs(idx - shock_day_index) <= 4
        if is_shock:
            regime = MarketRegime.SHOCK
        elif cycle > 0.45:
            regime = MarketRegime.BULL
        elif cycle < -0.45:
            regime = MarketRegime.BEAR
        elif abs(cycle) > 0.25:
            regime = MarketRegime.HIGH_VOLATILITY
        else:
            regime = MarketRegime.NORMAL

        for sym, meta in universe.items():
            prev = spot[sym]
            drift = drift_map.get(meta.asset_class, 0.0004)
            vol = vol_map.get(meta.asset_class, 0.01) * (1.0 + 0.25 * abs(cycle))
            spread = 2.0 + meta.risk_score * 1.5

            if is_shock:
                if meta.asset_class in (AssetClass.CASH_EQUIVALENT, AssetClass.FIXED_INCOME):
                    drift = 0.0004
                    vol *= 0.75
                else:
                    drift = -0.024
                    vol *= 2.15
                    spread *= 2.5

            if idx == 0:
                close_p = prev
                open_p = prev
            else:
                ret = drift + vol * rng.gauss(0.0, 1.0)
                close_p = max(1.0, round(prev * math.exp(ret), 4))
                open_p = max(1.0, round(prev * math.exp(rng.gauss(0.0, vol * 0.4)), 4))

            span = abs(close_p - open_p) + prev * vol * 0.6
            high_p = round(max(open_p, close_p) + 0.5 * span, 4)
            low_p = round(max(0.5, min(open_p, close_p) - 0.5 * span), 4)
            volume = round((meta.daily_liquidity_cap / max(close_p, 1.0)) * (0.7 + 0.6 * rng.random()), 2)

            spot[sym] = close_p
            bars.append(
                MarketBar(
                    trade_date=d,
                    symbol=sym,
                    asset_class=meta.asset_class,
                    open=open_p,
                    high=high_p,
                    low=low_p,
                    close=close_p,
                    volume=volume,
                    risk_score=meta.risk_score,
                    spread_bps=round(spread, 2),
                    regime=regime,
                )
            )
    return bars


def load_csv_market_bars(
    csv_path: str | Path,
    universe: Dict[str, AssetMetadata] = DEFAULT_UNIVERSE,
) -> List[MarketBar]:
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"Market CSV not found: {path}")
    bars: List[MarketBar] = []
    with path.open("r", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            sym = row["symbol"].strip().upper()
            meta = universe.get(sym)
            raw_cls = (row.get("asset_class") or "").strip().upper()
            asset_class = AssetClass[raw_cls] if raw_cls in AssetClass.__members__ else (meta.asset_class if meta else AssetClass.EQUITY)
            risk_score = int(row["risk_score"]) if row.get("risk_score") else (meta.risk_score if meta else 5)
            spread_bps = float(row["spread_bps"]) if row.get("spread_bps") else 5.0
            raw_reg = (row.get("regime") or "NORMAL").strip().upper()
            regime = MarketRegime[raw_reg] if raw_reg in MarketRegime.__members__ else MarketRegime.NORMAL
            bars.append(
                MarketBar(
                    trade_date=date.fromisoformat(row["date"].strip()),
                    symbol=sym,
                    asset_class=asset_class,
                    open=float(row["open"]),
                    high=float(row["high"]),
                    low=float(row["low"]),
                    close=float(row["close"]),
                    volume=float(row["volume"]),
                    risk_score=risk_score,
                    spread_bps=spread_bps,
                    regime=regime,
                )
            )
    return bars