from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
    QPushButton, QTabWidget, QVBoxLayout, QWidget,
)

from krx_research_nextgen.widgets.result_actions import ResultActions
from krx_research_nextgen.widgets.result_table import ResultTable
from krx_research_nextgen.workers.task_runner import TaskRunner


@dataclass(frozen=True, slots=True)
class ReturnStudyWindowSpec:
    window_title: str
    chart_title: str
    description: str
    subject_label: str
    export_specs: tuple[tuple[str, str], ...]


class ReturnStudyWindow(QMainWindow):
    """Reusable read-only result, chart-navigation and export view."""

    stock_requested = pyqtSignal(str, object, bool)

    def __init__(self, controller, presenter: Callable, labels: dict[str, str],
                 spec: ReturnStudyWindowSpec, parent=None) -> None:
        super().__init__(parent)
        self._controller, self._presenter, self._labels, self._spec = controller, presenter, labels, spec
        self._tasks = TaskRunner(self)
        self.setWindowTitle(spec.window_title); self.resize(1550, 850)
        self._build(); self.refresh()

    def _build(self) -> None:
        host = QWidget(); self.setCentralWidget(host); layout = QVBoxLayout(host)
        controls = QHBoxLayout(); controls.addWidget(QLabel(self._spec.description)); controls.addStretch(1)
        self.result_actions = ResultActions(); controls.addWidget(self.result_actions)
        self.refresh_button = QPushButton("새로고침"); controls.addWidget(self.refresh_button); layout.addLayout(controls)
        self.tabs = QTabWidget(); self.latest_table = ResultTable()
        self.horizon_table = ResultTable(identity_width=0); self.run_table = ResultTable(identity_width=0)
        for table, title in zip(
            (self.latest_table, self.horizon_table, self.run_table),
            ("종목별 최신 수익률", "보유기간 통계", "실행 이력"), strict=True,
        ):
            self.tabs.addTab(table, title)
        layout.addWidget(self.tabs, 1); self.status = QLabel(); layout.addWidget(self.status)
        self.result_actions.chart_requested.connect(self._open_chart)
        self.result_actions.export_requested.connect(self._export)
        self.latest_table.chartRequested.connect(self._open_chart)
        self.refresh_button.clicked.connect(self.refresh); self._tasks.busy_changed.connect(self._busy)

    def _open_chart(self) -> None:
        ticker = self.latest_table.current_ticker()
        navigation = self.latest_table.navigation_payload(self._spec.chart_title)
        if ticker and navigation:
            self.stock_requested.emit(ticker, navigation, self.result_actions.synchronized())

    def _export(self) -> None:
        table = self.tabs.currentWidget()
        default_name, sheet_name = self._spec.export_specs[self.tabs.currentIndex()]
        if table.frame.empty:
            QMessageBox.information(self, "Excel", "저장할 결과가 없습니다."); return
        path, _ = QFileDialog.getSaveFileName(self, "결과 엑셀 저장", default_name, "Excel (*.xlsx)")
        if not path: return
        frame = table.frame.copy(); self.result_actions.set_export_enabled(False)
        self.status.setText("결과 Excel 저장 중입니다...")
        self._tasks.submit(
            lambda: self._controller.export(frame, path, sheet_name, self._labels),
            on_result=lambda _: self.status.setText(f"결과 엑셀 저장 완료: {path}"),
            on_error=lambda trace: self._error(trace, "결과 Excel 저장 오류"),
            on_finished=lambda: self.result_actions.set_export_enabled(True),
            channel=f"{self._spec.chart_title}-export",
        )

    def refresh(self) -> None:
        self._tasks.submit(
            self._controller.snapshot, on_result=self._show, on_error=self._error,
            channel=f"{self._spec.chart_title}-query",
        )

    def _show(self, snapshot) -> None:
        latest, horizons, runs = self._presenter(snapshot)
        for table, frame in zip(
            (self.latest_table, self.horizon_table, self.run_table),
            (latest, horizons, runs), strict=True,
        ):
            table.set_frame(frame, labels=self._labels)
        self.status.setText(
            f"{self._spec.subject_label} {len(latest):,}건 · 보유기간 통계 {len(horizons):,}건 · "
            f"실행 이력 {len(runs):,}건 · 종목 더블클릭 또는 차트 버튼으로 표시"
        )

    def _busy(self, busy: bool) -> None:
        self.refresh_button.setEnabled(not busy)
        if busy: self.status.setText("PostgreSQL 연구자료를 조회하는 중입니다...")

    def _error(self, trace: str, title: str | None = None) -> None:
        message = str(trace).splitlines()[-1] if trace else "알 수 없는 오류"
        self.status.setText(message)
        QMessageBox.critical(self, title or f"{self._spec.chart_title} 조회 오류", message)
