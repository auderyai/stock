from __future__ import annotations

import os
import unittest
from unittest.mock import MagicMock, patch

import pandas as pd

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QSignalSpy
from PyQt6.QtWidgets import QApplication

from krx_research_nextgen.windows.weekly_gainer_study_window import WeeklyGainerStudyWindow


class WeeklyGainerStudyWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.app = QApplication.instance() or QApplication([])

    def test_common_actions_send_sorted_navigation_and_sync_mode(self):
        with patch.object(WeeklyGainerStudyWindow, "refresh"):
            window = WeeklyGainerStudyWindow(MagicMock())
        window.latest_table.set_frame(pd.DataFrame([
            {"ticker": "005930", "return_pct": 2.0},
            {"ticker": "000660", "return_pct": 10.0},
        ]))
        window.latest_table.model().sort(1, Qt.SortOrder.DescendingOrder)
        window.latest_table.selectRow(0); window.result_actions.sync_chart.setChecked(True)
        emitted = QSignalSpy(window.stock_requested)
        window.result_actions.chart_button.click()
        ticker, navigation, synchronized = emitted[0]
        self.assertEqual("000660", ticker)
        self.assertEqual(["000660", "005930"], [item["code"] for item in navigation["items"]])
        self.assertTrue(synchronized)
        window.close()


if __name__ == "__main__": unittest.main()
