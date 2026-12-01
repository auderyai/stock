from __future__ import annotations

from krx_research_nextgen.controllers.main_window_controller import MainWindowController
from krx_research_nextgen.controllers.screening_controller import ScreeningController
from krx_research_nextgen.controllers.auxiliary_controller import AuxiliaryController
from krx_research_nextgen.controllers.research_archive_controller import ResearchArchiveController
from krx_research_nextgen.controllers.daily_research_controller import DailyResearchController
from krx_research_nextgen.controllers.high_52w_study_controller import (
    High52WStudyController,
    High52WStudyQueryController,
)
from krx_research_nextgen.controllers.weekly_gainer_study_controller import (
    WeeklyGainerStudyController, WeeklyGainerStudyQueryController,
)
from krx_research_nextgen.repositories.auxiliary_repository import AuxiliaryRepository
from krx_research_nextgen.repositories.bollinger_breadth_repository import BollingerBreadthRepository
from krx_research_nextgen.repositories.postgresql_chart_repository import PostgreSQLChartRepository
from krx_research_nextgen.repositories.screening_repository import ScreeningRepository
from krx_research_nextgen.repositories.realtime_screening_repository import RealtimeScreeningRepository
from krx_research_nextgen.repositories.security_repository import SecurityRepository
from krx_research_nextgen.repositories.high_52w_study_repository import (
    High52WStudyReadRepository,
)
from krx_research_nextgen.repositories.weekly_gainer_study_repository import WeeklyGainerStudyReadRepository
from krx_research_nextgen.services.market_chart_service import MarketChartService
from krx_research_nextgen.services.bollinger_breadth_service import BollingerBreadthService
from krx_research_nextgen.services.screening_service import ScreeningService
from krx_research_nextgen.services.screening_export_service import ScreeningExportService
from krx_research_nextgen.services.realtime_screening_service import RealtimeScreeningService
from krx_research_nextgen.services.security_search_service import SecuritySearchService
from krx_research_nextgen.services.auxiliary_service import AuxiliaryService
from krx_research_nextgen.services.high_52w_study_service import (
    High52WStudyApplicationService,
    High52WStudyQueryService,
    ScreeningSignalSource,
)
from krx_research_nextgen.services.weekly_gainer_study_service import (
    WeeklyGainerSignalSource, WeeklyGainerStudyApplicationService,
    WeeklyGainerStudyQueryService,
)
from krx_research_nextgen.services.scenario_service import ScenarioService
from krx_research_nextgen.windows.stage4_main_window import ReturnStudyBinding, Stage4MainWindow
from krx_research_nextgen.windows.research_archive_window import ResearchArchiveWindow
from krx_research_nextgen.windows.high_52w_study_window import High52WStudyWindow
from krx_research_nextgen.windows.weekly_gainer_study_window import WeeklyGainerStudyWindow
from krx_research_nextgen.presentation.high_52w_study import present_run_result as high_52w_run_summary
from krx_research_nextgen.presentation.weekly_gainer_study import present_run_result as weekly_run_summary
from pathlib import Path
from krx_research.database.settings import resolve_database_target
from krx_research.qt.services.assistant_service import AssistantService
from krx_research.qt.services.error_log_service import ErrorLogService
from krx_research.research_archive import ResearchArchiveService
from krx_research.data_engine.workstation_repository import WorkstationData
from krx_research.qt.services.featured_service import FeaturedResearchService
from krx_research.qt.services.theme_service import ThemeResearchService
from krx_research.high_52w_study.repository import PostgreSQLHigh52WStudyRepository
from krx_research.weekly_gainer_study.repository import PostgreSQLWeeklyGainerStudyRepository


PROJECT_ROOT = Path(__file__).resolve().parents[4]


class ApplicationContainer:
    """Composition root owning repositories and the PyQt6 main window."""

    def __init__(self) -> None:
        self.chart_repository = PostgreSQLChartRepository()
        self.security_repository = SecurityRepository()
        self.screening_repository = ScreeningRepository()
        self.export_service = ScreeningExportService()
        self.bollinger_breadth_repository = BollingerBreadthRepository()
        database_target = resolve_database_target(PROJECT_ROOT, read_only=True)
        self.realtime_screening_repository = RealtimeScreeningRepository(
            WorkstationData(database_target)
        )
        self.screening_service = ScreeningService(
            self.screening_repository,
            RealtimeScreeningService(self.realtime_screening_repository),
            BollingerBreadthService(
                self.screening_repository,
                self.bollinger_breadth_repository,
            ),
        )
        self.main_controller = MainWindowController(
            SecuritySearchService(self.security_repository),
            MarketChartService(self.chart_repository),
            ScenarioService(),
        )
        self.auxiliary_controller = AuxiliaryController(AuxiliaryService(AuxiliaryRepository()))
        self.assistant_service = AssistantService(database_target)
        self._research_service = ResearchArchiveService(database_target, PROJECT_ROOT)
        self.window = Stage4MainWindow(
            self.main_controller,
            ScreeningController(self.screening_service, self.export_service),
            self.auxiliary_controller,
            self.assistant_service,
            self._research_window,
            self._daily_research_controller,
            (
                ReturnStudyBinding(
                    "high_52w_study", "high_52w_study_results", "52주 신고가 수익률 연구",
                    High52WStudyController(High52WStudyApplicationService(
                        ScreeningSignalSource(self.screening_repository, self.screening_service),
                        PostgreSQLHigh52WStudyRepository,
                    )), self._high_52w_study_window, high_52w_run_summary,
                ),
                ReturnStudyBinding(
                    "weekly_gainer_study", "weekly_gainer_study_results", "지수 주간 Top30 수익률 연구",
                    WeeklyGainerStudyController(WeeklyGainerStudyApplicationService(
                        WeeklyGainerSignalSource(self.screening_repository, self.screening_service),
                        PostgreSQLWeeklyGainerStudyRepository,
                    )), self._weekly_gainer_study_window, weekly_run_summary,
                ),
            ),
        )
        self.auxiliary_controller.stock_requested.connect(self.window.open_stock_chart)

    def _research_window(self, parent=None) -> ResearchArchiveWindow:
        controller = ResearchArchiveController(
            self._research_service,
            ErrorLogService(PROJECT_ROOT / "logs", "research_archive_error.log"),
            parent,
        )
        return ResearchArchiveWindow(controller, parent)

    def _high_52w_study_window(self, parent=None) -> High52WStudyWindow:
        controller = High52WStudyQueryController(
            High52WStudyQueryService(High52WStudyReadRepository),
            self.export_service,
        )
        return High52WStudyWindow(controller, parent)

    def _weekly_gainer_study_window(self, parent=None) -> WeeklyGainerStudyWindow:
        controller = WeeklyGainerStudyQueryController(
            WeeklyGainerStudyQueryService(WeeklyGainerStudyReadRepository),
            self.export_service,
        )
        return WeeklyGainerStudyWindow(controller, parent)

    @staticmethod
    def _daily_research_controller(kind: str) -> DailyResearchController:
        if kind == "featured":
            service = FeaturedResearchService()
            return DailyResearchController(
                service, refresh=service.refresh_missing, repeated=service.repeated
            )
        if kind == "theme":
            service = ThemeResearchService()
            return DailyResearchController(
                service, refresh=service.refresh
            )
        raise ValueError(f"지원하지 않는 일일 연구 종류입니다: {kind}")

    def close(self) -> None:
        self.screening_repository.close()
        self.security_repository.close()
        self.chart_repository.close()

    def __enter__(self) -> "ApplicationContainer":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
