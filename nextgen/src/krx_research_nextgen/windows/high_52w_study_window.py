from __future__ import annotations

from krx_research_nextgen.presentation.high_52w_study import LABELS, present_snapshot
from krx_research_nextgen.windows.return_study_window import ReturnStudyWindow, ReturnStudyWindowSpec


class High52WStudyWindow(ReturnStudyWindow):
    """52-week-high specialization of the common return-study view."""

    CHART_TITLE = "52주 신고가 수익률"
    SPEC = ReturnStudyWindowSpec(
        "52주 신고가 수익률 연구 · PyQt6 · PostgreSQL",
        CHART_TITLE,
        "로컬 PostgreSQL에 저장된 파생 연구자료를 조회합니다.",
        "종목",
        (
            ("52주_신고가_종목별_수익률.xlsx", "종목별 수익률"),
            ("52주_신고가_보유기간_통계.xlsx", "보유기간 통계"),
            ("52주_신고가_실행이력.xlsx", "실행 이력"),
        ),
    )

    def __init__(self, controller, parent=None) -> None:
        super().__init__(controller, present_snapshot, LABELS, self.SPEC, parent)
