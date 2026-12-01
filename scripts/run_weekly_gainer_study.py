"""Backfill or increment the local index weekly-gainer return study."""
from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "nextgen" / "src")]

from krx_research.weekly_gainer_study import WeeklyGainerStudyService
from krx_research.weekly_gainer_study.repository import PostgreSQLWeeklyGainerStudyRepository
from krx_research_nextgen.repositories.screening_repository import ScreeningRepository
from krx_research_nextgen.services.screening_service import ScreeningService
from krx_research_nextgen.services.weekly_gainer_study_service import WeeklyGainerSignalSource


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="지수 주간 Top30 수익률 연구 DB")
    parser.add_argument("--mode", choices=("backfill", "daily"), default="daily")
    parser.add_argument("--target-date", type=date.fromisoformat)
    args = parser.parse_args(argv)
    with ScreeningRepository() as screening, PostgreSQLWeeklyGainerStudyRepository() as study:
        source = WeeklyGainerSignalSource(screening, ScreeningService(screening))
        result = WeeklyGainerStudyService(source, study).run(
            mode=args.mode, target_date=args.target_date,
        )
    print(
        f"완료: target={result.target_date} week={result.target_week_end} "
        f"events={result.total_events} performance={result.performance_count}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
