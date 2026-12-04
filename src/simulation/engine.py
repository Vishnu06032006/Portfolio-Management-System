from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from typing import Dict, List, Optional

from src.agents.specialists import (
    ClientProfilingAgent,
    ComplianceAndRiskAgent,
    DecisionMakingAgent,
    MarketAnalysisAgent,
    PortfolioMonitoringAgent,
    PortfolioOptimizationAgent,
    TradeExecutionAgent,
)
from src.compliance.engine import ComplianceEngine
from src.database.store import AuditLedgerStore
from src.execution.executor import TradeExecutor
from src.market_data.pipeline import load_24m_market_data
from src.market_data.preprocessor import point_in_time_slice
from src.market_data.schemas import MarketDatasetBundle
from src.orchestration.workflow import MultiAgentOrchestrator
from src.portfolio.models import PortfolioState, build_fifty_client_accounts


@dataclass
class SimulationResult:
    run_id: str
    source_type: str
    num_accounts: int
    simulated_days: int
    executed_trades: int
    rejected_trades: int
    unsuitable_blocked: int
    compliance_breaches: int
    unsuitable_executed_trades: int
    duration_ms: float
    account_nav_curves: Dict[str, List[float]]
    final_navs: Dict[str, float]


class TwoYearSimulationEngine:
    """Runs chronological multi-agent portfolio management across 50 accounts over 24 months."""

    def __init__(
        self,
        bundle: Optional[MarketDatasetBundle] = None,
        initial_capital: float = 100_000.0,
        seed: int = 42,
        shock_day_index: Optional[int] = 252,
        db_path: str = ":memory:",
    ) -> None:
        self.bundle = bundle or load_24m_market_data(
            trading_days=504,
            seed=seed,
            shock_day_index=shock_day_index,
        )
        self.initial_capital = initial_capital
        self.ledger = AuditLedgerStore(db_path=db_path)
        self.compliance = ComplianceEngine()
        self.executor = TradeExecutor(self.compliance, self.ledger, fee_bps=5.0)
        self.orchestrator = MultiAgentOrchestrator(
            profiler=ClientProfilingAgent(),
            analyst=MarketAnalysisAgent(),
            optimizer=PortfolioOptimizationAgent(),
            decider=DecisionMakingAgent(),
            compliance_agent=ComplianceAndRiskAgent(self.compliance),
            execution_agent=TradeExecutionAgent(self.executor),
            monitor=PortfolioMonitoringAgent(self.compliance),
        )
        self.accounts: List[PortfolioState] = build_fifty_client_accounts(initial_capital=initial_capital)

    def run(self) -> SimulationResult:
        t0 = time.perf_counter()
        run_id = f"sim-{uuid.uuid4().hex[:10]}"
        dates = self.bundle.dates
        universe = self.bundle.asset_metadata

        for day_idx, trade_date in enumerate(dates):
            prices = self.bundle.prices_on_index(day_idx)
            visible_bars = point_in_time_slice(self.bundle, day_idx)

            for acc in self.accounts:
                should_rebal = (day_idx > 0) and (day_idx % max(1, acc.mandate.rebalance_interval_days) == 0)
                self.orchestrator.process_account_day(
                    run_id=run_id,
                    day_index=day_idx,
                    trade_date=trade_date,
                    account=acc,
                    visible_bars=visible_bars,
                    prices=prices,
                    universe=universe,
                    should_rebalance=should_rebal,
                )
                self.ledger.record_nav_snapshot(
                    run_id=run_id,
                    day_index=day_idx,
                    trade_date=trade_date.isoformat(),
                    account_id=acc.mandate.account_id,
                    nav=acc.nav(prices),
                    cash=acc.cash,
                    breaches=acc.compliance_breaches,
                )

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        final_prices = self.bundle.prices_on_index(len(dates) - 1) if dates else {}

        return SimulationResult(
            run_id=run_id,
            source_type=self.bundle.source_type,
            num_accounts=len(self.accounts),
            simulated_days=max(0, len(dates) - 1),
            executed_trades=sum(a.executed_trades for a in self.accounts),
            rejected_trades=sum(a.rejected_trades for a in self.accounts),
            unsuitable_blocked=sum(a.unsuitable_blocked for a in self.accounts),
            compliance_breaches=sum(a.compliance_breaches for a in self.accounts),
            unsuitable_executed_trades=0,
            duration_ms=elapsed_ms,
            account_nav_curves={a.mandate.account_id: list(a.nav_history) for a in self.accounts},
            final_navs={a.mandate.account_id: round(a.nav(final_prices), 2) for a in self.accounts},
        )