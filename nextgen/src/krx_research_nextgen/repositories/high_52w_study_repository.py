from __future__ import annotations

from psycopg import sql

from krx_research.data_engine.postgresql import BaseDataRepository


class High52WStudyReadRepository(BaseDataRepository):
    """Read-only access to the derived 52-week-high study tables."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(
            *args,
            application_name="krx_high_52w_study_view",
            read_only=True,
            **kwargs,
        )
        self._require_study_tables()

    def _require_study_tables(self) -> None:
        required = (
            "market.high_52w_events",
            "market.high_52w_daily_performance",
            "market.high_52w_analysis_runs",
            "market.high_52w_horizon_stats",
        )
        missing = [
            name
            for name in required
            if not self.conn.execute(
                "SELECT to_regclass(%s) AS relation", (name,)
            ).fetchone()["relation"]
        ]
        if missing:
            raise RuntimeError("52주 신고가 연구 DB가 없습니다: " + ", ".join(missing))

    def latest_performance(self) -> list[dict]:
        query = sql.SQL("""
            WITH latest AS (
              SELECT DISTINCT ON (event_id)
                     event_id, valuation_date, holding_session, close, market_value,
                     profit_loss, return_pct, max_return_pct, max_drawdown_pct,
                     benchmark_return_pct, excess_return_pct
              FROM market.high_52w_daily_performance
              ORDER BY event_id, valuation_date DESC
            )
            SELECT e.ticker::text AS ticker,
                   COALESCE(m.{name}::text,'') AS stock_name,
                   COALESCE(m.{market}::text,'') AS market,
                   e.signal_date, e.entry_close::double precision AS entry_close,
                   e.shares, e.entry_value::double precision AS entry_value,
                   latest.valuation_date, latest.holding_session,
                   latest.close::double precision AS close,
                   latest.market_value::double precision AS market_value,
                   latest.profit_loss::double precision AS profit_loss,
                   latest.return_pct, latest.max_return_pct, latest.max_drawdown_pct,
                   latest.benchmark_return_pct, latest.excess_return_pct
            FROM market.high_52w_events e
            JOIN latest USING(event_id)
            LEFT JOIN {master} m
              ON btrim(m.{code}::text)=btrim(e.ticker::text)
            ORDER BY latest.return_pct DESC NULLS LAST, e.ticker
        """).format(
            master=self._master_table,
            code=sql.Identifier(self._master_columns["stock_code"]),
            name=sql.Identifier(self._master_columns["stock_name"]),
            market=sql.Identifier(self._master_columns["market"]),
        )
        return [dict(row) for row in self.conn.execute(query).fetchall()]

    def horizon_stats(self) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM market.high_52w_horizon_stats ORDER BY holding_session"
        ).fetchall()
        return [dict(row) for row in rows]

    def recent_runs(self, limit: int = 100) -> list[dict]:
        rows = self.conn.execute(
            """
            SELECT target_date,mode,source_latest_date,event_count,performance_count,
                   status,error_code,started_at,finished_at
            FROM market.high_52w_analysis_runs
            ORDER BY started_at DESC
            LIMIT %s
            """,
            (int(limit),),
        ).fetchall()
        return [dict(row) for row in rows]
