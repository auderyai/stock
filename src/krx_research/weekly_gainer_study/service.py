from __future__ import annotations

from datetime import date
from typing import Protocol, Sequence

from .models import (
    FIRST_WEEK_END,
    FORMULA_VERSION,
    TOP_COUNT,
    UNIVERSES,
    PerformanceWriteResult,
    WeeklyGainerEvent,
    WeeklyGainerRunResult,
    WeeklyGainerSignal,
)


class WeeklyGainerSignalSource(Protocol):
    def completed_week_ends(self, start: date, end: date) -> list[date]: ...
    def signals(self, universe: str, week_end: date) -> Sequence[WeeklyGainerSignal]: ...


class WeeklyGainerStudyRepository(Protocol):
    def ensure_schema(self) -> None: ...
    def latest_source_date(self) -> date: ...
    def selection_counts(self) -> dict[tuple[str, date], int]: ...
    def requires_event_rebuild(self, formula_version: int) -> bool: ...
    def create_run(self, *, target_date: date, target_week_end: date, mode: str, source_latest_date: date) -> str: ...
    def upsert_events(self, events: Sequence[WeeklyGainerEvent]) -> dict[str, int]: ...
    def upsert_performance(self, target_date: date) -> PerformanceWriteResult: ...
    def total_event_count(self) -> int: ...
    def complete_run(self, run_id: str, *, expected: dict[str, int], actual: dict[str, int], performance_count: int) -> None: ...
    def fail_run(self, run_id: str, error_code: str) -> None: ...


class WeeklyGainerStudyService:
    """Orchestrate SQL-backed weekly selection with strict completeness checks."""

    def __init__(self, signals: WeeklyGainerSignalSource, repository: WeeklyGainerStudyRepository) -> None:
        self._signals = signals
        self._repository = repository

    def run(self, *, mode: str, target_date: date | None = None) -> WeeklyGainerRunResult:
        if mode not in {"backfill", "daily"}:
            raise ValueError("mode는 backfill 또는 daily여야 합니다.")
        self._repository.ensure_schema()
        source_latest = self._repository.latest_source_date()
        target = target_date or source_latest
        if not FIRST_WEEK_END <= target <= source_latest:
            raise ValueError(f"대상일은 {FIRST_WEEK_END}부터 원천 최신일 {source_latest}까지여야 합니다.")
        weeks = self._signals.completed_week_ends(FIRST_WEEK_END, target)
        if not weeks:
            raise RuntimeError("완료된 분석 주가 없습니다.")
        run_id = self._repository.create_run(
            target_date=target,
            target_week_end=weeks[-1],
            mode=mode,
            source_latest_date=source_latest,
        )
        try:
            known = self._repository.selection_counts()
            rebuild = self._repository.requires_event_rebuild(FORMULA_VERSION)
            if rebuild and target != source_latest:
                raise RuntimeError("계산식 변경 재검증은 원천 DB 최신일까지 실행해야 합니다.")
            expected = dict.fromkeys(UNIVERSES, 0)
            pending: list[WeeklyGainerEvent] = []
            for week_end in weeks:
                for universe in UNIVERSES:
                    count = known.get((universe, week_end), 0)
                    if count not in {0, TOP_COUNT}:
                        raise RuntimeError(f"부분 선정 자료가 있습니다: {universe} {week_end} {count}/{TOP_COUNT}")
                    if count == TOP_COUNT and not rebuild:
                        continue
                    rows = list(self._signals.signals(universe, week_end))
                    if len(rows) != TOP_COUNT or {row.rank for row in rows} != set(range(1, TOP_COUNT + 1)):
                        raise RuntimeError(f"Top30 완전성 검증 실패: {universe} {week_end} {len(rows)}/{TOP_COUNT}")
                    pending.extend(WeeklyGainerEvent(row, source_latest) for row in rows)
                    expected[universe] += TOP_COUNT

            actual = self._repository.upsert_events(pending)
            if actual != expected:
                raise RuntimeError(f"사건 저장 완전성 검증 실패: expected={expected}, actual={actual}")
            if self._repository.requires_event_rebuild(FORMULA_VERSION):
                raise RuntimeError("계산식 변경 사건 재검증이 완료되지 않았습니다.")
            performance = self._repository.upsert_performance(target)
            total_events = self._repository.total_event_count()
            if total_events <= 0:
                raise RuntimeError("주간 상승률 사건이 0건이므로 완료 처리하지 않습니다.")
            if performance.expected_rows != performance.stored_rows:
                raise RuntimeError(
                    "일별 평가 완전성 검증 실패: "
                    f"expected={performance.expected_rows}, stored={performance.stored_rows}"
                )
            self._repository.complete_run(
                run_id,
                expected=expected,
                actual=actual,
                performance_count=performance.stored_rows,
            )
            return WeeklyGainerRunResult(
                run_id,
                target,
                weeks[-1],
                expected["KOSPI200"],
                actual["KOSPI200"],
                expected["KOSDAQ150"],
                actual["KOSDAQ150"],
                performance.stored_rows,
                total_events,
            )
        except Exception as error:
            self._repository.fail_run(run_id, type(error).__name__)
            raise
