"""Backfill or increment the local 52-week-high return study."""
from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "nextgen" / "src"))

from krx_research.high_52w_study import High52WStudyService
from krx_research.high_52w_study.repository import PostgreSQLHigh52WStudyRepository
from krx_research_nextgen.repositories.screening_repository import ScreeningRepository
from krx_research_nextgen.services.screening_service import ScreeningService
from krx_research_nextgen.services.high_52w_study_service import ScreeningSignalSource


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="52주 신고가 수익률 연구 DB")
    parser.add_argument("--mode", choices=("backfill", "daily"), default="daily")
    parser.add_argument("--target-date", type=date.fromisoformat)
    args = parser.parse_args(argv)

    with ScreeningRepository() as screening, PostgreSQLHigh52WStudyRepository() as study:
        source = ScreeningSignalSource(screening, ScreeningService(screening))
        result = High52WStudyService(source, study).run(
            mode=args.mode,
            target_date=args.target_date,
        )
    print(
        f"완료: target={result.target_date} new_events={result.event_count} "
        f"total_events={result.total_events} performance={result.performance_count}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
