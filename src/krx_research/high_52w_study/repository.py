from __future__ import annotations

from datetime import date
from typing import Sequence
from uuid import uuid4

from psycopg import sql

from krx_research.data_engine.postgresql import BaseDataRepository

from .models import High52WEvent, PerformanceWriteResult


SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS market.high_52w_events (
        event_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        ticker CHAR(6) NOT NULL UNIQUE,
        signal_date DATE NOT NULL,
        entry_close NUMERIC(20,6) NOT NULL CHECK (entry_close > 0),
        shares INTEGER NOT NULL DEFAULT 100 CHECK (shares = 100),
        entry_value NUMERIC(28,6) NOT NULL CHECK (entry_value > 0),
        prior_high_52w NUMERIC(20,6) NOT NULL CHECK (prior_high_52w > 0),
        formula_version INTEGER NOT NULL,
        source_last_date DATE NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS market.high_52w_daily_performance (
        event_id BIGINT NOT NULL REFERENCES market.high_52w_events(event_id) ON DELETE CASCADE,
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
    CREATE TABLE IF NOT EXISTS market.high_52w_analysis_runs (
        run_id UUID PRIMARY KEY,
        target_date DATE NOT NULL,
        mode VARCHAR(16) NOT NULL CHECK (mode IN ('backfill','daily')),
        source_latest_date DATE NOT NULL,
        event_count INTEGER NOT NULL DEFAULT 0 CHECK (event_count >= 0),
        performance_count BIGINT NOT NULL DEFAULT 0 CHECK (performance_count >= 0),
        status VARCHAR(16) NOT NULL CHECK (status IN ('running','completed','failed')),
        error_code VARCHAR(128),
        started_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        finished_at TIMESTAMPTZ
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_high_52w_performance_date
    ON market.high_52w_daily_performance(valuation_date)
    """,
    """
    CREATE OR REPLACE VIEW market.high_52w_horizon_stats AS
    SELECT holding_session,
           count(*)::bigint AS sample_count,
           avg(CASE WHEN return_pct > 0 THEN 1.0 ELSE 0.0 END) AS positive_probability,
           avg(return_pct) AS average_return_pct,
           percentile_cont(0.5) WITHIN GROUP (ORDER BY return_pct) AS median_return_pct,
           stddev_samp(return_pct) AS stddev_return_pct,
           avg(excess_return_pct) AS average_excess_return_pct,
           avg(return_pct) - 1.96 * stddev_samp(return_pct) / sqrt(count(*)) AS ci95_low,
           avg(return_pct) + 1.96 * stddev_samp(return_pct) / sqrt(count(*)) AS ci95_high
    FROM market.high_52w_daily_performance
    WHERE holding_session IN (1,5,10,20,60,120,252)
    GROUP BY holding_session
    """,
)


class PostgreSQLHigh52WStudyRepository(BaseDataRepository):
    """Only component allowed to write the derived study tables."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(
            *args,
            application_name="krx_high_52w_study",
            read_only=False,
            **kwargs,
        )
        self._ohlcv = self._require_ohlcv()
        self._master_code = self._master_columns.get("stock_code")
        self._master_market = self._master_columns.get("market")
        if not self._master_code or not self._master_market:
            raise RuntimeError("기준지수 매핑에 필요한 종목코드·시장 구분 열이 없습니다.")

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

    def last_completed_target(self) -> date | None:
        row = self.conn.execute(
            "SELECT max(target_date) AS value FROM market.high_52w_analysis_runs "
            "WHERE status='completed'"
        ).fetchone()
        return None if not row else row["value"]

    def existing_event_tickers(self) -> set[str]:
        rows = self.conn.execute("SELECT ticker::text FROM market.high_52w_events").fetchall()
        return {str(row["ticker"]).strip().zfill(6) for row in rows}

    def requires_event_rebuild(self, formula_version: int) -> bool:
        row = self.conn.execute(
            "SELECT EXISTS (SELECT 1 FROM market.high_52w_events "
            "WHERE formula_version<>%s) AS value",
            (formula_version,),
        ).fetchone()
        return bool(row["value"])

    def create_run(self, *, target_date: date, mode: str, source_latest_date: date) -> str:
        run_id = str(uuid4())
        self.conn.execute(
            "INSERT INTO market.high_52w_analysis_runs "
            "(run_id,target_date,mode,source_latest_date,status) VALUES (%s,%s,%s,%s,'running')",
            (run_id, target_date, mode, source_latest_date),
        )
        return run_id

    def upsert_events(self, events: Sequence[High52WEvent]) -> int:
        if not events:
            return 0
        query = """
            INSERT INTO market.high_52w_events AS current
              (ticker,signal_date,entry_close,shares,entry_value,prior_high_52w,
               formula_version,source_last_date)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (ticker) DO UPDATE SET
              signal_date=EXCLUDED.signal_date,
              entry_close=EXCLUDED.entry_close,
              shares=EXCLUDED.shares,
              entry_value=EXCLUDED.entry_value,
              prior_high_52w=EXCLUDED.prior_high_52w,
              formula_version=EXCLUDED.formula_version,
              source_last_date=EXCLUDED.source_last_date
            WHERE current.formula_version<EXCLUDED.formula_version
               OR EXCLUDED.signal_date<current.signal_date
        """
        values = [(
            event.ticker,
            event.signal_date,
            event.entry_close,
            event.shares,
            event.entry_value,
            event.prior_high_52w,
            event.formula_version,
            event.source_last_date,
        ) for event in events]
        with self.conn.transaction():
            cursor = self.conn.cursor()
            cursor.executemany(query, values)
            return max(0, cursor.rowcount)

    def remove_outdated_events(self, formula_version: int) -> int:
        with self.conn.transaction():
            cursor = self.conn.execute(
                "DELETE FROM market.high_52w_events WHERE formula_version<>%s",
                (formula_version,),
            )
            return max(0, cursor.rowcount)

    def upsert_performance(self, target_date: date) -> PerformanceWriteResult:
        ticker = sql.Identifier(self._ohlcv["stock_code"])
        trade_date = sql.Identifier(self._ohlcv["trade_date"])
        close = sql.Identifier(self._ohlcv["close_price"])
        query = sql.SQL("""
            WITH positions AS (
              SELECT e.event_id, e.entry_close::double precision AS entry_close,
                     e.shares, o.{date}::date AS valuation_date,
                     o.{close}::double precision AS close,
                     CASE WHEN entry_index.close_price > 0
                               AND valuation_index.close_price IS NOT NULL
                          THEN (valuation_index.close_price::double precision
                                / entry_index.close_price::double precision - 1.0) * 100.0
                     END AS benchmark_return_pct,
                     row_number() OVER (
                       PARTITION BY e.event_id ORDER BY o.{date}::date
                     ) - 1 AS holding_session
              FROM market.high_52w_events e
              JOIN {ohlcv} o ON btrim(o.{ticker}::text)=btrim(e.ticker::text)
              JOIN {master} m ON btrim(m.{master_code}::text)=btrim(e.ticker::text)
              LEFT JOIN {index_daily} entry_index
                ON entry_index.index_code=CASE upper(m.{market}::text)
                     WHEN 'KOSPI' THEN '1001' WHEN 'KOSDAQ' THEN '2001' END
               AND entry_index.trade_date=e.signal_date
              LEFT JOIN {index_daily} valuation_index
                ON valuation_index.index_code=entry_index.index_code
               AND valuation_index.trade_date=o.{date}::date
              WHERE o.{date}::date BETWEEN e.signal_date AND %s
                AND o.{close}::double precision > 0
            ), running AS (
              SELECT positions.*,
                     max(close) OVER (
                       PARTITION BY event_id ORDER BY valuation_date
                       ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
                     ) AS peak_close
              FROM positions
            ), calculated AS (
              SELECT running.*,
                     (close/entry_close-1.0)*100.0 AS return_pct,
                     (close/peak_close-1.0)*100.0 AS drawdown_pct
              FROM running
            ), final AS (
              SELECT calculated.*,
                     max(return_pct) OVER (
                       PARTITION BY event_id ORDER BY valuation_date
                       ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
                     ) AS max_return_pct,
                     min(drawdown_pct) OVER (
                       PARTITION BY event_id ORDER BY valuation_date
                       ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
                     ) AS max_drawdown_pct
              FROM calculated
            )
            INSERT INTO market.high_52w_daily_performance
              (event_id,valuation_date,holding_session,close,market_value,profit_loss,
               return_pct,max_return_pct,max_drawdown_pct,benchmark_return_pct,
               excess_return_pct,calculated_at)
            SELECT event_id,valuation_date,holding_session,close,close*shares,
                   (close-entry_close)*shares,return_pct,max_return_pct,max_drawdown_pct,
                   benchmark_return_pct,return_pct-benchmark_return_pct,
                   clock_timestamp()
            FROM final
            ON CONFLICT (event_id,valuation_date) DO UPDATE SET
              holding_session=EXCLUDED.holding_session,
              close=EXCLUDED.close,
              market_value=EXCLUDED.market_value,
              profit_loss=EXCLUDED.profit_loss,
              return_pct=EXCLUDED.return_pct,
              max_return_pct=EXCLUDED.max_return_pct,
              max_drawdown_pct=EXCLUDED.max_drawdown_pct,
              benchmark_return_pct=EXCLUDED.benchmark_return_pct,
              excess_return_pct=EXCLUDED.excess_return_pct,
              calculated_at=EXCLUDED.calculated_at
        """).format(
            date=trade_date,
            close=close,
            ticker=ticker,
            ohlcv=self._ohlcv_table,
            master=self._master_table,
            master_code=sql.Identifier(self._master_code),
            market=sql.Identifier(self._master_market),
            index_daily=sql.Identifier(self.settings.core_schema, "index_ohlcv_daily"),
        )
        with self.conn.transaction():
            self.conn.execute(
                "DELETE FROM market.high_52w_daily_performance p "
                "USING market.high_52w_events e "
                "WHERE p.event_id=e.event_id AND p.valuation_date<e.signal_date"
            )
            self.conn.execute(query, (target_date,))
        expected = self._performance_source_count(target_date)
        row = self.conn.execute(
            "SELECT count(*) AS value FROM market.high_52w_daily_performance "
            "WHERE valuation_date<=%s",
            (target_date,),
        ).fetchone()
        return PerformanceWriteResult(expected, int(row["value"]))

    def _performance_source_count(self, target_date: date) -> int:
        query = sql.SQL("""
            SELECT count(*) AS value
            FROM market.high_52w_events e
            JOIN {ohlcv} o ON btrim(o.{ticker}::text)=btrim(e.ticker::text)
            WHERE o.{date}::date BETWEEN e.signal_date AND %s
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
            "SELECT count(*) AS value FROM market.high_52w_events"
        ).fetchone()["value"])

    def complete_run(self, run_id: str, *, event_count: int, performance_count: int) -> None:
        self.conn.execute(
            "UPDATE market.high_52w_analysis_runs SET event_count=%s,performance_count=%s,"
            "status='completed',finished_at=clock_timestamp() WHERE run_id=%s AND status='running'",
            (event_count, performance_count, run_id),
        )

    def fail_run(self, run_id: str, error_code: str) -> None:
        self.conn.execute(
            "UPDATE market.high_52w_analysis_runs SET status='failed',error_code=%s,"
            "finished_at=clock_timestamp() WHERE run_id=%s AND status='running'",
            (error_code[:128], run_id),
        )
