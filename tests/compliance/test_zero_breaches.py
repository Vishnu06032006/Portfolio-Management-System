from __future__ import annotations

from src.market_data.schemas import MarketDatasetBundle
from src.simulation.engine import TwoYearSimulationEngine


def test_zero_compliance_breaches_and_zero_unsuitable_trades(sample_bundle: MarketDatasetBundle) -> None:
    engine = TwoYearSimulationEngine(bundle=sample_bundle, db_path=":memory:")
    result = engine.run()
    engine.ledger.close()

    assert result.compliance_breaches == 0
    assert result.unsuitable_executed_trades == 0
    for acc in engine.accounts:
        assert acc.cash >= -1e-6
        assert all(q >= -1e-7 for q in acc.positions.values())