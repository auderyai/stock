from __future__ import annotations

from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock
import unittest

import pandas as pd

from krx_research.high_52w_study.models import High52WRunResult
from krx_research_nextgen.controllers.high_52w_study_controller import High52WStudyController
from krx_research_nextgen.controllers.high_52w_study_controller import (
    High52WStudyQueryController,
)
from krx_research_nextgen.models.screen_catalog import SCREENS
from krx_research_nextgen.presentation.high_52w_study import present_snapshot
from krx_research_nextgen.services.high_52w_study_service import (
    High52WStudyApplicationService,
    High52WStudyQueryService,
    High52WStudySnapshot,
)
from krx_research_nextgen.services.screening_export_service import ScreeningExportService


class _Repository:
    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass


class High52WGuiIntegrationTests(unittest.TestCase):
    def test_catalog_appends_study_as_number_24(self):
        self.assertEqual(len(SCREENS), 27)
        self.assertEqual(SCREENS[23].action, "high_52w_study")
        self.assertIsNone(SCREENS[23].kind)
        self.assertTrue(SCREENS[23].database_only)

    def test_catalog_appends_result_window_as_number_25(self):
        self.assertEqual(SCREENS[24].action, "high_52w_study_results")
        self.assertIsNone(SCREENS[24].kind)
        self.assertTrue(SCREENS[24].database_only)

    def test_service_resolves_weekend_to_latest_stored_session(self):
        signals = MagicMock()
        signals.trade_dates.return_value = [date(2026, 6, 5)]
        expected = High52WRunResult("run", date(2026, 6, 5), 1, 2, 3)
        study = MagicMock()
        study.run.return_value = expected

        with unittest.mock.patch(
            "krx_research_nextgen.services.high_52w_study_service.High52WStudyService",
            return_value=study,
        ):
            result = High52WStudyApplicationService(
                signals,
                _Repository,
            ).run(date(2026, 6, 7))

        self.assertEqual(result, expected)
        study.run.assert_called_once_with(mode="daily", target_date=date(2026, 6, 5))

    def test_controller_delegates_without_database_logic(self):
        service = MagicMock()
        controller = High52WStudyController(service)

        controller.run(date(2026, 6, 5))

        service.run.assert_called_once_with(date(2026, 6, 5))

    def test_query_service_and_controller_use_read_only_snapshot_boundary(self):
        repository = _Repository()
        repository.latest_performance = MagicMock(return_value=[{"ticker": "5930"}])
        repository.horizon_stats = MagicMock(return_value=[{"holding_session": 5}])
        repository.recent_runs = MagicMock(return_value=[{"status": "completed"}])
        service = High52WStudyQueryService(lambda: repository)
        exporter = MagicMock()
        controller = High52WStudyQueryController(service, exporter)

        snapshot = controller.snapshot()

        self.assertEqual(snapshot.latest[0]["ticker"], "5930")
        self.assertEqual(snapshot.horizons[0]["holding_session"], 5)
        self.assertEqual(snapshot.runs[0]["status"], "completed")

        controller.export("frame", "result.xlsx", "결과", {"ticker": "종목코드"})
        exporter.export_frame.assert_called_once_with(
            "frame", "result.xlsx", "결과", {"ticker": "종목코드"}
        )

    def test_presenter_keeps_ticker_text_and_sorts_return_descending(self):
        snapshot = High52WStudySnapshot(
            latest=(
                {"ticker": "660", "return_pct": 1.0},
                {"ticker": "5930", "return_pct": 2.0},
            ),
            horizons=(),
            runs=(),
        )

        latest, horizons, runs = present_snapshot(snapshot)

        self.assertEqual(latest.ticker.tolist(), ["005930", "000660"])
        self.assertTrue(horizons.empty)
        self.assertTrue(runs.empty)

    def test_common_export_service_writes_presented_frame(self):
        from openpyxl import load_workbook

        with TemporaryDirectory(dir=Path.cwd()) as directory:
            target = Path(directory) / "high-52w.xlsx"
            ScreeningExportService().export_frame(
                pd.DataFrame([{"ticker": "005930", "return_pct": 2.5}]),
                str(target),
                "종목별 수익률",
                {"ticker": "종목코드", "return_pct": "누적수익률(%)"},
            )

            sheet = load_workbook(target).active
            self.assertEqual("종목별 수익률", sheet.title)
            self.assertEqual(["종목코드", "누적수익률(%)"], [cell.value for cell in sheet[1]])
            self.assertEqual(["005930", "2.5"], [cell.value for cell in sheet[2]])


if __name__ == "__main__":
    unittest.main()
