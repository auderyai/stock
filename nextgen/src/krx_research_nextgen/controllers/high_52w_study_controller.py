from __future__ import annotations

from krx_research_nextgen.controllers.return_study_controller import (
    ReturnStudyQueryController,
    ReturnStudyRunController,
)


class High52WStudyController(ReturnStudyRunController):
    """Named composition boundary for the 52-week-high update."""


class High52WStudyQueryController(ReturnStudyQueryController):
    """Named composition boundary for the 52-week-high query."""
