from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QCheckBox, QHBoxLayout, QPushButton, QWidget


class ResultActions(QWidget):
    """Shared explicit actions for sortable result tables."""

    chart_requested = pyqtSignal()
    export_requested = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.sync_chart = QCheckBox("결과목록 탐색 · 같은 차트 갱신")
        self.export_button = QPushButton("결과 엑셀 저장")
        self.chart_button = QPushButton("선택 종목 차트")
        layout.addWidget(self.sync_chart)
        layout.addWidget(self.export_button)
        layout.addWidget(self.chart_button)
        self.chart_button.clicked.connect(self.chart_requested)
        self.export_button.clicked.connect(self.export_requested)

    def synchronized(self) -> bool:
        return self.sync_chart.isChecked()

    def set_export_enabled(self, enabled: bool) -> None:
        self.export_button.setEnabled(enabled)
