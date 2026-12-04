from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List

from src.simulation.engine import SimulationResult


@dataclass
class PortfolioAnalyticsReport:
    mean_total_return_pct: float
    annualized_volatility_pct: float
    sharpe_ratio: float
    max_drawdown_pct: float
    per_account_return_pct: Dict[str, float]


def _max_drawdown(curve: List[float]) -> float:
    if not curve:
        return 0.0
    peak = curve[0]
    max_dd = 0.0
    for val in curve:
        if val > peak:
            peak = val
        if peak > 0:
            dd = (peak - val) / peak
            if dd > max_dd:
                max_dd = dd
    return max_dd


def compute_analytics_report(result: SimulationResult, risk_free_annual: float = 0.04) -> PortfolioAnalyticsReport:
    curves = list(result.account_nav_curves.values())
    if not curves or len(curves[0]) < 2:
        return PortfolioAnalyticsReport(0.0, 0.0, 0.0, 0.0, {})

    num_steps = len(curves[0])
    avg_curve = [
        sum(c[i] for c in curves) / len(curves)
        for i in range(num_steps)
    ]

    daily_rets: List[float] = []
    for i in range(1, len(avg_curve)):
        p0 = max(avg_curve[i - 1], 1e-6)
        daily_rets.append((avg_curve[i] - p0) / p0)

    mean_ret = sum(daily_rets) / len(daily_rets) if daily_rets else 0.0
    var_ret = sum((r - mean_ret) ** 2 for r in daily_rets) / max(1, len(daily_rets) - 1)
    ann_vol = math.sqrt(max(0.0, var_ret)) * math.sqrt(252.0)

    total_ret = (avg_curve[-1] - avg_curve[0]) / max(avg_curve[0], 1e-6)
    ann_ret = (1.0 + total_ret) ** (252.0 / max(1, len(daily_rets))) - 1.0
    sharpe = ((ann_ret - risk_free_annual) / ann_vol) if ann_vol > 1e-9 else 0.0
    mdd = max(_max_drawdown(c) for c in curves)

    per_acc = {
        acc_id: round(((c[-1] - c[0]) / max(c[0], 1e-6)) * 100.0, 2)
        for acc_id, c in result.account_nav_curves.items()
    }

    return PortfolioAnalyticsReport(
        mean_total_return_pct=round(total_ret * 100.0, 2),
        annualized_volatility_pct=round(ann_vol * 100.0, 2),
        sharpe_ratio=round(sharpe, 3),
        max_drawdown_pct=round(mdd * 100.0, 2),
        per_account_return_pct=per_acc,
    )