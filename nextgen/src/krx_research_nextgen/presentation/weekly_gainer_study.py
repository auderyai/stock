from __future__ import annotations

import pandas as pd


LATEST_COLUMNS = (
    "index_universe", "selection_week_end", "membership_as_of", "rank", "ticker",
    "stock_name", "weekly_return_pct", "entry_close", "shares", "entry_value",
    "valuation_date", "holding_session", "close", "market_value", "profit_loss",
    "return_pct", "max_return_pct", "max_drawdown_pct", "benchmark_return_pct",
    "excess_return_pct",
)
HORIZON_COLUMNS = (
    "index_universe", "rank_group", "holding_session", "sample_count",
    "positive_probability", "average_return_pct", "median_return_pct",
    "stddev_return_pct", "average_excess_return_pct", "ci95_low", "ci95_high",
)
RUN_COLUMNS = (
    "target_date", "target_week_end", "mode", "source_latest_date",
    "expected_kospi200_count", "actual_kospi200_count",
    "expected_kosdaq150_count", "actual_kosdaq150_count", "performance_count",
    "status", "error_code", "started_at", "finished_at",
)
LABELS = {
    "index_universe": "지수", "selection_week_end": "선정 주 기준일",
    "membership_as_of": "구성종목 기준일", "rank": "순위", "ticker": "종목코드",
    "stock_name": "종목명", "weekly_return_pct": "선정 주간수익률(%)",
    "entry_close": "매수가", "shares": "수량", "entry_value": "매수금액",
    "valuation_date": "평가일", "holding_session": "보유 거래일", "close": "평가 종가",
    "market_value": "평가금액", "profit_loss": "평가손익", "return_pct": "누적수익률(%)",
    "max_return_pct": "최대수익률(%)", "max_drawdown_pct": "최대낙폭(%)",
    "benchmark_return_pct": "시장수익률(%)", "excess_return_pct": "초과수익률(%)",
    "rank_group": "순위 구간", "sample_count": "표본 수", "positive_probability": "상승 확률",
    "average_return_pct": "평균수익률(%)", "median_return_pct": "중앙수익률(%)",
    "stddev_return_pct": "표준편차", "average_excess_return_pct": "평균 초과수익률(%)",
    "ci95_low": "95% 하한", "ci95_high": "95% 상한", "target_date": "대상일",
    "target_week_end": "완료 주 기준일", "mode": "실행 방식", "source_latest_date": "원천 최신일",
    "expected_kospi200_count": "KOSPI200 기대", "actual_kospi200_count": "KOSPI200 실제",
    "expected_kosdaq150_count": "KOSDAQ150 기대", "actual_kosdaq150_count": "KOSDAQ150 실제",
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
            ["selection_week_end", "index_universe", "rank", "ticker"],
            ascending=[False, True, True, True], kind="mergesort",
        ).reset_index(drop=True)
    return latest, _frame(snapshot.horizons, HORIZON_COLUMNS), _frame(snapshot.runs, RUN_COLUMNS)


def present_run_result(result) -> str:
    return (
        f"기준일 {result.target_date} · 완료 주 {result.target_week_end} · "
        f"KOSPI200 신규 {result.actual_kospi200_count:,}건 · "
        f"KOSDAQ150 신규 {result.actual_kosdaq150_count:,}건 · "
        f"전체 사건 {result.total_events:,}건 · 평가 {result.performance_count:,}건"
    )
