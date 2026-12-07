from __future__ import annotations

from datetime import date
from decimal import Decimal
import unittest

from krx_research.weekly_gainer_study.models import PerformanceWriteResult, WeeklyGainerSignal
from krx_research.weekly_gainer_study.service import WeeklyGainerStudyService


WEEK = date(2026, 6, 5)


def _signals(universe: str):
    return [
        WeeklyGainerSignal(universe, WEEK, WEEK, rank, f"{rank:06d}", Decimal(31 - rank), Decimal(100))
        for rank in range(1, 31)
    ]


class _Source:
    def completed_week_ends(self, *_): return [WEEK]
    def signals(self, universe, _week): return _signals(universe)


class _Repository:
    def __init__(self, counts=None, performance=(60, 60), rebuild=False):
        self.counts = counts or {}; self.performance = PerformanceWriteResult(*performance); self.status = None
        self.rebuild = rebuild; self.events = []
    def ensure_schema(self): pass
    def latest_source_date(self): return WEEK
    def selection_counts(self): return self.counts
    def requires_event_rebuild(self, _): return self.rebuild
    def create_run(self, **_): return "run"
    def upsert_events(self, events):
        self.events.extend(events); self.rebuild = False
        return {name: sum(event.signal.index_universe == name for event in events) for name in ("KOSPI200", "KOSDAQ150")}
    def upsert_performance(self, _): return self.performance
    def total_event_count(self): return 60
    def complete_run(self, *_args, **_kwargs): self.status = "completed"
    def fail_run(self, _run, code): self.status = ("failed", code)


class WeeklyGainerStudyServiceTests(unittest.TestCase):
    def test_complete_week_writes_independent_top30_events(self):
        repository = _Repository()
        result = WeeklyGainerStudyService(_Source(), repository).run(mode="backfill", target_date=WEEK)
        self.assertEqual((30, 30), (result.actual_kospi200_count, result.actual_kosdaq150_count))
        self.assertEqual("completed", repository.status)

    def test_idempotent_run_skips_complete_selections(self):
        counts = {(name, WEEK): 30 for name in ("KOSPI200", "KOSDAQ150")}
        result = WeeklyGainerStudyService(_Source(), _Repository(counts)).run(mode="daily", target_date=WEEK)
        self.assertEqual((0, 0), (result.actual_kospi200_count, result.actual_kosdaq150_count))

    def test_formula_change_rebuilds_complete_selections(self):
        counts = {(name, WEEK): 30 for name in ("KOSPI200", "KOSDAQ150")}
        repository = _Repository(counts, rebuild=True)

        result = WeeklyGainerStudyService(_Source(), repository).run(mode="daily", target_date=WEEK)

        self.assertEqual(60, len(repository.events))
        self.assertEqual((30, 30), (result.actual_kospi200_count, result.actual_kosdaq150_count))

    def test_partial_selection_is_never_completed(self):
        repository = _Repository({("KOSPI200", WEEK): 29})
        with self.assertRaisesRegex(RuntimeError, "부분 선정"):
            WeeklyGainerStudyService(_Source(), repository).run(mode="daily", target_date=WEEK)
        self.assertEqual("failed", repository.status[0])

    def test_incomplete_performance_is_never_completed(self):
        repository = _Repository(performance=(60, 59))
        with self.assertRaisesRegex(RuntimeError, "평가 완전성"):
            WeeklyGainerStudyService(_Source(), repository).run(mode="daily", target_date=WEEK)
        self.assertEqual("failed", repository.status[0])


if __name__ == "__main__": unittest.main()
