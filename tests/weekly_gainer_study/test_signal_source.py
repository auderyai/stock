from __future__ import annotations

from datetime import date
from decimal import Decimal
import unittest

from krx_research_nextgen.models.screening import ScreeningResult
from krx_research_nextgen.services.weekly_gainer_study_service import WeeklyGainerSignalSource


class _Repository:
    def index_membership_as_of(self, *_): return "2026-12-04"


class _Screening:
    def run(self, _):
        return [ScreeningResult(
            "005930", "삼성전자", "KOSPI200", "2026-12-04", 100,
            change_pct=-2.5, rank=1, weekly_change_pct=12.5,
        )]


class WeeklyGainerSignalSourceTests(unittest.TestCase):
    def test_signal_uses_weekly_not_daily_return(self):
        signal = WeeklyGainerSignalSource(_Repository(), _Screening()).signals(
            "KOSPI200", date(2026, 12, 4),
        )[0]

        self.assertEqual(Decimal("12.5"), signal.weekly_return_pct)


if __name__ == "__main__": unittest.main()
