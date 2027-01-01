"""Exercises in-memory runs with made-up, sparse inputs."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.backtest_report import BacktestReport
from app.strategy import Strategy
from app.replay import read_quotes, save_run
from app.review import compare, load


def series(values, days=None):
    index = (pd.date_range("2022-01-01", periods=len(values))
             if days is None else pd.to_datetime(days))
    return pd.DataFrame({"Close": values}, index=index)


def test_open_and_completed_positions_are_distinct(tmp_path):
    model = Strategy(["INK"], initial_capital=1000, position_size=0.5, hold_period_days=2)
    metrics = model.run({"INK": series([10, 9, 11])})
    assert model.initial_capital == 1000
    assert model.positions == []
    assert len(model.trades) == 1
    assert model.trades[0].pnl == 50
    assert model.cash == 1050
    assert model.equity_curve == [1000, 950, 1050]
    assert metrics["total_return"] == pytest.approx(0.05)
    assert metrics["max_drawdown"] == pytest.approx(-0.05)
    assert metrics["win_rate"] == 1
    assert metrics["total_trades"] == 1
    report = BacktestReport(tmp_path)
    log = report._convert_positions_to_trades(model.trades)
    assert len(log) == 1 and log[0].hold_days == 2
    frame = model.get_portfolio_history()
    assert report.generate_trade_log(log)["Shares"].tolist() == [50]
    assert report.calculate_performance_metrics(frame, log)["total_return"] == pytest.approx(0.05)


def test_repeatable_and_no_input_mutation():
    model = Strategy(["INK"], position_size=0.5, hold_period_days=1, buy_frequency_days=1)
    frame = series([12, 10, 11], ["2020-01-03", "2020-01-01", "2020-01-02"])
    original = frame.copy(deep=True)
    result = model.run({"INK": frame})
    history = model.get_portfolio_history()
    assert len(model.trades) == 2
    assert len(model.positions) == 1
    assert model.run({"INK": frame}) == result
    pd.testing.assert_frame_equal(history, model.get_portfolio_history())
    pd.testing.assert_frame_equal(frame, original)
    assert model.run({}) == {}
    assert model.cash == model.initial_capital
    assert not model.trades and not model.positions and not model.equity_curve


def test_misses_use_previous_marks_and_never_open_or_close():
    model = Strategy(["INK", "ELM"], position_size=0.5, initial_capital=1000, hold_period_days=2)
    model.run({
        "INK": series([10, 12, np.nan, 11]),
        "ELM": series([10], ["2022-01-03"]),
        "IGNORED": series([999], ["2023-01-05"]),
    })
    assert model.equity_curve == [1000, 1100, 1100, 1050]
    assert model.get_portfolio_history()["Cash"].tolist() == [500, 500, 250, 800]
    assert model.get_portfolio_history()["Num Positions"].tolist() == [1, 1, 2, 1]
    assert model.trades[0].exit_date == pd.Timestamp("2022-01-04")
    assert [p.symbol for p in model.positions] == ["ELM"]


def test_symbol_order_is_configured_and_duplicates_do_not_double_debit():
    model = Strategy(["INK", "INK", "ELM"], initial_capital=100, position_size=.5)
    model.run({"ELM": series([5]), "INK": series([10])})
    assert [(p.symbol, p.shares) for p in model.positions] == [("INK", 5), ("ELM", 5)]
    assert model.cash == 25 and model.equity_curve == [100]
    assert not model.should_buy("INK", pd.Timestamp("2022-04-02"))


def test_no_trades_or_prices():
    model = Strategy(["INK"], position_size=0)
    assert model.run({"INK": series([np.nan])}) == {}
    assert model.run({"INK": series([4, 9])})["total_return"] == 0
    assert model.cash == model.initial_capital and not model.trades


@pytest.mark.parametrize("frame", [
    series([10, float("inf")]), series([10, 0]), series([10, -1]),
    series([10, 12], ["2020-01-02", "2020-01-02"]),
    pd.DataFrame({"Close": [12]}), series([10]).rename(columns={"Close": "Price"}),
])
def test_invalid_data_never_leaves_half_a_result(frame):
    model = Strategy(["INK"])
    with pytest.raises(ValueError):
        model.run({"INK": frame})
    assert model.cash == model.initial_capital and not model.positions
    assert model.get_portfolio_history().empty


def test_no_mixed_timezones():
    local = series([1])
    zoned = local.tz_localize("UTC")
    with pytest.raises(ValueError, match="timezone"):
        Strategy(["INK", "ELM"]).run({"INK": local, "ELM": zoned})


@pytest.mark.parametrize("cash,price", [(32, 1.5), (10.03, 2), (100000, 100), (0, 4)])
def test_two_argument_call_preserves_sizing(cash, price):
    model = Strategy(["INK"], position_size=.05)
    expected = int(cash * .05 / price)
    assert model.calculate_position_size(cash, price) == expected
    assert model.calculate_position_size(cash=cash, price=price) == expected

def test_full_file_round_trip(tmp_path):
    here = Path(__file__).resolve().parents[1] / "examples"
    first = save_run(here / "quotes.csv", tmp_path / "a")
    second = save_run(here / "revised.csv", tmp_path / "b")
    assert len(first.trades) == len(second.trades) == 3
    a = load(tmp_path / "a" / "trade_log.csv")
    b = load(tmp_path / "b" / "trade_log.csv")
    result = compare(a, b)
    assert [(row[1], row[0]) for row in result["rows"]] == [
        ("INK", "changed"), ("ELM", "same"), ("WREN", "changed")
    ]
    with pytest.raises(FileExistsError):
        save_run(here / "quotes.csv", tmp_path / "a")


def test_no_closed_positions(tmp_path):
    file = tmp_path / "one.csv"
    file.write_text("Date,Symbol,Close\n2024-03-04,NA,16\n", encoding="utf-8")
    model = save_run(file, tmp_path / "reports")
    assert [p.symbol for p in model.positions] == ["NA"]
    assert load(tmp_path / "reports" / "trade_log.csv").pairs == []


@pytest.mark.parametrize("data", [
    "", "2020-02-30,INK,2", "2022-01-01,=test,1", "2022-01-01,INK,NaN",
    "2022-01-01,INK,1\n2022-01-01,INK,2", "2023-01-01,INK",
])
def test_invalid_file_rows(tmp_path, data):
    path = tmp_path / "input.csv"
    path.write_text("Date,Symbol,Close\n" + data, encoding="utf-8")
    with pytest.raises(ValueError):
        read_quotes(path)


def test_missing_explicit_price_keeps_two_argument_contract():
    with pytest.raises(TypeError):
        Strategy(["INK"]).calculate_position_size(100, None)


def test_report_preserves_public_hooks(tmp_path):
    calls = []

    class Extension(BacktestReport):
        def calculate_performance_metrics(self, frame, trades):
            calls.append(("metrics", len(frame)))
            return {"custom": 14}

        def plot_performance(self, frame, metrics):
            calls.append(("plot", metrics["custom"]))

        def generate_summary_report(self, metrics):
            calls.append(("summary", metrics["custom"]))

    Extension(tmp_path).generate_report(series([1, 2]), [])
    assert calls == [("metrics", 2), ("plot", 14), ("summary", 14)]
