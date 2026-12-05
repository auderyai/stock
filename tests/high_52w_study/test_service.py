from __future__ import annotations

from datetime import date
from decimal import Decimal
import unittest

from krx_research.high_52w_study.models import High52WSignal, PerformanceWriteResult
from krx_research.high_52w_study.service import High52WStudyService


class _Signals:
    def __init__(self, values):
        self.values = values
        self.requested = []

    def trade_dates(self, start, end):
        return [day for day in sorted(self.values) if start <= day <= end]

    def signals(self, target):
        self.requested.append(target)
        return self.values[target]


class _Repository:
    def __init__(self, *, existing=(), completed=None, performance=(2, 2), rebuild=False):
        self.existing = set(existing)
        self.completed = completed
        self.performance = PerformanceWriteResult(*performance)
        self.events = []
        self.status = None
        self.rebuild = rebuild
        self.removed_outdated = False

    def ensure_schema(self): pass
    def latest_source_date(self): return date(2026, 6, 3)
    def last_completed_target(self): return self.completed
    def existing_event_tickers(self): return set(self.existing)
    def requires_event_rebuild(self, _): return self.rebuild
    def create_run(self, **_):
        return "run-1"
    def upsert_events(self, events):
        self.events.extend(events); self.existing.update(x.ticker for x in events); return len(events)
    def remove_outdated_events(self, _): self.removed_outdated = True; return 0
    def upsert_performance(self, _): return self.performance
    def total_event_count(self): return len(self.existing)
    def complete_run(self, _run_id, **_):
        self.status = "completed"
    def fail_run(self, _run_id, error_code): self.status = ("failed", error_code)


def _signal(ticker, day, close="100", high="99"):
    return High52WSignal(ticker, day, Decimal(close), Decimal(high))


class High52WStudyServiceTests(unittest.TestCase):
    def test_backfill_keeps_only_first_event_per_ticker(self):
        first, second, target = date(2026, 6, 1), date(2026, 6, 2), date(2026, 6, 3)
        signals = _Signals({
            first: [_signal("005930", first)],
            second: [_signal("005930", second), _signal("000660", second, "200", "190")],
            target: [],
        })
        repository = _Repository(performance=(3, 3))

        result = High52WStudyService(signals, repository).run(mode="backfill", target_date=target)

        self.assertEqual([event.ticker for event in repository.events], ["005930", "000660"])
        self.assertEqual(repository.events[0].shares, 100)
        self.assertEqual(repository.events[0].entry_value, Decimal("10000"))
        self.assertEqual(result.event_count, 2)
        self.assertEqual(repository.status, "completed")

    def test_daily_resumes_after_last_completed_target(self):
        target = date(2026, 6, 3)
        signals = _Signals({target: [_signal("005930", target)]})
        repository = _Repository(completed=date(2026, 6, 2), performance=(1, 1))

        High52WStudyService(signals, repository).run(mode="daily", target_date=target)

        self.assertEqual(signals.requested, [target])

    def test_formula_change_rebuilds_from_start_and_reconciles_events(self):
        first, target = date(2026, 6, 1), date(2026, 6, 3)
        signals = _Signals({first: [_signal("005930", first)], target: []})
        repository = _Repository(
            existing=("005930",), completed=date(2026, 6, 2),
            performance=(1, 1), rebuild=True,
        )

        High52WStudyService(signals, repository).run(mode="daily", target_date=target)

        self.assertEqual(signals.requested, [first, target])
        self.assertEqual([event.signal_date for event in repository.events], [first])
        self.assertTrue(repository.removed_outdated)

    def test_incomplete_performance_fails_run(self):
        target = date(2026, 6, 3)
        signals = _Signals({target: [_signal("005930", target)]})
        repository = _Repository(completed=date(2026, 6, 2), performance=(2, 1))

        with self.assertRaisesRegex(RuntimeError, "완전성"):
            High52WStudyService(signals, repository).run(mode="daily", target_date=target)

        self.assertEqual(repository.status[0], "failed")

    def test_zero_event_run_is_not_completed(self):
        target = date(2026, 6, 3)
        signals = _Signals({target: []})
        repository = _Repository(completed=date(2026, 6, 2), performance=(0, 0))

        with self.assertRaisesRegex(RuntimeError, "0건"):
            High52WStudyService(signals, repository).run(mode="daily", target_date=target)

        self.assertEqual(repository.status[0], "failed")


if __name__ == "__main__":
    unittest.main()
