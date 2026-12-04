from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from typing import Dict, List, Tuple

from src.market_data.schemas import MarketBar, MarketDatasetBundle, MarketRegime


def _valid_pos(x: float) -> bool:
    return isinstance(x, (int, float)) and not math.isnan(x) and not math.isinf(x) and x > 0.0


@dataclass
class MarketPreprocessor:
    """Deduplicates, sorts chronologically, and forward-fills missing bars without look-ahead."""

    def clean(
        self,
        raw_bars: List[MarketBar],
        source_type: str,
        source_label: str,
        seed: int,
        asset_metadata: Dict,
    ) -> MarketDatasetBundle:
        warnings: List[str] = []
        deduped: Dict[Tuple[date, str], MarketBar] = {}
        dups = 0
        for b in raw_bars:
            key = (b.trade_date, b.symbol)
            if key in deduped:
                dups += 1
            deduped[key] = b
        if dups:
            warnings.append(f"Deduplicated {dups} market bar records.")

        ordered = sorted(deduped.values(), key=lambda x: (x.trade_date, x.symbol))
        all_dates = sorted({x.trade_date for x in ordered})
        all_symbols = sorted({x.symbol for x in ordered})

        by_sym: Dict[str, Dict[date, MarketBar]] = {s: {} for s in all_symbols}
        for b in ordered:
            by_sym[b.symbol][b.trade_date] = b

        cleaned: List[MarketBar] = []
        imputed = 0
        for sym in all_symbols:
            last_close: float | None = None
            for d in all_dates:
                bar = by_sym[sym].get(d)
                if bar is not None and _valid_pos(bar.close):
                    last_close = bar.close
                    high_v = max(bar.high, bar.open, bar.close) if _valid_pos(bar.high) else max(bar.open, bar.close)
                    low_v = min(bar.low, bar.open, bar.close) if _valid_pos(bar.low) else min(bar.open, bar.close)
                    vol_v = bar.volume if (not math.isnan(bar.volume) and not math.isinf(bar.volume) and bar.volume >= 0.0) else 0.0
                    cleaned.append(
                        MarketBar(
                            trade_date=bar.trade_date,
                            symbol=bar.symbol,
                            asset_class=bar.asset_class,
                            open=bar.open if _valid_pos(bar.open) else bar.close,
                            high=high_v,
                            low=low_v,
                            close=bar.close,
                            volume=vol_v,
                            risk_score=bar.risk_score,
                            spread_bps=bar.spread_bps if _valid_pos(bar.spread_bps) else 5.0,
                            regime=bar.regime,
                            is_imputed=bar.is_imputed,
                        )
                    )
                else:
                    fallback = last_close if last_close is not None else 100.0
                    meta = asset_metadata.get(sym)
                    imputed += 1
                    cleaned.append(
                        MarketBar(
                            trade_date=d,
                            symbol=sym,
                            asset_class=bar.asset_class if bar else meta.asset_class,
                            open=fallback,
                            high=fallback,
                            low=fallback,
                            close=fallback,
                            volume=0.0,
                            risk_score=bar.risk_score if bar else meta.risk_score,
                            spread_bps=15.0,
                            regime=bar.regime if bar else MarketRegime.NORMAL,
                            is_imputed=True,
                        )
                    )

        if imputed:
            warnings.append(f"Imputed {imputed} missing/invalid bars via forward-fill.")

        cleaned.sort(key=lambda x: (x.trade_date, x.symbol))
        return MarketDatasetBundle(
            source_type=source_type,
            source_label=source_label,
            seed=seed,
            bars=cleaned,
            dates=all_dates,
            symbols=all_symbols,
            asset_metadata=asset_metadata,
            warnings=warnings,
        )


def point_in_time_slice(bundle: MarketDatasetBundle, step_index: int) -> List[MarketBar]:
    if step_index < 0 or not bundle.dates:
        return []
    clamped = min(step_index, len(bundle.dates) - 1)
    cutoff = bundle.dates[clamped]
    return [b for b in bundle.bars if b.trade_date <= cutoff]