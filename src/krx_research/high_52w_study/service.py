from __future__ import annotations

from datetime import date, timedelta
from typing import Protocol, Sequence

from .models import (
    FORMULA_VERSION,
    SIGNAL_START_DATE,
    High52WEvent,
    High52WRunResult,
    High52WSignal,
    PerformanceWriteResult,
)


class High52WSignalSource(Protocol):
    def trade_dates(self, start: date, end: date) -> list[date]: ...
    def signals(self, target: date) -> Sequence[High52WSignal]: ...


class High52WStudyRepository(Protocol):
    def ensure_schema(self) -> None: ...
    def latest_source_date(self) -> date: ...
    def last_completed_target(self) -> date | None: ...
    def existing_event_tickers(self) -> set[str]: ...
    def requires_event_rebuild(self, formula_version: int) -> bool: ...
    def create_run(self, *, target_date: date, mode: str, source_latest_date: date) -> str: ...
    def upsert_events(self, events: Sequence[High52WEvent]) -> int: ...
    def remove_outdated_events(self, formula_version: int) -> int: ...
    def upsert_performance(self, target_date: date) -> PerformanceWriteResult: ...
    def total_event_count(self) -> int: ...
    def complete_run(self, run_id: str, *, event_count: int, performance_count: int) -> None: ...
    def fail_run(self, run_id: str, error_code: str) -> None: ...


class High52WStudyService:
    """Owns first-event selection, idempotency and run completeness checks."""

    def __init__(
        self,
        signal_source: High52WSignalSource,
        repository: High52WStudyRepository,
        *,
        start_date: date = SIGNAL_START_DATE,
        daily_signal_limit: int = 500,
    ) -> None:
        self._signals = signal_source
        self._repository = repository
        self._start_date = start_date
        self._daily_signal_limit = daily_signal_limit

    def run(self, *, mode: str, target_date: date | None = None) -> High52WRunResult:
        if mode not in {"backfill", "daily"}:
            raise ValueError("mode는 backfill 또는 daily여야 합니다.")
        self._repository.ensure_schema()
        source_latest = self._repository.latest_source_date()
        target = target_date or source_latest
        if target > source_latest:
            raise ValueError(f"대상일 {target}은 원천 DB 최신일 {source_latest} 이후입니다.")
        if target < self._start_date:
            raise ValueError(f"대상일은 신호 시작일 {self._start_date} 이후여야 합니다.")

        run_id = self._repository.create_run(
            target_date=target,
            mode=mode,
            source_latest_date=source_latest,
        )
        try:
            rebuild = self._repository.requires_event_rebuild(FORMULA_VERSION)
            if rebuild and target != source_latest:
                raise RuntimeError("계산식 변경 재검증은 원천 DB 최신일까지 실행해야 합니다.")
            scan_start = self._start_date if rebuild else self._scan_start(mode, target)
            dates = self._signals.trade_dates(scan_start, target)
            if not dates or dates[-1] != target:
                raise RuntimeError("대상일까지의 저장 거래일을 완전하게 확인하지 못했습니다.")

            existing = self._repository.existing_event_tickers()
            known = set() if rebuild or mode == "backfill" else set(existing)
            pending: list[High52WEvent] = []
            for day in dates:
                signals = list(self._signals.signals(day))
                if len(signals) >= self._daily_signal_limit:
                    raise RuntimeError("일일 신고가 결과가 조회 한도에 도달해 완전성을 보장할 수 없습니다.")
                for signal in signals:
                    ticker = signal.ticker.strip().zfill(6)
                    if ticker in known:
                        continue
                    pending.append(High52WEvent(
                        ticker=ticker,
                        signal_date=signal.signal_date,
                        entry_close=signal.close,
                        prior_high_52w=signal.prior_high_52w,
                        source_last_date=source_latest,
                    ))
                    known.add(ticker)

            if rebuild and not pending:
                raise RuntimeError("계산식 변경 재검증 결과가 0건이므로 기존 사건을 보존합니다.")
            self._repository.upsert_events(pending)
            if rebuild:
                self._repository.remove_outdated_events(FORMULA_VERSION)
            performance = self._repository.upsert_performance(target)
            total_events = self._repository.total_event_count()
            event_count = max(0, total_events - len(existing))
            if total_events <= 0:
                raise RuntimeError("52주 신고가 사건이 0건이므로 완료 처리하지 않습니다.")
            if performance.expected_rows != performance.stored_rows:
                raise RuntimeError(
                    "일별 평가 완전성 검증 실패: "
                    f"expected={performance.expected_rows}, stored={performance.stored_rows}"
                )
            self._repository.complete_run(
                run_id,
                event_count=event_count,
                performance_count=performance.stored_rows,
            )
            return High52WRunResult(
                run_id=run_id,
                target_date=target,
                event_count=event_count,
                performance_count=performance.stored_rows,
                total_events=total_events,
            )
        except Exception as error:
            self._repository.fail_run(run_id, type(error).__name__)
            raise

    def _scan_start(self, mode: str, target: date) -> date:
        if mode == "backfill":
            return self._start_date
        completed = self._repository.last_completed_target()
        if completed is None:
            return self._start_date
        return min(max(self._start_date, completed + timedelta(days=1)), target)
