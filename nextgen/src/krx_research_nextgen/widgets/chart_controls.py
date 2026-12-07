from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QGroupBox, QHBoxLayout, QLabel, QPushButton, QSpinBox,
)

from krx_research_nextgen.models.chart_data import ChartDisplayOptions, TIMEFRAME_LABELS


class ChartControlPanel(QGroupBox):
    """Owns chart display input only; loading and rendering stay outside the widget."""

    reload_requested = pyqtSignal()
    visibility_changed = pyqtSignal()
    options_changed = pyqtSignal(object)
    scenario_requested = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__("차트 표시 선택", parent)
        row = QHBoxLayout(self)
        row.addWidget(QLabel("봉 주기")); self.timeframe = QComboBox()
        for code, label in TIMEFRAME_LABELS.items(): self.timeframe.addItem(label, code)
        row.addWidget(self.timeframe)
        row.addWidget(QLabel("표시 봉수")); self.days = QSpinBox()
        self.days.setRange(0, 100_000); self.days.setSpecialValueText("전체"); self.days.setValue(500)
        row.addWidget(self.days)
        row.addWidget(QLabel("매물대 구간")); self.profile = QSpinBox()
        self.profile.setRange(6, 20); self.profile.setValue(15); row.addWidget(self.profile)
        apply_button = QPushButton("적용"); apply_button.clicked.connect(self._reload); row.addWidget(apply_button)
        full_button = QPushButton("전체기간"); full_button.clicked.connect(self._full_period); row.addWidget(full_button)
        scenario_button = QPushButton("보조지표 시나리오·AI")
        scenario_button.clicked.connect(self.scenario_requested.emit); row.addWidget(scenario_button)
        self.flags: dict[str, QCheckBox] = {}
        for key, title, checked in (
            ("volume", "거래량", True), ("rsi", "RSI(14,9)", True),
            ("macd", "MACD 오실레이터", True),
            ("stochastic", "스토캐스틱 슬로우(5,3,3)", True),
            ("institution", "기관 수급", False), ("foreign", "외국인 수급", False),
            ("individual", "개인 수급", False),
        ):
            box = QCheckBox(title); box.setChecked(checked); box.toggled.connect(self._visibility)
            self.flags[key] = box; row.addWidget(box)
        row.addStretch(1)
        self.timeframe.currentIndexChanged.connect(self._reload)
        self.days.editingFinished.connect(self._reload)
        self.profile.editingFinished.connect(self._reload)

    def options(self) -> ChartDisplayOptions:
        return ChartDisplayOptions(
            timeframe=str(self.timeframe.currentData()), bars=self.days.value(),
            profile_bins=self.profile.value(),
            **{key: box.isChecked() for key, box in self.flags.items()},
        )

    def set_options(self, options: ChartDisplayOptions) -> None:
        widgets = (self.timeframe, self.days, self.profile, *self.flags.values())
        states = [widget.blockSignals(True) for widget in widgets]
        try:
            self.timeframe.setCurrentIndex(self.timeframe.findData(options.timeframe))
            self.days.setValue(options.bars); self.profile.setValue(options.profile_bins)
            for key, box in self.flags.items(): box.setChecked(bool(getattr(options, key)))
        finally:
            for widget, state in zip(widgets, states, strict=True): widget.blockSignals(state)

    def _reload(self, *_args) -> None:
        self.options_changed.emit(self.options()); self.reload_requested.emit()

    def _visibility(self, *_args) -> None:
        self.options_changed.emit(self.options()); self.visibility_changed.emit()

    def _full_period(self) -> None:
        self.days.setValue(0); self._reload()
