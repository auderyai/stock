from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from krx_research.high_52w_study import High52WSignal, High52WStudyService
from krx_research.high_52w_study.models import SIGNAL_START_DATE
from krx_research_nextgen.models.screening import ScreeningKind, ScreeningQuery
from krx_research_nextgen.repositories.screening_repository import ScreeningRepository
from krx_research_nextgen.services.screening_service import ScreeningService


class ScreeningSignalSource:
    """Reuse the canonical screener as the study's read-only signal source."""

    def __init__(
        self,
        repository: ScreeningRepository,
        screening: ScreeningService,
    ) -> None:
        self._repository = repository
        self._screening = screening

    def trade_dates(self, start: date, end: date) -> list[date]:
        return [
            date.fromisoformat(value)
            for value in self._repository.period_trade_dates(
                start.isoformat(), end.isoformat()
            )
        ]

    def signals(self, target: date) -> list[High52WSignal]:
        rows = self._screening.run(ScreeningQuery(
            ScreeningKind.HIGH_52W,
            limit=500,
            market="KOSPI+KOSDAQ",
            as_of_date=target.isoformat(),
        ))
        return [
            High52WSignal(
                ticker=row.stock_code,
                signal_date=date.fromisoformat(row.trade_date),
                close=Decimal(str(row.close)),
                prior_high_52w=Decimal(str(row.high_52w)),
            )
            for row in rows
            if row.high_52w is not None
        ]


class High52WStudyApplicationService:
    """Resolve the stored target session and open the write repository lazily."""

    def __init__(
        self,
        signals: ScreeningSignalSource,
        repository_factory: Callable,
    ) -> None:
        self._signals = signals
        self._repository_factory = repository_factory

    def run(self, target: date):
        dates = self._signals.trade_dates(SIGNAL_START_DATE, target)
        if not dates:
            raise ValueError(
                f"{SIGNAL_START_DATE}부터 {target}까지 저장된 거래일이 없습니다."
            )
        resolved_target = dates[-1]
        with self._repository_factory() as repository:
            return High52WStudyService(self._signals, repository).run(
                mode="daily",
                target_date=resolved_target,
            )


@dataclass(frozen=True)
class High52WStudySnapshot:
    latest: tuple[dict, ...]
    horizons: tuple[dict, ...]
    runs: tuple[dict, ...]


class High52WStudyQueryService:
    """Load one consistent read-only snapshot for the result window."""

    def __init__(self, repository_factory: Callable) -> None:
        self._repository_factory = repository_factory

    def snapshot(self) -> High52WStudySnapshot:
        with self._repository_factory() as repository:
            return High52WStudySnapshot(
                tuple(repository.latest_performance()),
                tuple(repository.horizon_stats()),
                tuple(repository.recent_runs()),
            )
