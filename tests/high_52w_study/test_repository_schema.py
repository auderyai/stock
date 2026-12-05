from __future__ import annotations

import unittest

from inspect import getsource

from krx_research.high_52w_study.repository import (
    PostgreSQLHigh52WStudyRepository,
    SCHEMA_STATEMENTS,
)


class High52WRepositorySchemaTests(unittest.TestCase):
    def test_schema_contains_idempotent_business_keys_and_horizons(self):
        schema = "\n".join(SCHEMA_STATEMENTS)

        self.assertIn("ticker CHAR(6) NOT NULL UNIQUE", schema)
        self.assertIn("PRIMARY KEY (event_id, valuation_date)", schema)
        self.assertIn("CHECK (shares = 100)", schema)
        self.assertIn("benchmark_return_pct", schema)
        self.assertIn("average_excess_return_pct", schema)
        self.assertIn("holding_session IN (1,5,10,20,60,120,252)", schema)

    def test_reconciliation_removes_performance_before_corrected_signal_date(self):
        source = getsource(PostgreSQLHigh52WStudyRepository.upsert_performance)

        self.assertIn("p.valuation_date<e.signal_date", source)


if __name__ == "__main__":
    unittest.main()
