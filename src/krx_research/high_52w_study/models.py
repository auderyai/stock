from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal


SIGNAL_START_DATE = date(2026, 6, 1)
FORMULA_VERSION = 2
VIRTUAL_SHARES = 100


@dataclass(frozen=True, slots=True)
class High52WSignal:
    ticker: str
    signal_date: date
    close: Decimal
    prior_high_52w: Decimal


@dataclass(frozen=True, slots=True)
class High52WEvent:
    ticker: str
    signal_date: date
    entry_close: Decimal
    prior_high_52w: Decimal
    source_last_date: date
    shares: int = VIRTUAL_SHARES
    formula_version: int = FORMULA_VERSION

    @property
    def entry_value(self) -> Decimal:
        return self.entry_close * self.shares


@dataclass(frozen=True, slots=True)
class PerformanceWriteResult:
    expected_rows: int
    stored_rows: int


@dataclass(frozen=True, slots=True)
class High52WRunResult:
    run_id: str
    target_date: date
    event_count: int
    performance_count: int
    total_events: int
