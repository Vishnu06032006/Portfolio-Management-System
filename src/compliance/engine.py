from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List

from src.market_data.schemas import AssetClass, AssetMetadata
from src.portfolio.models import OrderSide, PortfolioState, ProposedTrade

EPS = 1e-9


@dataclass(frozen=True)
class ComplianceDecision:
    approved: bool
    is_unsuitable: bool
    reason_code: str
    message: str


class ComplianceEngine:
    """Independent pre-trade and post-trade invariant authorization engine."""

    def validate_trade(
        self,
        account: PortfolioState,
        trade: ProposedTrade,
        asset: AssetMetadata,
        prices: Dict[str, float],
        universe: Dict[str, AssetMetadata],
        fee_bps: float = 5.0,
    ) -> ComplianceDecision:
        if trade.account_id != account.mandate.account_id:
            return ComplianceDecision(False, False, "ACCOUNT_MISMATCH", "Order account does not match portfolio.")

        px = prices.get(trade.symbol)
        if px is None or math.isnan(px) or math.isinf(px) or px <= 0.0:
            return ComplianceDecision(False, False, "INVALID_PRICE", "Missing or non-positive asset price.")

        if math.isnan(trade.quantity) or math.isinf(trade.quantity) or trade.quantity <= 0.0:
            return ComplianceDecision(False, False, "INVALID_QUANTITY", "Quantity must be finite and positive.")

        mandate = account.mandate

        if trade.symbol in mandate.restricted_symbols:
            return ComplianceDecision(False, True, "RESTRICTED_SYMBOL", f"{trade.symbol} is restricted for client.")

        if asset.asset_class in mandate.restricted_classes:
            return ComplianceDecision(False, True, "RESTRICTED_ASSET_CLASS", f"{asset.asset_class.value} not allowed for client.")

        if asset.risk_score > mandate.max_risk_score:
            return ComplianceDecision(
                False,
                True,
                "RISK_CEILING_EXCEEDED",
                f"Asset risk {asset.risk_score} exceeds client max {mandate.max_risk_score}.",
            )

        notional = trade.quantity * px
        fee = notional * (fee_bps / 10_000.0)
        if notional < asset.min_trade_notional - EPS:
            return ComplianceDecision(False, False, "BELOW_MIN_NOTIONAL", "Order below minimum notional.")

        if trade.side == OrderSide.BUY:
            total_cost = notional + fee
            if total_cost > account.cash + EPS:
                return ComplianceDecision(False, False, "INSUFFICIENT_CASH", "Not enough cash including fees.")

            proj_cash = account.cash - total_cost
            proj_pos = dict(account.positions)
            proj_pos[trade.symbol] = proj_pos.get(trade.symbol, 0.0) + trade.quantity
            proj_nav = proj_cash + sum(max(0.0, q) * prices.get(s, 0.0) for s, q in proj_pos.items())

            if proj_nav <= 0.0:
                return ComplianceDecision(False, False, "NON_POSITIVE_NAV", "Post-trade NAV non-positive.")

            if (proj_cash / proj_nav) < mandate.min_cash_weight - EPS:
                return ComplianceDecision(False, False, "MIN_CASH_VIOLATION", "Post-trade cash below client floor.")

            single_w = (proj_pos[trade.symbol] * px) / proj_nav
            if single_w > mandate.max_single_asset_weight + EPS:
                return ComplianceDecision(False, False, "SINGLE_ASSET_CAP", "Single asset weight cap exceeded.")

            if asset.asset_class == AssetClass.EQUITY:
                eq_val = sum(
                    max(0.0, q) * prices.get(s, 0.0)
                    for s, q in proj_pos.items()
                    if s in universe and universe[s].asset_class == AssetClass.EQUITY
                )
                if (eq_val / proj_nav) > mandate.max_equity_weight + EPS:
                    return ComplianceDecision(False, False, "EQUITY_CAP_EXCEEDED", "Equity allocation cap exceeded.")

            return ComplianceDecision(True, False, "APPROVED", "Pre-trade checks passed.")

        if trade.side == OrderSide.SELL:
            held = account.positions.get(trade.symbol, 0.0)
            if not mandate.allow_shorting and trade.quantity > held + EPS:
                return ComplianceDecision(False, False, "INSUFFICIENT_HOLDINGS", "Cannot sell more than held shares.")
            return ComplianceDecision(True, False, "APPROVED", "Sell order valid.")

        return ComplianceDecision(False, False, "UNSUPPORTED_SIDE", "Unsupported order side.")

    def audit_portfolio_invariants(
        self,
        account: PortfolioState,
        prices: Dict[str, float],
        universe: Dict[str, AssetMetadata],
    ) -> List[str]:
        violations: List[str] = []
        mandate = account.mandate
        nav = account.nav(prices)

        if nav <= 0.0:
            return ["NON_POSITIVE_NAV"]
        if account.cash < -1e-6 and not mandate.allow_shorting:
            violations.append("NEGATIVE_CASH")
        if account.cash_ratio(prices) < mandate.min_cash_weight - 1e-6:
            violations.append("CASH_FLOOR_BREACH")

        weights = account.asset_weights(prices)
        eq_weight = 0.0

        for sym, qty in account.positions.items():
            if qty < -1e-7 and not mandate.allow_shorting:
                violations.append(f"NEGATIVE_POSITION_{sym}")
            if qty > 1e-7 and sym in universe:
                meta = universe[sym]
                if sym in mandate.restricted_symbols:
                    violations.append(f"RESTRICTED_HOLDING_{sym}")
                if meta.asset_class in mandate.restricted_classes:
                    violations.append(f"RESTRICTED_CLASS_HOLDING_{sym}")
                if meta.risk_score > mandate.max_risk_score:
                    violations.append(f"UNSUITABLE_RISK_HOLDING_{sym}")
                if weights.get(sym, 0.0) > mandate.max_single_asset_weight + 1e-6:
                    violations.append(f"SINGLE_ASSET_BREACH_{sym}")
                if meta.asset_class == AssetClass.EQUITY:
                    eq_weight += weights.get(sym, 0.0)

        if eq_weight > mandate.max_equity_weight + 1e-6:
            violations.append("EQUITY_CAP_BREACH")

        return violations