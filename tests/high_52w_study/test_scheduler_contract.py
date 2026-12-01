from __future__ import annotations

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[2]


class High52WSchedulerContractTests(unittest.TestCase):
    def test_weekday_2030_task_runs_daily_mode(self):
        registration = (
            ROOT / "tools" / "setup" / "REGISTER_HIGH_52W_STUDY_TASK.ps1"
        ).read_text(encoding="utf-8")
        runner = (
            ROOT / "tools" / "setup" / "RUN_HIGH_52W_STUDY.cmd"
        ).read_text(encoding="utf-8")

        self.assertIn("Monday, Tuesday, Wednesday, Thursday, Friday", registration)
        self.assertIn("-At '20:30'", registration)
        self.assertIn("-StartWhenAvailable", registration)
        self.assertIn("run_high_52w_study.py\" --mode daily", runner)

    def test_study_limits_benchmark_universe_to_kospi_and_kosdaq(self):
        signal_source = (
            ROOT
            / "nextgen"
            / "src"
            / "krx_research_nextgen"
            / "services"
            / "high_52w_study_service.py"
        ).read_text(encoding="utf-8")

        self.assertIn('market="KOSPI+KOSDAQ"', signal_source)


if __name__ == "__main__":
    unittest.main()
