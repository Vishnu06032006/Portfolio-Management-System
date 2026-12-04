from __future__ import annotations

from src.market_data.schemas import MarketDatasetBundle
from src.simulation.engine import TwoYearSimulationEngine


def test_multi_agent_workflow_executes_and_reconciles(sample_bundle: MarketDatasetBundle) -> None:
    engine = TwoYearSimulationEngine(bundle=sample_bundle, db_path=":memory:")
    result = engine.run()
    engine.ledger.close()

    assert result.num_accounts == 50
    assert result.simulated_days == 503
    assert result.executed_trades > 0
    assert result.ledger.count_trades(result.run_id, status="EXECUTED") == result.executed_trades