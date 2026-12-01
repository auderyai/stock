from __future__ import annotations

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[2]


class WeeklyGainerSchedulerContractTests(unittest.TestCase):
    def test_weekday_2030_registration_reuses_common_task_builder(self):
        common = (ROOT / "tools/setup/REGISTER_RETURN_STUDY_TASK.ps1").read_text(encoding="utf-8")
        registration = (ROOT / "tools/setup/REGISTER_WEEKLY_GAINER_STUDY_TASK.ps1").read_text(encoding="utf-8")
        runner = (ROOT / "tools/setup/RUN_WEEKLY_GAINER_STUDY.cmd").read_text(encoding="utf-8")
        self.assertIn("Monday, Tuesday, Wednesday, Thursday, Friday", common)
        self.assertIn("-At '20:30'", common)
        self.assertIn("-StartWhenAvailable", common)
        self.assertIn("REGISTER_RETURN_STUDY_TASK.ps1", registration)
        self.assertIn("run_weekly_gainer_study.py", runner)


if __name__ == "__main__": unittest.main()
