from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Dict, Optional

from src.market_data.preprocessor import MarketPreprocessor
from src.market_data.schemas import AssetMetadata, MarketDatasetBundle
from src.market_data.sources import DEFAULT_UNIVERSE, generate_synthetic_24m_bars, load_csv_market_bars


@dataclass
class MarketDataPipeline:
    universe: Dict[str, AssetMetadata] = None  # type: ignore[assignment]
    preprocessor: MarketPreprocessor = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.universe is None:
            self.universe = dict(DEFAULT_UNIVERSE)
        if self.preprocessor is None:
            self.preprocessor = MarketPreprocessor()

    def build_bundle(
        self,
        csv_path: Optional[str | Path] = None,
        trading_days: int = 504,
        seed: int = 42,
        start_date: date = date(2024, 1, 2),
        shock_day_index: Optional[int] = 252,
    ) -> MarketDatasetBundle:
        if csv_path is not None and Path(csv_path).exists():
            raw = load_csv_market_bars(csv_path, universe=self.universe)
            return self.preprocessor.clean(raw, "historical_csv", str(csv_path), seed, self.universe)
        raw = generate_synthetic_24m_bars(
            trading_days=trading_days,
            seed=seed,
            start_date=start_date,
            shock_day_index=shock_day_index,
            universe=self.universe,
        )
        return self.preprocessor.clean(
            raw,
            "synthetic_seeded",
            f"seeded_24m(seed={seed},shock={shock_day_index})",
            seed,
            self.universe,
        )


def load_24m_market_data(
    csv_path: Optional[str | Path] = None,
    trading_days: int = 504,
    seed: int = 42,
    shock_day_index: Optional[int] = 252,
) -> MarketDatasetBundle:
    return MarketDataPipeline().build_bundle(
        csv_path=csv_path,
        trading_days=trading_days,
        seed=seed,
        shock_day_index=shock_day_index,
    )