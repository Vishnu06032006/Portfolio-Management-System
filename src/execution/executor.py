from __future__ import annotations

from datetime import date
from typing import Dict

from src.compliance.engine import ComplianceEngine
from src.database.store import AuditLedgerStore, LedgerRecord
from src.market_data.schemas import AssetClass, AssetMetadata
from src.portfolio.models import OrderSide, PortfolioState, ProposedTrade


class TradeExecutor:
    """Executes only compliance-approved, idempotent orders and stabilizes mandate drift."""

    def __init__(self, compliance: ComplianceEngine, ledger: AuditLedgerStore, fee_bps: float = 5.0) -> None:
        self.compliance = compliance
        self.ledger = ledger
        self.fee_bps = fee_bps

    def submit_order(
        self,
        run_id: str,
        day_index: int,
        trade_date: date,
        account: PortfolioState,
        trade: ProposedTrade,
        asset: AssetMetadata,
        prices: Dict[str, float],
        universe: Dict[str, AssetMetadata],
    ) -> bool:
        if self.ledger.has_executed_key(trade.idempotency_key):
            return False

        decision = self.compliance.validate_trade(
            account=account,
            trade=trade,
            asset=asset,
            prices=prices,
            universe=universe,
            fee_bps=self.fee_bps,
        )
        self.ledger.record_compliance_event(
            run_id=run_id,
            day_index=day_index,
            trade_date=trade_date.isoformat(),
            account_id=account.mandate.account_id,
            symbol=trade.symbol,
            side=trade.side.value,
            approved=decision.approved,
            is_unsuitable=decision.is_unsuitable,
            reason_code=decision.reason_code,
            details={"message": decision.message, "quantity": trade.quantity},
        )

        if not decision.approved:
            account.rejected_trades += 1
            if decision.is_unsuitable:
                account.unsuitable_blocked += 1
            return False

        px = prices[trade.symbol]
        notional = trade.quantity * px
        fee = notional * (self.fee_bps / 10_000.0)

        if trade.side == OrderSide.BUY:
            account.cash -= notional + fee
            account.positions[trade.symbol] = account.positions.get(trade.symbol, 0.0) + trade.quantity
        else:
            held = account.positions.get(trade.symbol, 0.0)
            sell_qty = min(held, trade.quantity) if not account.mandate.allow_shorting else trade.quantity
            gross = sell_qty * px
            sell_fee = gross * (self.fee_bps / 10_000.0)
            account.cash += gross - sell_fee
            account.positions[trade.symbol] = held - sell_qty

        account.executed_trades += 1
        self.ledger.record_trade(
            LedgerRecord(
                idempotency_key=trade.idempotency_key,
                run_id=run_id,
                day_index=day_index,
                trade_date=trade_date.isoformat(),
                account_id=account.mandate.account_id,
                symbol=trade.symbol,
                side=trade.side.value,
                quantity=trade.quantity,
                price=px,
                notional=round(notional, 6),
                fee=round(fee, 6),
                status="EXECUTED",
                reason=decision.reason_code,
            )
        )
        return True

    def stabilize_drift(
        self,
        run_id: str,
        day_index: int,
        trade_date: date,
        account: PortfolioState,
        prices: Dict[str, float],
        universe: Dict[str, AssetMetadata],
    ) -> None:
        """Trims single-asset, equity, or cash-floor drift caused by market price movements."""
        mandate = account.mandate
        nav = account.nav(prices)
        if nav <= 0.0:
            return

        # 1. Single-asset cap
        for sym, qty in list(account.positions.items()):
            px = prices.get(sym, 0.0)
            if qty > 1e-9 and px > 0.0:
                cap_val = mandate.max_single_asset_weight * nav
                cur_val = qty * px
                if cur_val > cap_val:
                    sell_qty = min(qty, (cur_val - cap_val) / px)
                    gross = sell_qty * px
                    fee = gross * (self.fee_bps / 10_000.0)
                    account.positions[sym] = qty - sell_qty
                    account.cash += gross - fee
                    account.executed_trades += 1
                    self.ledger.record_trade(
                        LedgerRecord(
                            idempotency_key=f"{run_id}:{day_index}:{account.mandate.account_id}:CAP:{sym}",
                            run_id=run_id,
                            day_index=day_index,
                            trade_date=trade_date.isoformat(),
                            account_id=account.mandate.account_id,
                            symbol=sym,
                            side="SELL",
                            quantity=sell_qty,
                            price=px,
                            notional=round(gross, 6),
                            fee=round(fee, 6),
                            status="EXECUTED",
                            reason="DRIFT_CAP_TRIM",
                        )
                    )

        # 2. Equity cap
        nav = account.nav(prices)
        eq_syms = [
            s for s, q in account.positions.items()
            if q > 1e-9 and s in universe and universe[s].asset_class == AssetClass.EQUITY and prices.get(s, 0.0) > 0.0
        ]
        eq_val = sum(account.positions[s] * prices[s] for s in eq_syms)
        max_eq_val = mandate.max_equity_weight * nav
        if eq_val > max_eq_val and eq_val > 0.0:
            excess = eq_val - max_eq_val
            for sym in eq_syms:
                if excess <= 1e-9:
                    break
                px = prices[sym]
                qty = account.positions[sym]
                trim_val = min(qty * px, excess * ((qty * px) / eq_val))
                sell_qty = min(qty, trim_val / px)
                gross = sell_qty * px
                fee = gross * (self.fee_bps / 10_000.0)
                account.positions[sym] = qty - sell_qty
                account.cash += gross - fee
                excess -= gross
                account.executed_trades += 1

        # 3. Cash reserve floor
        nav = account.nav(prices)
        target_cash = (mandate.min_cash_weight + 0.01) * nav
        if account.cash < target_cash:
            needed = target_cash - account.cash
            for sym, qty in list(account.positions.items()):
                if needed <= 1e-9:
                    break
                px = prices.get(sym, 0.0)
                meta = universe.get(sym)
                if qty > 1e-9 and px > 0.0 and meta and meta.risk_score <= mandate.max_risk_score:
                    sell_qty = min(qty, needed / px)
                    gross = sell_qty * px
                    fee = gross * (self.fee_bps / 10_000.0)
                    account.positions[sym] = qty - sell_qty
                    account.cash += gross - fee
                    needed -= gross
                    account.executed_trades += 1