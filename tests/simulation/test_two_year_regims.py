from __future__ import annotations

from src.market_data.pipeline import load_24m_market_data
from src.market_data.preprocessor import MarketPreprocessor, point_in_time_slice
from src.market_data.schemas import AssetClass, MarketBar, MarketRegime
from src.simulation.engine import TwoYearSimulationEngine


def test_market_shock_and_no_lookahead() -> None:
    bundle = load_24m_market_data(trading_days=504, seed=99, shock_day_index=150)
    sliced = point_in_time_slice(bundle, 100)
    assert all(b.trade_date <= bundle.dates[100] for b in sliced)

    engine = TwoYearSimulationEngine(bundle=bundle, db_path=":memory:")
    res = engine.run()
    engine.ledger.close()
    assert res.compliance_breaches == 0
    assert res.unsuitable_executed_trades == 0


def test_preprocessor_handles_duplicates_and_missing_values() -> None:
    d1 = bundle_date = load_24m_market_data(trading_days=5, seed=1).dates[0]
    d2 = load_24m_market_data(trading_days=5, seed=1).dates[1]
    raw = [
        MarketBar(d1, "TBILL3M", AssetClass.CASH_EQUIVALENT, 100.0, 100.5, 99.5, 100.0, 1000.0, 1, 2.0, MarketRegime.NORMAL),
        MarketBar(d1, "TBILL3M", AssetClass.CASH_EQUIVALENT, 100.0, 100.5, 99.5, 101.0, 1000.0, 1, 2.0, MarketRegime.NORMAL),
        MarketBar(d2, "TBILL3M", AssetClass.CASH_EQUIVALENT, 101.0, 101.0, 101.0, float("nan"), 1000.0, 1, 2.0, MarketRegime.NORMAL),
    ]
    from src.market_data.sources import DEFAULT_UNIVERSE

    cleaned = MarketPreprocessor().clean(raw, "test", "test", 1, DEFAULT_UNIVERSE)
    assert len(cleaned.bars) == 2
    assert cleaned.bars[1].is_imputed is True
    assert cleaned.bars[1].close == 101.0