"""Make a new, offline run from an explicit daily CSV. No external accounts."""

import argparse
import csv
import math
import re
from datetime import date
from pathlib import Path

import pandas as pd

from .review import HEADERS
from .strategy import Strategy


def read_quotes(path):
    """Read the three columns without turning symbols like NA into missing values."""
    by_symbol = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream, strict=True)
        if next(rows, None) != ["Date", "Symbol", "Close"]:
            raise ValueError("Expected Date,Symbol,Close")
        for index, row in enumerate(rows, 2):
            try:
                stamp, symbol, value = row
                if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,59}", symbol):
                    raise ValueError("invalid symbol")
                if not re.fullmatch(r"\d{4}-\d\d-\d\d", stamp):
                    raise ValueError("expected YYYY-MM-DD")
                day = date.fromisoformat(stamp)
                price = float(value)
                if not math.isfinite(price) or price <= 0:
                    raise ValueError("invalid close")
                series = by_symbol.setdefault(symbol, {})
                if day in series:
                    raise ValueError("duplicate date and symbol")
                series[day] = price
            except (ValueError, OverflowError) as exc:
                raise ValueError(f"Quote {index}: {exc}") from exc
    if not by_symbol:
        raise ValueError("No daily quotes found")
    return {
        symbol: pd.DataFrame({"Close": list(prices.values())}, index=pd.DatetimeIndex(list(prices)))
        for symbol, prices in by_symbol.items()
    }


def save_run(path, output):
    data = read_quotes(path)
    model = Strategy(list(data))
    model.run(data)
    from .backtest_report import BacktestReport

    output.mkdir()
    report = BacktestReport(output)
    trades = report._convert_positions_to_trades(model.trades)
    if trades:
        report.generate_trade_log(trades)
    else:
        with (output / "trade_log.csv").open("x", encoding="utf-8", newline="") as stream:
            csv.writer(stream).writerow(HEADERS)
    model.get_portfolio_history().to_csv(output / "history.csv")
    return model


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("quotes", type=Path, help="daily Date,Symbol,Close file")
    parser.add_argument("output", type=Path, help="new directory under an existing parent")
    args = parser.parse_args(argv)
    try:
        model = save_run(args.quotes, args.output)
    except (OSError, csv.Error, ValueError, OverflowError) as exc:
        parser.error(str(exc))
    print(f"{len(model.portfolio_history)} days, {len(model.trades)} closed, {len(model.positions)} open")


if __name__ == "__main__":
    main()
