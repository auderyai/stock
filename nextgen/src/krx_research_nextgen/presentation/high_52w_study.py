from __future__ import annotations

import pandas as pd


LATEST_COLUMNS = (
    "ticker", "stock_name", "market", "signal_date", "entry_close", "shares",
    "entry_value", "valuation_date", "holding_session", "close", "market_value",
    "profit_loss", "return_pct", "max_return_pct", "max_drawdown_pct",
    "benchmark_return_pct", "excess_return_pct",
)
HORIZON_COLUMNS = (
    "holding_session", "sample_count", "positive_probability",
    "average_return_pct", "median_return_pct", "stddev_return_pct",
    "average_excess_return_pct", "ci95_low", "ci95_high",
)
RUN_COLUMNS = (
    "target_date", "mode", "source_latest_date", "event_count",
    "performance_count", "status", "error_code", "started_at", "finished_at",
)

LABELS = {
    "ticker": "종목코드", "stock_name": "종목명", "market": "시장",
    "signal_date": "최초 신고가일", "entry_close": "매수가", "shares": "수량",
    "entry_value": "매수금액", "valuation_date": "평가일",
    "holding_session": "보유 거래일", "close": "평가 종가",
    "market_value": "평가금액", "profit_loss": "평가손익",
    "return_pct": "누적수익률(%)", "max_return_pct": "최대수익률(%)",
    "max_drawdown_pct": "최대낙폭(%)", "benchmark_return_pct": "시장수익률(%)",
    "excess_return_pct": "초과수익률(%)", "sample_count": "표본 수",
    "positive_probability": "상승 확률", "average_return_pct": "평균수익률(%)",
    "median_return_pct": "중앙수익률(%)", "stddev_return_pct": "표준편차",
    "average_excess_return_pct": "평균 초과수익률(%)", "ci95_low": "95% 하한",
    "ci95_high": "95% 상한", "target_date": "대상일", "mode": "실행 방식",
    "source_latest_date": "원천 최신일", "event_count": "신규 사건",
    "performance_count": "평가 행", "status": "상태", "error_code": "오류 분류",
    "started_at": "시작 시각", "finished_at": "종료 시각",
}


def _frame(rows, columns) -> pd.DataFrame:
    return pd.DataFrame(rows).reindex(columns=columns)


def present_snapshot(snapshot) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    latest = _frame(snapshot.latest, LATEST_COLUMNS)
    if not latest.empty:
        latest["ticker"] = latest["ticker"].astype(str).str.strip().str.zfill(6)
        latest = latest.sort_values(
            ["return_pct", "ticker"],
            ascending=[False, True],
            na_position="last",
            kind="mergesort",
        ).reset_index(drop=True)
    horizons = _frame(snapshot.horizons, HORIZON_COLUMNS)
    runs = _frame(snapshot.runs, RUN_COLUMNS)
    return latest, horizons, runs


def present_run_result(result) -> str:
    return (
        f"기준일 {result.target_date} · 신규 사건 {result.event_count:,}건 · "
        f"전체 사건 {result.total_events:,}건 · 평가 {result.performance_count:,}건"
    )
