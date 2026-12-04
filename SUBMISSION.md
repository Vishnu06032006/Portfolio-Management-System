Submission Header: Problem 5 - Autonomous Portfolio Management System
Candidate Name: Vishnuvardhan K
Institution & Roll Identifier: College of Engineering, Guindy, Anna University | 2023103569
GitHub Repository Link: https://github.com/vishnuvardhank/yubi-assignment-2023103569
Target Commit Hash: 0000000000000000000000000000000000000000

## 1. Problem Definition
Engineer a multi-agent system to manage 50 distinct client accounts continuously across a 24-month horizon with zero compliance breaches and zero unsuitable executed trades.

## 2. Solution Approach with Use Case
- Models 50 isolated client accounts across Conservative, Moderate, and Aggressive risk tiers with individual risk score ceilings, single-asset concentration limits, equity exposure caps, minimum cash floors, and restricted symbols/asset classes.
- Coordinates specialized agents chronologically across 504 trading days, validating every proposed order before execution and auditing invariants after each step.
- Trade-off: Deterministic compliance and accounting code authorizes trades rather than autonomous LLM decisions, ensuring zero reliance on paid external APIs and full auditability.

## 3. User Interface Design
FastAPI exposes `/`, `/health`, `/simulation/run`, `/simulation/latest`, and `/api/summary`, rendering a financial dashboard with compliance counters, trade counts, Sharpe ratio, maximum drawdown, runtime, and per-account NAV and return metrics across all 50 accounts.

## 4. System Architecture and Technical Approach
- Layered Python modules under `src/`: `market_data` (ingestion, deduplication, non-look-ahead forward-fill, point-in-time slices), `portfolio` (isolated accounts and mandates), `agents` & `orchestration` (profiling, market analysis, risk/volatility-adjusted allocation, order generation, monitoring), `compliance` (pre-trade suitability/caps and post-trade invariant audit), `execution` (idempotent settlement and drift stabilization), `database` (SQLite ledger, compliance audit log, and NAV snapshots), `analytics` (return, annualized volatility, Sharpe ratio, max drawdown), and `api` (FastAPI).
- Allocation weights combine risk stability, volatility penalty, and rolling momentum subject to client limits and cash buffers without hardcoded trade sequences.

## 5. Invariants, Concurrency and Edge Conditions
- Enforces strict account isolation, non-negative cash and holdings (with shorting disabled), zero unsuitable or restricted trades, idempotent trade keys, ledger reconciliation, and zero look-ahead bias.
- Handles missing/NaN prices, duplicate records, market shocks, invalid quantities, and duplicate retry attempts.

## 6. Empirical Benchmarks and Performance Metrics
- Measured locally in Python 3.13 on a 24-month (504-day, seed=42, shock_day=252) run across 50 accounts: `compliance_breaches = 0`, `unsuitable_executed_trades = 0`, and full simulation + `pytest` runs complete in a few seconds (well within the 3-minute limit).

## 7. Trade-Off Analysis and Scalability Limits
- Sequential per-account validation and drift stabilization prioritize strict invariant correctness over peak raw throughput; scaling 10x (500+ accounts or higher-frequency ticks) calls for account-sharded workers, vectorized return/risk calculations, and batch database writes.

## 8. AI Assistance Audit Log
- AI assistance was used for architecture scaffolding, module drafting, and test generation; all logic and invariants are verified with `pytest`.
- Flaw & Fix Log: Market price appreciation between rebalance intervals caused residual cash/concentration drift when audited daily; resolved by adding post-rebalance mandate drift stabilization and strict pre/post-trade invariant checks so `compliance_breaches` remains `0` in normal and shock runs.