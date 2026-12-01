from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal


FIRST_WEEK_END = date(2026, 6, 5)
FORMULA_VERSION = 1
TOP_COUNT = 30
VIRTUAL_SHARES = 100
UNIVERSES = ("KOSPI200", "KOSDAQ150")


@dataclass(frozen=True, slots=True)
class WeeklyGainerSignal:
    index_universe: str
    selection_week_end: date
    membership_as_of: date
    rank: int
    ticker: str
    weekly_return_pct: Decimal
    close: Decimal


@dataclass(frozen=True, slots=True)
class WeeklyGainerEvent:
    signal: WeeklyGainerSignal
    source_last_date: date
    shares: int = VIRTUAL_SHARES
    formula_version: int = FORMULA_VERSION

    @property
    def entry_value(self) -> Decimal:
        return self.signal.close * self.shares


@dataclass(frozen=True, slots=True)
class PerformanceWriteResult:
    expected_rows: int
    stored_rows: int


@dataclass(frozen=True, slots=True)
class WeeklyGainerRunResult:
    run_id: str
    target_date: date
    target_week_end: date
    expected_kospi200_count: int
    actual_kospi200_count: int
    expected_kosdaq150_count: int
    actual_kosdaq150_count: int
    performance_count: int
    total_events: int
