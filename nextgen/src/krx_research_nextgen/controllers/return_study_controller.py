from __future__ import annotations

from datetime import date
from typing import Protocol


class ReturnStudyRunService(Protocol):
    def run(self, target: date): ...


class ReturnStudyQueryService(Protocol):
    def snapshot(self): ...


class TableExportService(Protocol):
    def export_frame(self, frame, path: str, sheet_name: str, labels=None) -> None: ...


class ReturnStudyRunController:
    def __init__(self, service: ReturnStudyRunService) -> None:
        self._service = service

    def run(self, target: date):
        return self._service.run(target)


class ReturnStudyQueryController:
    def __init__(self, service: ReturnStudyQueryService, exporter: TableExportService) -> None:
        self._service, self._exporter = service, exporter

    def snapshot(self):
        return self._service.snapshot()

    def export(self, frame, path: str, sheet_name: str, labels=None) -> None:
        self._exporter.export_frame(frame, path, sheet_name, labels)
