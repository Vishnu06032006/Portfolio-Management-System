from __future__ import annotations

import json
import os
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict

from src.analytics.metrics import compute_analytics_report
from src.simulation.engine import TwoYearSimulationEngine


def run_pipeline() -> Dict[str, Any]:
    seed = int(os.getenv("SIMULATION_SEED", "42"))
    shock_raw = os.getenv("SIMULATION_SHOCK_DAY", "252").strip()
    shock_day = int(shock_raw) if shock_raw.isdigit() else None
    capital = float(os.getenv("INITIAL_CAPITAL", "100000.0"))

    reports_dir = Path("reports")
    reports_dir.mkdir(parents=True, exist_ok=True)
    db_file = str(reports_dir / "portfolio_ledger.db")

    engine = TwoYearSimulationEngine(
        initial_capital=capital,
        seed=seed,
        shock_day_index=shock_day,
        db_path=db_file,
    )
    result = engine.run()
    analytics = compute_analytics_report(result)
    engine.ledger.close()

    report: Dict[str, Any] = {
        "problem": "Problem 5 - Autonomous Portfolio Management System",
        "run_id": result.run_id,
        "source_type": result.source_type,
        "num_accounts": result.num_accounts,
        "simulated_days": result.simulated_days,
        "executed_trades": result.executed_trades,
        "rejected_trades": result.rejected_trades,
        "unsuitable_blocked": result.unsuitable_blocked,
        "compliance_breaches": result.compliance_breaches,
        "unsuitable_executed_trades": result.unsuitable_executed_trades,
        "duration_ms": result.duration_ms,
        "analytics": {
            "mean_total_return_pct": analytics.mean_total_return_pct,
            "annualized_volatility_pct": analytics.annualized_volatility_pct,
            "sharpe_ratio": analytics.sharpe_ratio,
            "max_drawdown_pct": analytics.max_drawdown_pct,
        },
        "final_nav_summary": {
            "min": min(result.final_navs.values()) if result.final_navs else 0.0,
            "avg": round(sum(result.final_navs.values()) / max(1, len(result.final_navs)), 2),
            "max": max(result.final_navs.values()) if result.final_navs else 0.0,
        },
        "detail_export": asdict(analytics)["per_account_return_pct"],
    }

    (reports_dir / "latest_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> None:
    print(json.dumps(run_pipeline(), indent=2))


if __name__ == "__main__":
    main()