"""Small, testable calculations and plain-English stock summaries."""
from __future__ import annotations

import math
from datetime import date
import numpy as np
import pandas as pd


def returns(prices: pd.Series) -> pd.Series:
    """Daily percentage returns, with missing values removed."""
    return prices.astype(float).pct_change().dropna()


def period_return(prices: pd.Series, periods: int) -> float | None:
    """Return over N trading sessions, or None when history is too short."""
    p = prices.dropna().astype(float)
    if len(p) <= periods or p.iloc[-1] <= 0:
        return None
    return float(p.iloc[-1] / p.iloc[-1 - periods] - 1)


def max_drawdown(prices: pd.Series) -> dict:
    """Return drawdown amount and its peak/trough dates."""
    p = prices.dropna().astype(float)
    if p.empty:
        return {"drawdown": None, "peak": None, "trough": None, "recovered": False}
    dd = p / p.cummax() - 1
    trough = dd.idxmin()
    peak = p.loc[:trough].idxmax()
    return {"drawdown": float(dd.loc[trough]), "peak": peak, "trough": trough,
            "recovered": bool(p.loc[trough:].iloc[-1] >= p.loc[peak])}


def metrics(prices: pd.Series, benchmark: pd.Series | None = None) -> dict:
    """Calculate common risk and return metrics from aligned daily closes."""
    p = prices.dropna().astype(float)
    r = returns(p)
    vol = float(r.std(ddof=1) * math.sqrt(252)) if len(r) > 1 else None
    sharpe = float((r.mean() - 0.04 / 252) / r.std(ddof=1) * math.sqrt(252)) if len(r) > 1 and r.std(ddof=1) else None
    beta = None
    if benchmark is not None:
        aligned = pd.concat([r.rename("stock"), returns(benchmark).rename("market")], axis=1).dropna()
        if len(aligned) > 1 and aligned.market.var(ddof=1) > 0:
            beta = float(aligned.stock.cov(aligned.market) / aligned.market.var(ddof=1))
    if len(r):
        best_date, worst_date = r.idxmax(), r.idxmin()
        best, worst = float(r.loc[best_date]), float(r.loc[worst_date])
    else:
        best_date = worst_date = best = worst = None
    return {"return": period_return(p, len(p) - 1) if len(p) > 1 else None,
            "volatility": vol, "sharpe": sharpe, "beta": beta,
            "drawdown": max_drawdown(p), "best": best, "best_date": best_date,
            "worst": worst, "worst_date": worst_date}


def describe(symbol: str, prices: pd.Series, benchmark: pd.Series, history: pd.DataFrame) -> tuple[str, dict]:
    """Build a readable report paragraph plus the metrics used by the UI."""
    p = prices.dropna().astype(float)
    b = benchmark.reindex(p.index).dropna()
    common = p.index.intersection(b.index)
    p, b = p.loc[common], b.loc[common]
    m = metrics(p, b)
    total = period_return(p, len(p) - 1) if len(p) > 1 else None
    market_total = period_return(b, len(b) - 1) if len(b) > 1 else None
    comparison = "outperformed" if total is not None and market_total is not None and total > market_total else "underperformed"
    d = m["drawdown"]
    if d["drawdown"] is None:
        draw_text = "Drawdown data is unavailable."
    else:
        draw_text = (f"Its maximum drawdown was {_pct(d['drawdown'])}, from {pd.Timestamp(d['peak']).date()} to "
                     f"{pd.Timestamp(d['trough']).date()}, and it has {'recovered' if d['recovered'] else 'not recovered'}. ")
    ma50, ma200 = p.rolling(50).mean().iloc[-1], p.rolling(200).mean().iloc[-1]
    trend = "above both its 50-day and 200-day averages" if p.iloc[-1] > ma50 and p.iloc[-1] > ma200 else (
        "below both its 50-day and 200-day averages" if p.iloc[-1] < ma50 and p.iloc[-1] < ma200 else "between or near its 50-day and 200-day averages")
    oneweek, onemonth, threemonth = (period_return(p, n) for n in (5, 21, 63))
    sentence = (f"Over the selected range, {symbol} returned {_pct(total)} versus {_pct(market_total)} for the S&P 500 and {comparison}. "
                f"Annualized volatility was {_pct(m['volatility'])}, meaning its daily moves were {'larger' if (m['volatility'] or 0) > .25 else 'more moderate'} on a year-scaled basis. "
                f"Its Sharpe ratio was {_num(m['sharpe'])} using a 4% risk-free rate (return earned per unit of volatility), and beta was {_num(m['beta'])} (market sensitivity; 1.0 moves roughly with the market). "
                f"{draw_text}Its best day was {_pct(m['best'])} on {_day(m['best_date'])}; its worst was {_pct(m['worst'])} on {_day(m['worst_date'])}. "
                f"The latest price is {trend}. Recent momentum: 1 week {_pct(oneweek)}, 1 month {_pct(onemonth)}, and 3 months {_pct(threemonth)}.")
    m.update({"return": total, "benchmark_return": market_total, "return_1w": oneweek,
              "return_1m": onemonth, "return_3m": threemonth, "trend": trend})
    return sentence, m


def _pct(value):
    return "unavailable" if value is None or not np.isfinite(value) else f"{value:+.2%}"


def _num(value):
    return "unavailable" if value is None or not np.isfinite(value) else f"{value:.2f}"


def _day(value):
    return "unavailable" if value is None else str(pd.Timestamp(value).date())
