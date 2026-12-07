from __future__ import annotations

import os
from types import SimpleNamespace
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from krx_research_nextgen.models.chart_data import ChartDisplayOptions

try:
    from PyQt6.QtWidgets import QApplication
    from krx_research_nextgen.widgets.chart_controls import ChartControlPanel
    from krx_research_nextgen.windows.chart_window import ChartWindow
    from krx_research_nextgen.windows.stage4_main_window import Stage4MainWindow
except ModuleNotFoundError:
    QApplication = ChartControlPanel = ChartWindow = Stage4MainWindow = None


class _Runner:
    def __init__(self): self.request = None
    def submit(self, fn, **kwargs): self.request = fn(); kwargs["on_result"](self.request)


class _Window:
    def __init__(self, options):
        self._options, self.status, self.bundle = options, SimpleNamespace(setText=lambda _text: None), None
        self.navigation_updates = []
    def display_options(self): return self._options
    def begin_load(self, code): self.code = code
    def show(self): pass
    def raise_(self): pass
    def isVisible(self): return True
    def show_bundle(self, code, bundle, _title=None): self.bundle = (code, bundle)
    def set_navigation_data(self, *args): self.navigation_updates.append(args)


class ChartDisplayOptionsTests(unittest.TestCase):
    def test_full_period_maps_to_full_history_load_limit(self):
        self.assertEqual(100_000, ChartDisplayOptions(timeframe="w", bars=0).load_limit)


@unittest.skipIf(QApplication is None, "PyQt6 chart runtime is not installed")
class NextgenChartDisplayOptionsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.app = QApplication.instance() or QApplication([])

    def test_control_panel_round_trips_every_visible_selection(self):
        panel = ChartControlPanel()
        selected = ChartDisplayOptions(
            timeframe="W", bars=320, profile_bins=12, volume=False, rsi=False,
            macd=True, stochastic=False, institution=True, foreign=True, individual=True,
        )
        panel.set_options(selected)
        self.assertEqual(selected, panel.options())

    def test_window_applies_every_indicator_selection(self):
        window = ChartWindow()
        selected = ChartDisplayOptions(
            volume=False, rsi=True, macd=False, stochastic=True,
            institution=True, foreign=False, individual=True,
        )
        window.set_display_options(selected)

        self.assertTrue(window.chart.ax_volume.ax_widget.isHidden())
        self.assertFalse(window.chart.ax_rsi.ax_widget.isHidden())
        self.assertTrue(window.chart.ax_macd.ax_widget.isHidden())
        self.assertFalse(window.chart.ax_stochastic.ax_widget.isHidden())
        self.assertFalse(window.chart.ax_investor.ax_widget.isHidden())
        window.close()

    def test_ticker_change_uses_current_chart_selection(self):
        options = ChartDisplayOptions(timeframe="W", bars=240, profile_bins=11)
        calls = []
        owner = SimpleNamespace(
            _chart_display_options=ChartDisplayOptions(), _tasks=_Runner(), _current_code="",
            _main=SimpleNamespace(prepare_chart=lambda code, **kwargs: calls.append((code, kwargs)) or "bundle"),
            _show_error=lambda *_args: None,
            _remember_chart_display_options=lambda value: setattr(owner, "_chart_display_options", value),
            _chart_ready=lambda window, code, bundle, *_args: window.show_bundle(code, bundle),
        )
        window = _Window(options)

        Stage4MainWindow._request_chart(owner, window, "005930")

        self.assertEqual(calls, [("005930", {"limit": 240, "timeframe": "W"})])
        self.assertEqual(window.bundle, ("005930", "bundle"))
        self.assertEqual(window.code, "005930")
        self.assertEqual(owner._chart_display_options, options)

    def test_display_reload_preserves_existing_navigation_results(self):
        window = _Window(ChartDisplayOptions())
        owner = SimpleNamespace(_sync_chart_window=window)

        Stage4MainWindow._chart_ready(owner, window, "005930", "bundle")

        self.assertEqual(window.bundle, ("005930", "bundle"))
        self.assertEqual(window.navigation_updates, [])

    def test_explicit_navigation_replaces_results(self):
        window = _Window(ChartDisplayOptions())
        owner = SimpleNamespace(_sync_chart_window=window)
        navigation = {
            "headers": ["종목명"], "items": [{"code": "005930", "values": ["삼성전자"]}],
            "alignments": ["left"],
        }

        Stage4MainWindow._chart_ready(
            owner, window, "005930", "bundle", navigation, "조회 결과",
        )

        self.assertEqual(
            window.navigation_updates,
            [(["종목명"], navigation["items"], "005930", ["left"])],
        )


if __name__ == "__main__": unittest.main()
