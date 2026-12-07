from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from krx_research.weekly_gainer_study import WeeklyGainerSignal, WeeklyGainerStudyService
from krx_research.weekly_gainer_study.models import FIRST_WEEK_END
from krx_research_nextgen.models.screening import ScreeningKind, ScreeningQuery


class WeeklyGainerSignalSource:
    """Adapt the canonical SQL screener to the weekly-study signal contract."""

    def __init__(self, repository, screening) -> None:
        self._repository, self._screening = repository, screening

    def completed_week_ends(self, start: date, end: date) -> list[date]:
        dates = [
            date.fromisoformat(value)
            for value in self._repository.period_trade_dates(
                start.isoformat(), end.isoformat(), weekly=True
            )
        ]
        current_week = end - timedelta(days=end.weekday())
        return [day for day in dates if day < current_week or end.weekday() >= 4]

    def stored_target(self, start: date, end: date) -> date:
        dates = self._repository.period_trade_dates(start.isoformat(), end.isoformat())
        if not dates:
            raise ValueError(f"{start}부터 {end}까지 저장된 거래일이 없습니다.")
        return date.fromisoformat(dates[-1])

    def signals(self, universe: str, week_end: date) -> list[WeeklyGainerSignal]:
        membership_as_of = date.fromisoformat(
            self._repository.index_membership_as_of(universe, week_end.isoformat())
        )
        rows = self._screening.run(ScreeningQuery(
            ScreeningKind.WEEKLY_GAINERS,
            limit=30,
            market=universe,
            as_of_date=week_end.isoformat(),
        ))
        return [
            WeeklyGainerSignal(
                universe,
                week_end,
                membership_as_of,
                row.rank,
                row.stock_code,
                Decimal(str(row.weekly_change_pct)),
                Decimal(str(row.close)),
            )
            for row in rows
            if row.weekly_change_pct is not None
        ]


class WeeklyGainerStudyApplicationService:
    def __init__(self, signals: WeeklyGainerSignalSource, repository_factory: Callable) -> None:
        self._signals, self._repository_factory = signals, repository_factory

    def run(self, target: date):
        with self._repository_factory() as repository:
            return WeeklyGainerStudyService(self._signals, repository).run(
                mode="daily",
                target_date=self._signals.stored_target(FIRST_WEEK_END, target),
            )


@dataclass(frozen=True, slots=True)
class WeeklyGainerStudySnapshot:
    latest: tuple[dict, ...]
    horizons: tuple[dict, ...]
    runs: tuple[dict, ...]


class WeeklyGainerStudyQueryService:
    def __init__(self, repository_factory: Callable) -> None:
        self._repository_factory = repository_factory

    def snapshot(self) -> WeeklyGainerStudySnapshot:
        with self._repository_factory() as repository:
            return WeeklyGainerStudySnapshot(
                tuple(repository.latest_performance()),
                tuple(repository.horizon_stats()),
                tuple(repository.recent_runs()),
            )
