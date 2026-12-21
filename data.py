"""Yahoo Finance downloads with a short in-memory cache and column normalization."""
from __future__ import annotations
import time
import threading
import pandas as pd
import yfinance as yf

_cache = {}
_lock = threading.Lock()
TTL_SECONDS = 300


def _extract_close(frame: pd.DataFrame, symbol: str) -> pd.Series:
    """Extract adjusted close robustly from either yfinance column layout."""
    if frame is None or frame.empty:
        return pd.Series(dtype=float, name=symbol)
    if isinstance(frame.columns, pd.MultiIndex):
        for level in range(frame.columns.nlevels):
            vals = frame.columns.get_level_values(level)
            if symbol in vals:
                subset = frame.xs(symbol, axis=1, level=level, drop_level=True)
                if isinstance(subset, pd.DataFrame):
                    col = "Close" if "Close" in subset.columns else subset.columns[0]
                    s = subset[col]
                else: s = subset
                return pd.to_numeric(s, errors="coerce").dropna().rename(symbol)
        close = frame.xs("Close", axis=1, level=0, drop_level=True) if "Close" in frame.columns.get_level_values(0) else frame
        if isinstance(close, pd.DataFrame):
            col = symbol if symbol in close.columns else close.columns[0]
            return pd.to_numeric(close[col], errors="coerce").dropna().rename(symbol)
    cols = list(frame.columns)
    col = "Close" if "Close" in cols else ("Adj Close" if "Adj Close" in cols else cols[0])
    return pd.to_numeric(frame[col], errors="coerce").dropna().rename(symbol)


def fetch_prices(period="2y") -> dict[str, pd.Series]:
    """Download adjusted prices for tracked stocks and SPY, returning cached data when fresh."""
    now = time.monotonic()
    with _lock:
        if "prices" in _cache and now - _cache["prices"][0] < TTL_SECONDS:
            return {k: v.copy() for k, v in _cache["prices"][1].items()}
    raw = yf.download(["NVDA", "AMD", "SPY"], period=period, auto_adjust=True,
                      progress=False, group_by="ticker", threads=False)
    result = {s: _extract_close(raw, s) for s in ("NVDA", "AMD", "SPY")}
    if not any(not s.empty for s in result.values()):
        raise ValueError("Yahoo Finance returned no price data. Check your connection and try again.")
    with _lock: _cache["prices"] = (now, result)
    return {k: v.copy() for k, v in result.items()}


def fetch_symbol(symbol: str, period="2y") -> pd.Series:
    """Download one selected company without refreshing the whole catalogue."""
    now = time.monotonic()
    key = f"symbol:{symbol}:{period}"
    with _lock:
        cached = _cache.get(key)
        if cached and now - cached[0] < TTL_SECONDS:
            return cached[1].copy()
    frame = yf.Ticker(symbol).history(period=period, auto_adjust=True, actions=False)
    prices = _extract_close(frame, symbol)
    if prices.empty:
        raise ValueError(f"No daily price history is available for {symbol} on Yahoo Finance.")
    with _lock:
        _cache[key] = (now, prices)
    return prices.copy()


def fetch_news(symbol: str, limit=5) -> list[dict]:
    """Fetch a few headlines; news failures do not stop the dashboard."""
    try:
        news = yf.Ticker(symbol).news or []
        rows = []
        for item in news[:limit]:
            content = item.get("content", item)
            title = content.get("title", "Headline")
            publisher = content.get("provider", {}).get("displayName", content.get("publisher", "Publisher unavailable"))
            timestamp = content.get("pubDate") or content.get("providerPublishTime")
            try: day = pd.to_datetime(timestamp, unit="s" if isinstance(timestamp, (int, float)) else None).date()
            except Exception: day = "Date unavailable"
            rows.append({"title": title, "publisher": publisher, "date": str(day)})
        return rows
    except Exception:
        return []
