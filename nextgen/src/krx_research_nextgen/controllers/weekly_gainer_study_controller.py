from __future__ import annotations

from krx_research_nextgen.controllers.return_study_controller import (
    ReturnStudyQueryController,
    ReturnStudyRunController,
)


class WeeklyGainerStudyController(ReturnStudyRunController):
    """Named composition boundary for the weekly-gainer update."""


class WeeklyGainerStudyQueryController(ReturnStudyQueryController):
    """Named composition boundary for the weekly-gainer query."""
