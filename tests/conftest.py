from __future__ import annotations

import pytest

from src.market_data.pipeline import load_24m_market_data
from src.market_data.schemas import MarketDatasetBundle
from src.portfolio.models import PortfolioState, build_fifty_client_accounts


@pytest.fixture
def sample_bundle() -> MarketDatasetBundle:
    return load_24m_market_data(trading_days=504, seed=42, shock_day_index=252)


@pytest.fixture
def fifty_accounts() -> list[PortfolioState]:
    return build_fifty_client_accounts(initial_capital=100_000.0)