from types import SimpleNamespace
import unittest

from krx_research_nextgen.models.screening import ScreeningKind, ScreeningQuery
from krx_research_nextgen.repositories.screening_repository import ScreeningRepository


class High52WeekScreeningRepositoryTests(unittest.TestCase):
    def test_history_is_selected_per_stock_instead_of_global_market_dates(self) -> None:
        repository = ScreeningRepository.__new__(ScreeningRepository)
        repository._ohlcv = SimpleNamespace(
            schema="market",
            table="ohlcv_daily",
            columns={
                "stock_code": "ticker", "trade_date": "trade_date",
                "open": "open", "high": "high", "low": "low", "close": "close",
                "volume": "volume", "trading_value": "amount", "change_rate": "change_ratio",
            },
        )
        repository._master = SimpleNamespace(
            schema="market",
            table="security_master",
            columns={
                "stock_code": "ticker", "stock_name": "name", "market": "market",
                "industry": "industry", "market_cap": "market_cap",
            },
        )
        repository.last_metrics = {}
        repository._recent_trade_dates = lambda count, as_of: ["2026-12-02"]
        captured = {}

        def execute(query, params):
            captured.update(sql=query.as_string(), params=params)
            return []

        repository._execute_timed = execute
        rows = repository.high_52w(
            ScreeningQuery(ScreeningKind.HIGH_52W, 500, "KOSPI+KOSDAQ", "2026-12-02")
        )

        self.assertEqual(rows, [])
        self.assertIn("CROSS JOIN LATERAL", captured["sql"])
        self.assertIn("LIMIT 253", captured["sql"])
        self.assertNotIn("BETWEEN %s::varchar AND %s::varchar", captured["sql"])
        self.assertEqual(captured["params"][:3], ["2026-12-02"] * 3)
        self.assertEqual(repository.last_metrics["per_stock_history_rows"], 253)


if __name__ == "__main__":
    unittest.main()
