from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Dict, List

from src.agents.specialists import (
    ClientProfilingAgent,
    ComplianceAndRiskAgent,
    DecisionMakingAgent,
    MarketAnalysisAgent,
    PortfolioMonitoringAgent,
    PortfolioOptimizationAgent,
    TradeExecutionAgent,
)
from src.market_data.schemas import AssetMetadata, MarketBar
from src.portfolio.models import PortfolioState


@dataclass
class MultiAgentOrchestrator:
    profiler: ClientProfilingAgent
    analyst: MarketAnalysisAgent
    optimizer: PortfolioOptimizationAgent
    decider: DecisionMakingAgent
    compliance_agent: ComplianceAndRiskAgent
    execution_agent: TradeExecutionAgent
    monitor: PortfolioMonitoringAgent

    def process_account_day(
        self,
        run_id: str,
        day_index: int,
        trade_date: date,
        account: PortfolioState,
        visible_bars: List[MarketBar],
        prices: Dict[str, float],
        universe: Dict[str, AssetMetadata],
        should_rebalance: bool,
    ) -> int:
        mandate = self.profiler.get_mandate(account)
        if should_rebalance:
            signals = self.analyst.analyze(visible_bars, lookback=10)
            target_weights = self.optimizer.optimize_weights(mandate, universe, signals)
            proposals = self.decider.build_proposals(run_id, day_index, account, target_weights, prices, universe)
            for prop in proposals:
                meta = universe.get(prop.symbol)
                if meta is not None:
                    self.execution_agent.executor.submit_order(
                        run_id=run_id,
                        day_index=day_index,
                        trade_date=trade_date,
                        account=account,
                        trade=prop,
                        asset=meta,
                        prices=prices,
                        universe=universe,
                    )

        self.execution_agent.executor.stabilize_drift(
            run_id=run_id,
            day_index=day_index,
            trade_date=trade_date,
            account=account,
            prices=prices,
            universe=universe,
        )
        return self.monitor.monitor_account(account, prices, universe)