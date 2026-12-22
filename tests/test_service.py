"""Focused regression checks for the Electron IPC service's parity features."""
import importlib
import io
import sys
from unittest.mock import patch

import numpy as np
import pandas as pd


with patch.object(sys, "stdin", io.StringIO("")):
    service = importlib.import_module("service")


def load_fixture_data():
    dates = pd.bdate_range("2025-01-01", periods=210)
    service.prices = {
        "NVDA": pd.Series(100 * np.cumprod(np.linspace(1.001, 1.009, len(dates))), index=dates),
        "AMD": pd.Series(100 * np.cumprod(np.linspace(1.002, 1.006, len(dates))), index=dates),
        "SPY": pd.Series(100 * np.cumprod(np.linspace(1.0005, 1.0015, len(dates)),), index=dates),
    }
    service.news = {"NVDA": [{"title": "Fixture headline", "publisher": "Fixture Wire",
                              "date": str(dates[-5].date())}]}
    return dates


def test_scout_context_has_selected_date_and_nearby_headline_sections():
    dates = load_fixture_data()

    sections = service.handle("scout_context", {"symbol": "NVDA", "focus_date": str(dates[-5].date())})

    assert [section["heading"] for section in sections] == [
        "PRICE TRAIL", "CHART CLUES", "HEADLINES TO CHECK"
    ]
    assert str(dates[-5].date()) in sections[0]["body"]
    assert "Fixture headline" in sections[2]["body"]
    assert "not proof" in sections[2]["body"]


def test_scout_head_to_head_includes_return_risk_sharpe_and_correlation():
    load_fixture_data()

    answer = service.handle("scout", {"symbol": "NVDA", "symbols": ["NVDA", "AMD"],
                                       "range_days": 66, "question": "compare the two"})

    assert "higher historical return" in answer
    assert "lower volatility" in answer
    assert "better Sharpe ratio" in answer
    assert "daily return correlation" in answer
