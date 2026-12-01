from __future__ import annotations

from datetime import date
from unittest.mock import MagicMock
import unittest

from krx_research_nextgen.controllers.weekly_gainer_study_controller import WeeklyGainerStudyQueryController
from krx_research_nextgen.models.screen_catalog import SCREENS
from krx_research_nextgen.presentation.weekly_gainer_study import present_snapshot
from krx_research_nextgen.services.weekly_gainer_study_service import WeeklyGainerStudySnapshot


class WeeklyGainerGuiIntegrationTests(unittest.TestCase):
    def test_catalog_appends_update_and_query_as_26_and_27(self):
        self.assertEqual("weekly_gainer_study", SCREENS[25].action)
        self.assertEqual("weekly_gainer_study_results", SCREENS[26].action)
        self.assertTrue(SCREENS[25].database_only and SCREENS[26].database_only)

    def test_presenter_preserves_event_order_and_ticker_width(self):
        snapshot = WeeklyGainerStudySnapshot((
            {"index_universe": "KOSPI200", "selection_week_end": date(2026, 6, 5), "rank": 2, "ticker": "660"},
            {"index_universe": "KOSPI200", "selection_week_end": date(2026, 6, 5), "rank": 1, "ticker": "5930"},
        ), (), ())
        latest, _, _ = present_snapshot(snapshot)
        self.assertEqual([1, 2], latest["rank"].tolist())
        self.assertEqual(["005930", "000660"], latest["ticker"].tolist())

    def test_query_controller_delegates_export_to_common_service(self):
        service, exporter = MagicMock(), MagicMock()
        controller = WeeklyGainerStudyQueryController(service, exporter)
        controller.export("frame", "result.xlsx", "결과", {"ticker": "종목코드"})
        exporter.export_frame.assert_called_once_with(
            "frame", "result.xlsx", "결과", {"ticker": "종목코드"}
        )


if __name__ == "__main__": unittest.main()
