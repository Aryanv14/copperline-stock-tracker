import pandas as pd
import pytest
from analysis import period_return, max_drawdown, metrics


def test_period_return_known_answer():
    prices = pd.Series([100, 110, 121], index=pd.date_range("2024-01-01", periods=3))
    assert period_return(prices, 2) == pytest.approx(0.21)


def test_max_drawdown_dates_and_recovery():
    idx = pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"])
    result = max_drawdown(pd.Series([100, 120, 90, 130], index=idx))
    assert result["drawdown"] == pytest.approx(-0.25)
    assert result["peak"] == idx[1]
    assert result["trough"] == idx[2]
    assert result["recovered"] is True


def test_beta_known_answer():
    idx = pd.date_range("2024-01-01", periods=5)
    market_returns = [0.01, -0.02, 0.03, -0.01]
    stock_returns = [2 * r for r in market_returns]
    market = pd.Series([100 * __import__("math").prod(1 + r for r in [0] + market_returns[:i]) for i in range(5)], index=idx)
    stock = pd.Series([100 * __import__("math").prod(1 + r for r in [0] + stock_returns[:i]) for i in range(5)], index=idx)
    assert metrics(stock, market)["beta"] == pytest.approx(2.0)
