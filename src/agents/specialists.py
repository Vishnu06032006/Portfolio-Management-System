from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from typing import Dict, List

from src.compliance.engine import ComplianceEngine
from src.execution.executor import TradeExecutor
from src.market_data.schemas import AssetClass, AssetMetadata, MarketBar
from src.portfolio.models import ClientMandate, OrderSide, PortfolioState, ProposedTrade


class ClientProfilingAgent:
    """Extracts and validates client mandate constraints."""

    def get_mandate(self, account: PortfolioState) -> ClientMandate:
        return account.mandate


class MarketAnalysisAgent:
    """Computes point-in-time momentum and volatility without future look-ahead."""

    def analyze(self, visible_bars: List[MarketBar], lookback: int = 10) -> Dict[str, Dict[str, float]]:
        by_sym: Dict[str, List[float]] = {}
        for b in sorted(visible_bars, key=lambda x: x.trade_date):
            by_sym.setdefault(b.symbol, []).append(b.close)

        signals: Dict[str, Dict[str, float]] = {}
        for sym, closes in by_sym.items():
            if not closes:
                continue
            now_px = closes[-1]
            prev_idx = max(0, len(closes) - 1 - lookback)
            prev_px = closes[prev_idx]
            mom = (now_px - prev_px) / max(prev_px, 1e-6)

            rets: List[float] = []
            for i in range(max(1, len(closes) - lookback), len(closes)):
                p0 = max(closes[i - 1], 1e-6)
                rets.append((closes[i] - p0) / p0)
            vol = math.sqrt(sum(r * r for r in rets) / len(rets)) if rets else 0.01
            signals[sym] = {"momentum": mom, "volatility": vol}
        return signals


class PortfolioOptimizationAgent:
    """Calculates risk- and mandate-aware target weights from point-in-time signals."""

    def optimize_weights(
        self,
        mandate: ClientMandate,
        universe: Dict[str, AssetMetadata],
        signals: Dict[str, Dict[str, float]],
        cash_buffer: float = 0.05,
    ) -> Dict[str, float]:
        eligible = [
            meta for sym, meta in universe.items()
            if meta.risk_score <= mandate.max_risk_score
            and sym not in mandate.restricted_symbols
            and meta.asset_class not in mandate.restricted_classes
        ]
        if not eligible:
            return {}

        scores: Dict[str, float] = {}
        for meta in eligible:
            sig = signals.get(meta.symbol, {"momentum": 0.0, "volatility": 0.01})
            stability = max(0.1, (11 - meta.risk_score) / 10.0)
            vol_penalty = 1.0 / (1.0 + 15.0 * sig["volatility"])
            scores[meta.symbol] = max(0.05, stability * vol_penalty + 0.5 * sig["momentum"])

        total_score = sum(scores.values())
        cash_target = min(0.85, mandate.min_cash_weight + cash_buffer)
        investable = max(0.0, 1.0 - cash_target)
        single_cap = max(0.0, mandate.max_single_asset_weight - 0.02)
        eq_cap = max(0.0, mandate.max_equity_weight - 0.02)

        weights = {
            sym: min(single_cap, investable * (sc / total_score))
            for sym, sc in scores.items()
        }

        eq_syms = [m.symbol for m in eligible if m.asset_class == AssetClass.EQUITY]
        eq_sum = sum(weights.get(s, 0.0) for s in eq_syms)
        if eq_sum > eq_cap and eq_sum > 0.0:
            scale = eq_cap / eq_sum
            for s in eq_syms:
                weights[s] *= scale

        w_sum = sum(weights.values())
        if w_sum > investable and w_sum > 0.0:
            adj = investable / w_sum
            for s in weights:
                weights[s] *= adj

        return weights


class DecisionMakingAgent:
    """Converts target weights into rebalance BUY/SELL proposals."""

    def build_proposals(
        self,
        run_id: str,
        day_index: int,
        account: PortfolioState,
        target_weights: Dict[str, float],
        prices: Dict[str, float],
        universe: Dict[str, AssetMetadata],
    ) -> List[ProposedTrade]:
        nav = account.nav(prices)
        if nav <= 0.0:
            return []

        proposals: List[ProposedTrade] = []
        seq = 0

        for sym, qty in list(account.positions.items()):
            px = prices.get(sym, 0.0)
            if qty > 1e-9 and sym not in target_weights and px > 0.0:
                seq += 1
                proposals.append(
                    ProposedTrade(
                        idempotency_key=f"{run_id}:{day_index}:{account.mandate.account_id}:{seq}:EXIT:{sym}",
                        account_id=account.mandate.account_id,
                        symbol=sym,
                        side=OrderSide.SELL,
                        quantity=qty,
                        rationale="EXIT_NON_TARGET",
                    )
                )

        for sym, tw in target_weights.items():
            px = prices.get(sym, 0.0)
            meta = universe.get(sym)
            if px <= 0.0 or meta is None:
                continue
            delta = (tw * nav) - (account.positions.get(sym, 0.0) * px)
            if delta < -1e-6:
                qty = min(account.positions.get(sym, 0.0), abs(delta) / px)
                if qty > 1e-9:
                    seq += 1
                    proposals.append(
                        ProposedTrade(
                            idempotency_key=f"{run_id}:{day_index}:{account.mandate.account_id}:{seq}:SELL:{sym}",
                            account_id=account.mandate.account_id,
                            symbol=sym,
                            side=OrderSide.SELL,
                            quantity=qty,
                            rationale="REBALANCE_SELL",
                        )
                    )
            elif delta > meta.min_trade_notional:
                seq += 1
                proposals.append(
                    ProposedTrade(
                        idempotency_key=f"{run_id}:{day_index}:{account.mandate.account_id}:{seq}:BUY:{sym}",
                        account_id=account.mandate.account_id,
                        symbol=sym,
                        side=OrderSide.BUY,
                        quantity=delta / px,
                        rationale="REBALANCE_BUY",
                    )
                )

        return proposals


@dataclass
class ComplianceAndRiskAgent:
    engine: ComplianceEngine


@dataclass
class TradeExecutionAgent:
    executor: TradeExecutor


@dataclass
class PortfolioMonitoringAgent:
    compliance: ComplianceEngine

    def monitor_account(
        self,
        account: PortfolioState,
        prices: Dict[str, float],
        universe: Dict[str, AssetMetadata],
    ) -> int:
        nav_val = account.nav(prices)
        account.nav_history.append(nav_val)
        violations = self.compliance.audit_portfolio_invariants(account, prices, universe)
        if violations:
            account.compliance_breaches += len(violations)
        return len(violations)