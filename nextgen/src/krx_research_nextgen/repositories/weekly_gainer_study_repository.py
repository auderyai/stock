from __future__ import annotations

from psycopg import sql

from krx_research.data_engine.postgresql import BaseDataRepository


class WeeklyGainerStudyReadRepository(BaseDataRepository):
    """Read-only SQL access to weekly-gainer derived results."""

    REQUIRED = (
        "market.weekly_gainer_events",
        "market.weekly_gainer_daily_performance",
        "market.weekly_gainer_analysis_runs",
        "market.weekly_gainer_horizon_stats",
    )

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(
            *args,
            application_name="krx_weekly_gainer_study_view",
            read_only=True,
            **kwargs,
        )
        missing = [
            name for name in self.REQUIRED
            if not self.conn.execute("SELECT to_regclass(%s) AS relation", (name,)).fetchone()["relation"]
        ]
        if missing:
            raise RuntimeError("주간 상승률 연구 DB가 없습니다: " + ", ".join(missing))

    def latest_performance(self) -> list[dict]:
        query = sql.SQL("""
            WITH latest AS (
              SELECT DISTINCT ON (event_id) event_id,valuation_date,holding_session,
                     close,market_value,profit_loss,return_pct,max_return_pct,
                     max_drawdown_pct,benchmark_return_pct,excess_return_pct
              FROM market.weekly_gainer_daily_performance
              ORDER BY event_id,valuation_date DESC
            )
            SELECT e.index_universe,e.selection_week_end,e.membership_as_of,e.rank,
                   e.ticker::text AS ticker,COALESCE(m.{name}::text,'') AS stock_name,
                   e.weekly_return_pct,e.entry_close::double precision AS entry_close,
                   e.shares,e.entry_value::double precision AS entry_value,
                   latest.valuation_date,latest.holding_session,
                   latest.close::double precision AS close,
                   latest.market_value::double precision AS market_value,
                   latest.profit_loss::double precision AS profit_loss,
                   latest.return_pct,latest.max_return_pct,latest.max_drawdown_pct,
                   latest.benchmark_return_pct,latest.excess_return_pct
            FROM market.weekly_gainer_events e JOIN latest USING(event_id)
            LEFT JOIN {master} m ON btrim(m.{code}::text)=btrim(e.ticker::text)
            ORDER BY e.selection_week_end DESC,e.index_universe,e.rank,e.ticker
        """).format(
            master=self._master_table,
            code=sql.Identifier(self._master_columns["stock_code"]),
            name=sql.Identifier(self._master_columns["stock_name"]),
        )
        return [dict(row) for row in self.conn.execute(query).fetchall()]

    def horizon_stats(self) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM market.weekly_gainer_horizon_stats "
            "ORDER BY index_universe,rank_group,holding_session"
        ).fetchall()
        return [dict(row) for row in rows]

    def recent_runs(self, limit: int = 100) -> list[dict]:
        rows = self.conn.execute(
            """
            SELECT target_date,target_week_end,mode,source_latest_date,
                   expected_kospi200_count,actual_kospi200_count,
                   expected_kosdaq150_count,actual_kosdaq150_count,
                   performance_count,status,error_code,started_at,finished_at
            FROM market.weekly_gainer_analysis_runs
            ORDER BY started_at DESC LIMIT %s
            """,
            (int(limit),),
        ).fetchall()
        return [dict(row) for row in rows]
