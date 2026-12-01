from __future__ import annotations

from krx_research_nextgen.presentation.weekly_gainer_study import LABELS, present_snapshot
from krx_research_nextgen.windows.return_study_window import ReturnStudyWindow, ReturnStudyWindowSpec


class WeeklyGainerStudyWindow(ReturnStudyWindow):
    SPEC = ReturnStudyWindowSpec(
        "지수 주간 Top30 수익률 연구 · PyQt6 · PostgreSQL",
        "KOSPI200·KOSDAQ150 주간 Top30 수익률",
        "완료 주별 KOSPI200·KOSDAQ150 Top30 가상매수 결과를 조회합니다.",
        "사건",
        (
            ("지수_주간_Top30_종목별_수익률.xlsx", "종목별 수익률"),
            ("지수_주간_Top30_보유기간_통계.xlsx", "보유기간 통계"),
            ("지수_주간_Top30_실행이력.xlsx", "실행 이력"),
        ),
    )

    def __init__(self, controller, parent=None) -> None:
        super().__init__(controller, present_snapshot, LABELS, self.SPEC, parent)
