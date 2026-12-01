from __future__ import annotations

import unittest

from krx_research.weekly_gainer_study.repository import SCHEMA_STATEMENTS


class WeeklyGainerRepositorySchemaTests(unittest.TestCase):
    def test_schema_enforces_business_keys_and_sql_statistics(self):
        schema = "\n".join(SCHEMA_STATEMENTS)
        self.assertIn("UNIQUE (index_universe, selection_week_end, ticker)", schema)
        self.assertIn("UNIQUE (index_universe, selection_week_end, rank)", schema)
        self.assertIn("CHECK (shares = 100)", schema)
        self.assertIn("PRIMARY KEY (event_id, valuation_date)", schema)
        self.assertIn("holding_session IN (1,5,10,20,60,120,252)", schema)


if __name__ == "__main__": unittest.main()
