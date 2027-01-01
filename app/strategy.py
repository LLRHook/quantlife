"""An in-memory daily replay over supplied prices. No account or market I/O."""

from dataclasses import dataclass
from datetime import datetime
from heapq import merge
from itertools import groupby
from math import isfinite
from typing import Dict, List, Optional, Tuple

import pandas as pd


_MISSING = object()


@dataclass
class Position:
    symbol: str
    entry_date: datetime
    entry_price: float
    shares: float
    exit_date: Optional[datetime] = None
    exit_price: Optional[float] = None
    pnl: Optional[float] = None


class Strategy:
    def __init__(
        self,
        symbols: List[str],
        position_size: float = 0.1,
        initial_capital: float = 100000,
        buy_frequency_days: int = 30,
        hold_period_days: int = 365,
    ):
        self.symbols = symbols
        self.position_size = position_size
        self.initial_capital = initial_capital
        self.buy_frequency_days = buy_frequency_days
        self.hold_period_days = hold_period_days
        self._reset()

    def _reset(self):
        self.cash = self.initial_capital
        self.positions: List[Position] = []
        self.trades: List[Position] = []
        self.portfolio_history = []
        self.equity_curve = []
        self._last_buy: Dict[str, datetime] = {}

    def get_symbols(self) -> List[str]:
        return self.symbols

    def calculate_position_size(
        self, cash=_MISSING, price=_MISSING
    ) -> int:
        """Keep the two-argument (cash, price) API. A price alone uses replay cash."""
        if price is _MISSING:
            price, cash = cash, self.cash
        if cash is _MISSING:
            cash = self.cash
        if price is _MISSING:
            raise TypeError("price is required")
        return int((cash * self.position_size) / price)

    def should_buy(self, symbol=None, date=None) -> bool:
        """A date alone checks cadence. A symbol also requires no open position."""
        if date is None:
            if not isinstance(symbol, datetime):
                raise TypeError("date is required")
            symbol, date = None, symbol
        if symbol is None:
            last = max((p.entry_date for p in self.positions + self.trades), default=None)
        else:
            if any(p.symbol == symbol and p.exit_date is None for p in self.positions):
                return False
            last = self._last_buy.get(symbol)
        return last is None or (date - last).days >= self.buy_frequency_days

    def should_sell(self, position: Position, date: datetime) -> bool:
        return (
            position.exit_date is None
            and (date - position.entry_date).days >= self.hold_period_days
        )

    def execute_buy(
        self, symbol: str, date: datetime, price: float, cash: float
    ) -> Optional[Position]:
        """Record a simulated entry. The replay debits the cash once."""
        if not self.should_buy(symbol, date):
            return None
        shares = self.calculate_position_size(cash, price)
        if shares <= 0 or shares * price > cash:
            return None
        position = Position(symbol, date, price, shares)
        self.positions.append(position)
        self._last_buy[symbol] = date
        return position

    def execute_sell(
        self, position: Position, date: datetime, price: float
    ) -> Position:
        position.exit_date = date
        position.exit_price = price
        position.pnl = (price - position.entry_price) * position.shares
        return position

    def calculate_portfolio_value(
        self, date: datetime, prices: Dict[str, float]
    ) -> Tuple[float, int]:
        """Mark the current state. Cash already includes all completed exits."""
        value = self.cash
        count = 0
        for position in self.positions:
            if position.exit_date is None:
                value += prices.get(position.symbol, position.entry_price) * position.shares
                count += 1
        return value, count

    def update_portfolio_history(
        self, date: datetime, total_value: float, cash=None, positions=None
    ) -> None:
        """Accept (date, value, count) as well as (date, value, cash, count)."""
        if positions is None:
            if cash is None:
                raise TypeError("position count is required")
            positions, cash = cash, self.cash
        self.portfolio_history.append({
            'Date': date,
            'Equity Value': total_value,
            'Cash': self.cash if cash is None else cash,
            'Num Positions': positions,
        })
        self.equity_curve.append(total_value)

    def get_portfolio_history(self) -> pd.DataFrame:
        """Use the same column names as BacktestReport."""
        return pd.DataFrame.from_records(
            self.portfolio_history, columns=['Date', 'Equity Value', 'Cash', 'Num Positions']
        ).set_index('Date')

    def get_performance_metrics(self) -> Dict[str, float]:
        if not self.portfolio_history:
            return {}
        values = self.get_portfolio_history()['Equity Value']
        change = (values.iloc[-1] - self.initial_capital) / self.initial_capital
        years = (values.index[-1] - values.index[0]).days / 365.25
        peak = values.cummax()
        wins = sum(p.pnl > 0 for p in self.trades)
        return {
            'total_return': change,
            'cagr': (1 + change) ** (1 / years) - 1 if years > 0 else 0,
            'max_drawdown': ((values - peak) / peak).min(),
            'win_rate': wins / len(self.trades) if self.trades else 0,
            'total_trades': len(self.trades),
        }

    def _quotes(self, data):
        """Merge sorted streams, with one row per observed symbol and date."""
        def observations(symbol, series):
            for date, value in series.items():
                if pd.isna(value):
                    continue
                price = float(value)
                if not isfinite(price) or price <= 0:
                    raise ValueError("Close must be positive and finite")
                yield date, symbol, price

        streams = []
        zones = set()
        for symbol in dict.fromkeys(self.symbols):
            if symbol not in data or data[symbol].empty:
                continue
            frame = data[symbol]
            index = frame.index
            if not isinstance(index, pd.DatetimeIndex) or index.hasnans or not index.is_unique:
                raise ValueError("Each symbol needs distinct dates in a DatetimeIndex")
            zones.add(index.tz is not None)
            if len(zones) > 1:
                raise ValueError("Cannot mix local and timezone-aware dates")
            if 'Close' not in frame or not frame.columns.is_unique:
                raise ValueError("Each symbol needs a single Close column")
            series = frame['Close']
            if not index.is_monotonic_increasing:
                series = series.sort_index()
            streams.append(observations(symbol, series))

        # Stable tie order follows the configured symbols, even if data is reordered.
        for date, group in groupby(merge(*streams, key=lambda row: row[0]), key=lambda row: row[0]):
            yield date, {symbol: price for _, symbol, price in group}

    def run(self, data: Dict[str, pd.DataFrame]) -> Dict[str, float]:
        """Replay from initial cash, using only prices observed by each date."""
        self._reset()
        if not isfinite(self.initial_capital) or self.initial_capital <= 0:
            raise ValueError("Initial capital must be positive and finite")
        if not 0 <= self.position_size <= 1:
            raise ValueError("Position size must be between zero and one")
        if self.buy_frequency_days < 0 or self.hold_period_days < 1:
            raise ValueError("Invalid replay intervals")
        marks = {}
        try:
            for date, quotes in self._quotes(data):
                marks.update(quotes)
                remaining = []
                for position in self.positions:
                    if position.symbol in quotes and self.should_sell(position, date):
                        price = quotes[position.symbol]
                        self.execute_sell(position, date, price)
                        self.cash += position.shares * price
                        self.trades.append(position)
                    else:
                        remaining.append(position)
                self.positions = remaining

                held = {p.symbol for p in remaining}
                for symbol, price in quotes.items():
                    if symbol in held:
                        continue
                    bought = self.execute_buy(symbol, date, price, self.cash)
                    if bought is not None:
                        self.cash -= bought.shares * price

                value, count = self.calculate_portfolio_value(date, marks)
                self.update_portfolio_history(date, value, self.cash, count)
            return self.get_performance_metrics()
        except Exception:
            # Callers must never mistake a partial history for a complete replay.
            self._reset()
            raise
