from __future__ import annotations

from src.analytics.metrics import compute_analytics_report
from src.market_data.schemas import MarketDatasetBundle
from src.simulation.engine import TwoYearSimulationEngine


def test_simulation_completes_fast_and_produces_analytics(sample_bundle: MarketDatasetBundle) -> None:
    engine = TwoYearSimulationEngine(bundle=sample_bundle, db_path=":memory:")
    result = engine.run()
    engine.ledger.close()
    report = compute_analytics_report(result)

    assert result.duration_ms < 30_000.0
    assert report.sharpe_ratio == report.sharpe_ratio  # not NaN
    assert report.max_drawdown_pct >= 0.0