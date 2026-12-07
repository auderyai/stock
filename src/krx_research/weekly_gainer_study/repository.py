from __future__ import annotations

from datetime import date
from typing import Sequence
from uuid import uuid4

from psycopg import sql

from krx_research.data_engine.postgresql import BaseDataRepository

from .models import PerformanceWriteResult, UNIVERSES, WeeklyGainerEvent


SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS market.weekly_gainer_events (
        event_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        index_universe VARCHAR(16) NOT NULL CHECK (index_universe IN ('KOSPI200','KOSDAQ150')),
        selection_week_end DATE NOT NULL,
        membership_as_of DATE NOT NULL,
        rank INTEGER NOT NULL CHECK (rank BETWEEN 1 AND 30),
        ticker CHAR(6) NOT NULL,
        weekly_return_pct DOUBLE PRECISION NOT NULL,
        entry_close NUMERIC(20,6) NOT NULL CHECK (entry_close > 0),
        shares INTEGER NOT NULL DEFAULT 100 CHECK (shares = 100),
        entry_value NUMERIC(28,6) NOT NULL CHECK (entry_value > 0),
        formula_version INTEGER NOT NULL,
        source_last_date DATE NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        UNIQUE (index_universe, selection_week_end, ticker),
        UNIQUE (index_universe, selection_week_end, rank)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS market.weekly_gainer_daily_performance (
        event_id BIGINT NOT NULL REFERENCES market.weekly_gainer_events(event_id) ON DELETE CASCADE,
        valuation_date DATE NOT NULL,
        holding_session INTEGER NOT NULL CHECK (holding_session >= 0),
        close NUMERIC(20,6) NOT NULL CHECK (close > 0),
        market_value NUMERIC(28,6) NOT NULL,
        profit_loss NUMERIC(28,6) NOT NULL,
        return_pct DOUBLE PRECISION NOT NULL,
        max_return_pct DOUBLE PRECISION NOT NULL,
        max_drawdown_pct DOUBLE PRECISION NOT NULL,
        benchmark_return_pct DOUBLE PRECISION,
        excess_return_pct DOUBLE PRECISION,
        calculated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        PRIMARY KEY (event_id, valuation_date)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS market.weekly_gainer_analysis_runs (
        run_id UUID PRIMARY KEY,
        target_date DATE NOT NULL,
        target_week_end DATE NOT NULL,
        mode VARCHAR(16) NOT NULL CHECK (mode IN ('backfill','daily')),
        source_latest_date DATE NOT NULL,
        expected_kospi200_count INTEGER NOT NULL DEFAULT 0,
        actual_kospi200_count INTEGER NOT NULL DEFAULT 0,
        expected_kosdaq150_count INTEGER NOT NULL DEFAULT 0,
        actual_kosdaq150_count INTEGER NOT NULL DEFAULT 0,
        performance_count BIGINT NOT NULL DEFAULT 0,
        status VARCHAR(16) NOT NULL CHECK (status IN ('running','completed','failed')),
        error_code VARCHAR(128),
        started_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        finished_at TIMESTAMPTZ
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_weekly_gainer_performance_date
    ON market.weekly_gainer_daily_performance(valuation_date)
    """,
    """
    CREATE OR REPLACE VIEW market.weekly_gainer_horizon_stats AS
    SELECT e.index_universe,
           CASE WHEN e.rank <= 10 THEN '1-10'
                WHEN e.rank <= 20 THEN '11-20' ELSE '21-30' END AS rank_group,
           p.holding_session,
           count(*)::bigint AS sample_count,
           avg(CASE WHEN p.return_pct > 0 THEN 1.0 ELSE 0.0 END) AS positive_probability,
           avg(p.return_pct) AS average_return_pct,
           percentile_cont(0.5) WITHIN GROUP (ORDER BY p.return_pct) AS median_return_pct,
           stddev_samp(p.return_pct) AS stddev_return_pct,
           avg(p.excess_return_pct) AS average_excess_return_pct,
           avg(p.return_pct) - 1.96 * stddev_samp(p.return_pct) / sqrt(count(*)) AS ci95_low,
           avg(p.return_pct) + 1.96 * stddev_samp(p.return_pct) / sqrt(count(*)) AS ci95_high
    FROM market.weekly_gainer_daily_performance p
    JOIN market.weekly_gainer_events e USING(event_id)
    WHERE p.holding_session IN (1,5,10,20,60,120,252)
    GROUP BY e.index_universe, rank_group, p.holding_session
    """,
)


class PostgreSQLWeeklyGainerStudyRepository(BaseDataRepository):
    """SQL-only persistence and performance calculation boundary."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(
            *args,
            application_name="krx_weekly_gainer_study",
            read_only=False,
            **kwargs,
        )
        self._ohlcv = self._require_ohlcv()

    def ensure_schema(self) -> None:
        with self.conn.transaction():
            for statement in SCHEMA_STATEMENTS:
                self.conn.execute(statement)

    def latest_source_date(self) -> date:
        row = self.conn.execute(sql.SQL(
            "SELECT max({date})::date AS value FROM {table}"
        ).format(
            date=sql.Identifier(self._ohlcv["trade_date"]),
            table=self._ohlcv_table,
        )).fetchone()
        if not row or row["value"] is None:
            raise RuntimeError("원천 일봉 최신일이 없습니다.")
        return row["value"]

    def selection_counts(self) -> dict[tuple[str, date], int]:
        rows = self.conn.execute(
            "SELECT index_universe,selection_week_end,count(*)::int AS value "
            "FROM market.weekly_gainer_events GROUP BY index_universe,selection_week_end"
        ).fetchall()
        return {(row["index_universe"], row["selection_week_end"]): row["value"] for row in rows}

    def requires_event_rebuild(self, formula_version: int) -> bool:
        row = self.conn.execute(
            "SELECT EXISTS (SELECT 1 FROM market.weekly_gainer_events "
            "WHERE formula_version<>%s) AS value",
            (formula_version,),
        ).fetchone()
        return bool(row["value"])

    def create_run(self, *, target_date: date, target_week_end: date, mode: str, source_latest_date: date) -> str:
        run_id = str(uuid4())
        self.conn.execute(
            "INSERT INTO market.weekly_gainer_analysis_runs "
            "(run_id,target_date,target_week_end,mode,source_latest_date,status) "
            "VALUES (%s,%s,%s,%s,%s,'running')",
            (run_id, target_date, target_week_end, mode, source_latest_date),
        )
        return run_id

    def upsert_events(self, events: Sequence[WeeklyGainerEvent]) -> dict[str, int]:
        counts = dict.fromkeys(UNIVERSES, 0)
        query = """
            INSERT INTO market.weekly_gainer_events AS current
              (index_universe,selection_week_end,membership_as_of,rank,ticker,
               weekly_return_pct,entry_close,shares,entry_value,formula_version,source_last_date)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (index_universe,selection_week_end,ticker) DO UPDATE SET
              weekly_return_pct=EXCLUDED.weekly_return_pct,
              formula_version=EXCLUDED.formula_version,
              source_last_date=EXCLUDED.source_last_date
            RETURNING index_universe
        """
        with self.conn.transaction():
            for event in events:
                signal = event.signal
                row = self.conn.execute(query, (
                    signal.index_universe,
                    signal.selection_week_end,
                    signal.membership_as_of,
                    signal.rank,
                    signal.ticker,
                    signal.weekly_return_pct,
                    signal.close,
                    event.shares,
                    event.entry_value,
                    event.formula_version,
                    event.source_last_date,
                )).fetchone()
                if row:
                    counts[row["index_universe"]] += 1
        return counts

    def upsert_performance(self, target_date: date) -> PerformanceWriteResult:
        ticker = sql.Identifier(self._ohlcv["stock_code"])
        trade_date = sql.Identifier(self._ohlcv["trade_date"])
        close = sql.Identifier(self._ohlcv["close_price"])
        query = sql.SQL("""
            WITH positions AS (
              SELECT e.event_id, e.entry_close::double precision AS entry_close,
                     e.shares, o.{date}::date AS valuation_date,
                     o.{close}::double precision AS close,
                     CASE WHEN entry_index.close_price > 0 AND valuation_index.close_price IS NOT NULL
                          THEN (valuation_index.close_price::double precision
                                / entry_index.close_price::double precision - 1.0) * 100.0 END
                          AS benchmark_return_pct,
                     row_number() OVER (PARTITION BY e.event_id ORDER BY o.{date}::date) - 1
                          AS holding_session
              FROM market.weekly_gainer_events e
              JOIN {ohlcv} o ON btrim(o.{ticker}::text)=btrim(e.ticker::text)
              LEFT JOIN {index_daily} entry_index
                ON entry_index.index_code=CASE e.index_universe
                     WHEN 'KOSPI200' THEN '1001' ELSE '2001' END
               AND entry_index.trade_date=e.selection_week_end
              LEFT JOIN {index_daily} valuation_index
                ON valuation_index.index_code=entry_index.index_code
               AND valuation_index.trade_date=o.{date}::date
              WHERE o.{date}::date BETWEEN e.selection_week_end AND %s
                AND o.{close}::double precision > 0
            ), running AS (
              SELECT positions.*,
                     max(close) OVER (PARTITION BY event_id ORDER BY valuation_date
                       ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS peak_close
              FROM positions
            ), calculated AS (
              SELECT running.*, (close/entry_close-1.0)*100.0 AS return_pct,
                     (close/peak_close-1.0)*100.0 AS drawdown_pct
              FROM running
            ), final AS (
              SELECT calculated.*,
                     max(return_pct) OVER (PARTITION BY event_id ORDER BY valuation_date
                       ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS max_return_pct,
                     min(drawdown_pct) OVER (PARTITION BY event_id ORDER BY valuation_date
                       ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS max_drawdown_pct
              FROM calculated
            )
            INSERT INTO market.weekly_gainer_daily_performance
              (event_id,valuation_date,holding_session,close,market_value,profit_loss,
               return_pct,max_return_pct,max_drawdown_pct,benchmark_return_pct,
               excess_return_pct,calculated_at)
            SELECT event_id,valuation_date,holding_session,close,close*shares,
                   (close-entry_close)*shares,return_pct,max_return_pct,max_drawdown_pct,
                   benchmark_return_pct,return_pct-benchmark_return_pct,clock_timestamp()
            FROM final
            ON CONFLICT (event_id,valuation_date) DO UPDATE SET
              holding_session=EXCLUDED.holding_session, close=EXCLUDED.close,
              market_value=EXCLUDED.market_value, profit_loss=EXCLUDED.profit_loss,
              return_pct=EXCLUDED.return_pct, max_return_pct=EXCLUDED.max_return_pct,
              max_drawdown_pct=EXCLUDED.max_drawdown_pct,
              benchmark_return_pct=EXCLUDED.benchmark_return_pct,
              excess_return_pct=EXCLUDED.excess_return_pct,
              calculated_at=EXCLUDED.calculated_at
        """).format(
            date=trade_date,
            close=close,
            ticker=ticker,
            ohlcv=self._ohlcv_table,
            index_daily=sql.Identifier(self.settings.core_schema, "index_ohlcv_daily"),
        )
        with self.conn.transaction():
            self.conn.execute(query, (target_date,))
        expected = self._performance_source_count(target_date)
        stored = self.conn.execute(
            "SELECT count(*) AS value FROM market.weekly_gainer_daily_performance "
            "WHERE valuation_date<=%s",
            (target_date,),
        ).fetchone()["value"]
        return PerformanceWriteResult(expected, int(stored))

    def _performance_source_count(self, target_date: date) -> int:
        query = sql.SQL("""
            SELECT count(*) AS value
            FROM market.weekly_gainer_events e
            JOIN {ohlcv} o ON btrim(o.{ticker}::text)=btrim(e.ticker::text)
            WHERE o.{date}::date BETWEEN e.selection_week_end AND %s
              AND o.{close}::double precision > 0
        """).format(
            ohlcv=self._ohlcv_table,
            ticker=sql.Identifier(self._ohlcv["stock_code"]),
            date=sql.Identifier(self._ohlcv["trade_date"]),
            close=sql.Identifier(self._ohlcv["close_price"]),
        )
        return int(self.conn.execute(query, (target_date,)).fetchone()["value"])

    def total_event_count(self) -> int:
        return int(self.conn.execute(
            "SELECT count(*) AS value FROM market.weekly_gainer_events"
        ).fetchone()["value"])

    def complete_run(self, run_id: str, *, expected: dict[str, int], actual: dict[str, int], performance_count: int) -> None:
        self.conn.execute(
            "UPDATE market.weekly_gainer_analysis_runs SET "
            "expected_kospi200_count=%s,actual_kospi200_count=%s,"
            "expected_kosdaq150_count=%s,actual_kosdaq150_count=%s,"
            "performance_count=%s,status='completed',finished_at=clock_timestamp() "
            "WHERE run_id=%s AND status='running'",
            (expected["KOSPI200"], actual["KOSPI200"], expected["KOSDAQ150"],
             actual["KOSDAQ150"], performance_count, run_id),
        )

    def fail_run(self, run_id: str, error_code: str) -> None:
        self.conn.execute(
            "UPDATE market.weekly_gainer_analysis_runs SET status='failed',error_code=%s,"
            "finished_at=clock_timestamp() WHERE run_id=%s AND status='running'",
            (error_code[:128], run_id),
        )
