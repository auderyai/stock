from __future__ import annotations

import pandas as pd
from PyQt6.QtCore import QTimer, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox, QGroupBox, QHBoxLayout, QLabel, QMainWindow, QSplitter,
    QSizePolicy, QTextEdit, QVBoxLayout, QWidget,
)

from krx_research_nextgen.models.chart_data import (
    ChartBundle, ChartDisplayOptions, STRATEGY_OPTIONS, TIMEFRAME_LABELS,
)
from krx_research_nextgen.presentation.embedded_finplot_widget import EmbeddedFinplotWidget
from krx_research_nextgen.widgets.chart_controls import ChartControlPanel
from krx_research_nextgen.widgets.result_table import ResultTable


class ChartWindow(QMainWindow):
    reload_requested = pyqtSignal(str, object)
    display_options_changed = pyqtSignal(object)
    ticker_changed = pyqtSignal(str)
    scenario_requested = pyqtSignal(object, str)

    def __init__(self, navigation: bool = False) -> None:
        super().__init__()
        self._code, self._guard, self._bundle, self._task_title = "", False, None, "차트"
        self._splitter_initialized = False
        self.setWindowTitle("KRX 차트")
        self.resize(1680, 980)
        self.splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self.setCentralWidget(self.splitter)

        page = QWidget(); layout = QVBoxLayout(page)
        page.setMinimumWidth(0); page.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self.chart = EmbeddedFinplotWidget(); layout.addWidget(self.chart, 1)
        insight = QHBoxLayout(); layout.addLayout(insight)
        strategy = QGroupBox("차트 고전전략 판정 · 쉬운 설명"); strategy_row = QHBoxLayout(strategy)
        self.strategy_mode = QComboBox(); self.strategy_mode.addItems(STRATEGY_OPTIONS)
        self.strategy_text = QTextEdit("차트 자료를 불러온 뒤 자동으로 판정합니다.")
        self.strategy_text.setReadOnly(True); self.strategy_text.setMinimumHeight(230)
        self.strategy_mode.currentTextChanged.connect(self._show_strategy)
        strategy_row.addWidget(self.strategy_mode); strategy_row.addWidget(self.strategy_text, 1)
        reason = QGroupBox("당일 상승 사유"); reason_row = QVBoxLayout(reason)
        reason_text = QTextEdit("상승 사유는 별도 뉴스 조회 기능에서 확인할 수 있습니다.")
        reason_text.setReadOnly(True); reason_text.setMaximumHeight(92); reason_row.addWidget(reason_text)
        insight.addWidget(strategy, 5); insight.addWidget(reason, 7)

        self.controls = ChartControlPanel()
        self.controls.reload_requested.connect(self._reload)
        self.controls.visibility_changed.connect(self._visibility)
        self.controls.options_changed.connect(self.display_options_changed.emit)
        self.controls.scenario_requested.connect(self._scenario)
        layout.addWidget(self.controls)
        self.status = QLabel("차트 자료를 불러오는 중입니다..."); layout.addWidget(self.status)
        self.splitter.addWidget(page)

        nav = QWidget(); nav_layout = QVBoxLayout(nav)
        title = QLabel("조회 결과 종목"); title.setStyleSheet("font-size:14px;font-weight:700"); nav_layout.addWidget(title)
        self.navigation = ResultTable()
        self.navigation.currentTickerChanged.connect(self._navigate); nav_layout.addWidget(self.navigation, 1)
        self.splitter.addWidget(nav); nav.setVisible(navigation)
        self.splitter.setOpaqueResize(True)
        self.splitter.setSizes([1360, 320] if navigation else [1680, 0])
        self._navigation_enabled = navigation
        self.chart.initialize_finplot()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._splitter_initialized:
            self._splitter_initialized = True
            QTimer.singleShot(0, lambda: self.splitter.setSizes([1360, 320] if self._navigation_enabled else [1680, 0]))

    def begin_load(self, code: str) -> None:
        self._code = str(code).strip()
        self.status.setText(f"{self._code} 차트 자료를 불러오는 중입니다...")

    def show_bundle(self, code: str, bundle: ChartBundle, task_title: str | None = None) -> None:
        options = self.display_options(); timeframe = options.timeframe
        if task_title: self._task_title = task_title
        self._code, self._bundle = code, bundle
        self.chart.render(bundle, profile_bins=options.profile_bins, timeframe=timeframe)
        self._visibility(); self._show_strategy()
        self.setWindowTitle(f"{self._task_title} · PyQt6 · Finplot")
        self.status.setText(f"{bundle.symbol} · {TIMEFRAME_LABELS[timeframe]} · 최근 {len(bundle.frame):,}개 봉")

    def set_navigation_data(self, headers, items, selected: str, alignments=None) -> None:
        self._guard = True
        fields = [f"value_{index}" for index in range(len(headers))]
        frame = pd.DataFrame(
            ({"ticker": str(entry["code"]), **dict(zip(fields, entry["values"], strict=True))}
             for entry in items),
            columns=("ticker", *fields),
        )
        self.navigation.set_frame(
            frame,
            labels={**{"ticker": "종목코드"}, **dict(zip(fields, headers, strict=True))},
            alignment_overrides=dict(zip(fields, alignments or (), strict=False)),
        )
        self.navigation.setColumnHidden(0, True)
        if selected:
            matches = self.navigation.frame.index[self.navigation.frame["ticker"].astype(str) == str(selected)]
            if len(matches): self.navigation.selectRow(int(matches[0]))
        self._guard = False

    def _navigate(self, code: str) -> None:
        if not self._guard and code: self.ticker_changed.emit(code)

    def _reload(self) -> None:
        if self._code:
            self.reload_requested.emit(self._code, self.display_options())

    def display_options(self) -> ChartDisplayOptions:
        return self.controls.options()

    def set_display_options(self, options: ChartDisplayOptions) -> None:
        self.controls.set_options(options); self._visibility()

    def _visibility(self) -> None:
        options = self.display_options()
        self.chart.set_panel_visibility(
            volume=options.volume, rsi=options.rsi, stochastic=options.stochastic,
            macd=options.macd, institution=options.institution,
            foreign=options.foreign, individual=options.individual,
        )

    def _scenario(self) -> None:
        if self._bundle is not None: self.scenario_requested.emit(self._bundle.frame.copy(), self._code)

    def _show_strategy(self, *_args) -> None:
        if self._bundle is None: return
        selected = self.strategy_mode.currentText()
        rows = self._bundle.assessments if selected == "전체" else tuple(row for row in self._bundle.assessments if row.strategy == selected)
        text = "\n\n".join(row.text() for row in rows)
        self.strategy_text.setPlainText(text + "\n\n※ 과거 DB 자료에 규칙을 적용한 참고 결과이며, 매매 지시나 미래 예측이 아닙니다.")
        self.chart.set_strategy(rows[0] if selected != "전체" and rows else None, self._bundle.frame)
