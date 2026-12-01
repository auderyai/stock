from __future__ import annotations

import os
import unittest
from unittest.mock import MagicMock, patch

import pandas as pd

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QSignalSpy
from PyQt6.QtWidgets import QApplication

from krx_research_nextgen.windows.high_52w_study_window import High52WStudyWindow
from krx_research_nextgen.windows.stage4_main_window import Stage4MainWindow


class High52WStudyWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_chart_request_uses_selected_ticker_and_current_sorted_results(self) -> None:
        with patch.object(High52WStudyWindow, "refresh"):
            window = High52WStudyWindow(object())
        window.latest_table.set_frame(pd.DataFrame([
            {"ticker": "005930", "return_pct": 2.0},
            {"ticker": "000660", "return_pct": 10.0},
        ]))
        window.latest_table.model().sort(1, Qt.SortOrder.DescendingOrder)
        window.latest_table.selectRow(0)
        window.result_actions.sync_chart.setChecked(True)
        emitted = QSignalSpy(window.stock_requested)

        window.result_actions.chart_button.click()

        self.assertEqual(1, len(emitted))
        ticker, navigation, synchronized = emitted[0]
        self.assertEqual("000660", ticker)
        self.assertEqual(
            ["000660", "005930"],
            [item["code"] for item in navigation["items"]],
        )
        self.assertEqual(High52WStudyWindow.CHART_TITLE, navigation["title"])
        self.assertTrue(synchronized)
        window.close()

    def test_chart_request_is_ignored_without_a_selected_result(self) -> None:
        with patch.object(High52WStudyWindow, "refresh"):
            window = High52WStudyWindow(object())
        emitted = QSignalSpy(window.stock_requested)

        window.result_actions.chart_button.click()

        self.assertEqual(0, len(emitted))
        window.close()

    def test_export_delegates_current_sorted_tab_to_controller(self) -> None:
        controller = MagicMock()
        with patch.object(High52WStudyWindow, "refresh"):
            window = High52WStudyWindow(controller)
        window.latest_table.set_frame(pd.DataFrame([
            {"ticker": "005930", "return_pct": 2.0},
            {"ticker": "000660", "return_pct": 10.0},
        ]))
        window.latest_table.model().sort(1, Qt.SortOrder.DescendingOrder)
        window._tasks.submit = MagicMock()

        with patch(
            "krx_research_nextgen.windows.return_study_window.QFileDialog.getSaveFileName",
            return_value=("result.xlsx", "Excel (*.xlsx)"),
        ):
            window.result_actions.export_button.click()

        job = window._tasks.submit.call_args.args[0]
        job()
        arguments = controller.export.call_args.args
        exported = arguments[0]
        self.assertEqual(["000660", "005930"], exported["ticker"].tolist())
        self.assertEqual(("result.xlsx", "종목별 수익률"), arguments[1:3])
        self.assertEqual("종목코드", arguments[3]["ticker"])
        window.close()

    def test_same_chart_mode_is_delegated_to_existing_main_chart_flow(self) -> None:
        main = MagicMock()
        navigation = {"title": "52주 신고가 수익률"}

        Stage4MainWindow.open_stock_chart(main, "005930", navigation, True)

        main.result_actions.sync_chart.setChecked.assert_called_once_with(True)
        self.assertIs(navigation, main._navigation_context)
        main._open_chart.assert_called_once_with("005930", "52주 신고가 수익률")


if __name__ == "__main__":
    unittest.main()
