# Yubi Engineering Campus Challenge — Problem 5: Autonomous Portfolio Management System

Multi-agent portfolio management system managing **50 distinct client accounts** continuously across a **24-month simulated horizon** with pre-trade suitability gates, deterministic compliance invariant checks, SQLite audit/ledger persistence, quantitative analytics, and a FastAPI dashboard.

## One-Command Execution

Run the full build, 24-month simulation, and test suite (completes well within the 3-minute budget):

```bash
docker compose up --build --abort-on-container-exit"# Portfolio-Management-System" 
"# yubi-challenge-5" 
