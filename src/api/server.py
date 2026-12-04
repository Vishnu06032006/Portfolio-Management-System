from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any, Dict

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from src.analytics.metrics import compute_analytics_report
from src.simulation.engine import TwoYearSimulationEngine

DASHBOARD_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Yubi Problem 5 — Autonomous Portfolio Management</title>
  <style>
    :root { --bg: #0b1120; --card: #111827; --border: #1f2937; --text: #f3f4f6; --muted: #9ca3af; --accent: #38bdf8; --ok: #22c55e; }
    * { box-sizing: border-box; font-family: system-ui, -apple-system, sans-serif; }
    body { margin: 0; background: var(--bg); color: var(--text); padding: 20px; }
    .wrap { max-width: 1180px; margin: 0 auto; }
    header { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; margin-bottom: 18px; }
    h1 { margin: 0; font-size: 1.3rem; }
    .controls { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
    input, button { background: var(--card); color: var(--text); border: 1px solid var(--border); padding: 8px 12px; border-radius: 8px; }
    button { background: var(--accent); color: #031525; font-weight: 700; cursor: pointer; border: none; }
    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr)); gap: 12px; margin-bottom: 18px; }
    .card { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 14px; }
    .label { color: var(--muted); font-size: 0.78rem; margin-bottom: 4px; }
    .val { font-size: 1.3rem; font-weight: 700; }
    .ok { color: var(--ok); }
    table { width: 100%; border-collapse: collapse; font-size: 0.86rem; }
    th, td { text-align: left; padding: 8px; border-bottom: 1px solid var(--border); }
    th { color: var(--muted); position: sticky; top: 0; background: var(--card); }
    .box { max-height: 360px; overflow-y: auto; }
    pre { background: #060a14; padding: 12px; border-radius: 8px; overflow-x: auto; font-size: 0.8rem; color: #cbd5e1; }
  </style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>Autonomous Portfolio Management System (50 Accounts · 24 Months)</h1>
      <div id="metaLine" style="color:var(--muted);font-size:0.84rem;">Loading latest simulation...</div>
    </div>
    <div class="controls">
      <label style="font-size:0.82rem;color:var(--muted)">Seed <input id="seed" type="number" value="42" style="width:76px"></label>
      <label style="font-size:0.82rem;color:var(--muted)">Shock Day <input id="shock" type="number" value="252" style="width:82px"></label>
      <button onclick="triggerRun()">Run 24M Simulation</button>
    </div>
  </header>

  <div class="grid">
    <div class="card"><div class="label">Compliance Breaches</div><div id="breaches" class="val ok">0</div></div>
    <div class="card"><div class="label">Unsuitable Trades Executed</div><div id="unsuitableExec" class="val ok">0</div></div>
    <div class="card"><div class="label">Executed Trades</div><div id="execTrades" class="val">0</div></div>
    <div class="card"><div class="label">Rejected / Blocked</div><div id="rejTrades" class="val">0 / 0</div></div>
    <div class="card"><div class="label">Sharpe / Max DD</div><div id="riskMetrics" class="val">-</div></div>
    <div class="card"><div class="label">Runtime</div><div id="durMs" class="val">-</div></div>
  </div>

  <div class="card" style="margin-bottom:18px;">
    <div class="label" style="margin-bottom:8px;">50 Client Accounts — Final NAV & Return %</div>
    <div class="box">
      <table>
        <thead><tr><th>Account</th><th>Final NAV ($)</th><th>Total Return (%)</th></tr></thead>
        <tbody id="accRows"></tbody>
      </table>
    </div>
  </div>

  <div class="card">
    <div class="label" style="margin-bottom:6px;">Raw API Payload (/simulation/latest)</div>
    <pre id="rawJson">Loading...</pre>
  </div>
</div>

<script>
async function loadLatest() {
  const res = await fetch('/simulation/latest');
  const data = await res.json();
  renderPayload(data);
}

async function triggerRun() {
  const seed = document.getElementById('seed').value || 42;
  const shock = document.getElementById('shock').value || 252;
  const res = await fetch(`/simulation/run?seed=${seed}&shock_day=${shock}`, { method: 'POST' });
  const data = await res.json();
  renderPayload(data);
}

function renderPayload(data) {
  const sim = data.simulation || {};
  const ana = data.analytics || {};
  document.getElementById('metaLine').textContent =
    `Run ID: ${sim.run_id || '-'} · Source: ${sim.source_type || '-'} · Accounts: ${sim.num_accounts || 50} · Days: ${sim.simulated_days || 503}`;
  document.getElementById('breaches').textContent = sim.compliance_breaches ?? 0;
  document.getElementById('unsuitableExec').textContent = sim.unsuitable_executed_trades ?? 0;
  document.getElementById('execTrades').textContent = sim.executed_trades ?? 0;
  document.getElementById('rejTrades').textContent = `${sim.rejected_trades ?? 0} / ${sim.unsuitable_blocked ?? 0}`;
  document.getElementById('riskMetrics').textContent = `${ana.sharpe_ratio ?? 0} / ${ana.max_drawdown_pct ?? 0}%`;
  document.getElementById('durMs').textContent = `${sim.duration_ms ?? 0} ms`;

  const navs = sim.final_navs || {};
  const rets = ana.per_account_return_pct || {};
  const ids = Object.keys(navs).sort();
  document.getElementById('accRows').innerHTML = ids.map(id => `
    <tr>
      <td><strong>${id}</strong></td>
      <td>$${Number(navs[id]).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</td>
      <td>${rets[id] ?? 0}%</td>
    </tr>
  `).join('');

  document.getElementById('rawJson').textContent = JSON.stringify(data, null, 2);
}

loadLatest();
</script>
</body>
</html>
"""


def create_app() -> FastAPI:
    app = FastAPI(title="Yubi Problem 5 - Autonomous Portfolio Management API", version="0.1.0")
    latest_cache: Dict[str, Any] = {}

    @app.get("/", response_class=HTMLResponse)
    def root_ui() -> str:
        return DASHBOARD_HTML

    @app.get("/health")
    def health() -> Dict[str, str]:
        return {"status": "ok"}

    @app.post("/simulation/run")
    def run_sim(seed: int = 42, shock_day: int = 252) -> Dict[str, Any]:
        engine = TwoYearSimulationEngine(seed=seed, shock_day_index=shock_day, db_path=":memory:")
        res = engine.run()
        engine.ledger.close()
        analytics = compute_analytics_report(res)
        payload = {
            "simulation": {
                "run_id": res.run_id,
                "source_type": res.source_type,
                "num_accounts": res.num_accounts,
                "simulated_days": res.simulated_days,
                "executed_trades": res.executed_trades,
                "rejected_trades": res.rejected_trades,
                "unsuitable_blocked": res.unsuitable_blocked,
                "compliance_breaches": res.compliance_breaches,
                "unsuitable_executed_trades": res.unsuitable_executed_trades,
                "duration_ms": res.duration_ms,
                "final_navs": res.final_navs,
            },
            "analytics": asdict(analytics),
        }
        latest_cache.clear()
        latest_cache.update(payload)
        return payload

    @app.get("/simulation/latest")
    def latest() -> Dict[str, Any]:
        if not latest_cache:
            return run_sim()
        return latest_cache

    @app.get("/api/summary")
    def api_summary() -> Dict[str, Any]:
        data = latest()
        sim = data["simulation"]
        return {
            "run_id": sim["run_id"],
            "compliance_breaches": sim["compliance_breaches"],
            "unsuitable_executed_trades": sim["unsuitable_executed_trades"],
            "analytics": data["analytics"],
            "raw": json.loads(json.dumps(data)),
        }

    return app


app = create_app()