import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple
import logging
from dataclasses import dataclass
from pathlib import Path

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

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
        initial_capital: float = 100000
    ):
        self.symbols = symbols
        self.position_size = position_size
        self.initial_capital = initial_capital
        self.positions: List[Position] = []
        self.portfolio_history = []
        
    def get_symbols(self) -> List[str]:
        """Get list of symbols to trade."""
        return self.symbols
        
    def calculate_position_size(self, cash: float, price: float) -> int:
        """Calculate position size based on available cash and price."""
        position_value = cash * self.position_size
        shares = position_value / price
        return int(shares)  # Alpaca requires integer shares
        
    def should_buy(self, symbol: str, date: datetime) -> bool:
        """Determine if we should buy a symbol on a given date."""
        # Check if we already have a position
        for pos in self.positions:
            if pos.symbol == symbol and pos.exit_date is None:
                return False
        return True
        
    def should_sell(self, position: Position, date: datetime) -> bool:
        """Determine if we should sell a position on a given date."""
        if position.exit_date is not None:
            return False
            
        hold_period = date - position.entry_date
        return hold_period.days >= 365  # Sell after 1 year
        
    def execute_buy(
        self,
        symbol: str,
        date: datetime,
        price: float,
        cash: float
    ) -> Optional[Position]:
        """Execute a buy order."""
        if not self.should_buy(symbol, date):
            return None
            
        shares = self.calculate_position_size(cash, price)
        if shares <= 0:
            return None
            
        position = Position(
            symbol=symbol,
            entry_date=date,
            entry_price=price,
            shares=shares
        )
        self.positions.append(position)
        return position
        
    def execute_sell(
        self,
        position: Position,
        date: datetime,
        price: float
    ) -> Position:
        """Execute a sell order."""
        position.exit_date = date
        position.exit_price = price
        position.pnl = (price - position.entry_price) * position.shares
        return position
        
    def calculate_portfolio_value(
        self,
        date: datetime,
        prices: Dict[str, float]
    ) -> Tuple[float, int]:
        """Calculate total portfolio value and number of positions."""
        total_value = 0
        open_positions = 0
        
        for position in self.positions:
            if position.exit_date is None:
                # Open position
                current_price = prices.get(position.symbol, position.entry_price)
                position_value = current_price * position.shares
                total_value += position_value
                open_positions += 1
            elif position.exit_date <= date:
                # Closed position
                total_value += position.pnl or 0
                
        return total_value, open_positions
        
    def update_portfolio_history(
        self,
        date: datetime,
        total_value: float,
        cash: float,
        positions: int
    ) -> None:
        """Update portfolio history with current state."""
        self.portfolio_history.append({
            'date': date,
            'equity_value': total_value,
            'cash': cash,
            'positions': positions
        })
        
    def get_portfolio_history(self) -> pd.DataFrame:
        """Get portfolio history as DataFrame."""
        if not self.portfolio_history:
            return pd.DataFrame()
            
        df = pd.DataFrame(self.portfolio_history)
        df.set_index('date', inplace=True)
        return df
        
    def get_performance_metrics(self) -> Dict[str, float]:
        """Calculate performance metrics."""
        if not self.portfolio_history:
            return {}
            
        df = self.get_portfolio_history()
        if df.empty:
            return {}
            
        # Calculate returns
        initial_value = self.initial_capital
        final_value = df['equity_value'].iloc[-1]
        total_return = (final_value - initial_value) / initial_value
        
        # Calculate CAGR
        days = (df.index[-1] - df.index[0]).days
        years = days / 365.25
        cagr = (1 + total_return) ** (1 / years) - 1 if years > 0 else 0
        
        # Calculate max drawdown
        df['peak'] = df['equity_value'].cummax()
        df['drawdown'] = (df['equity_value'] - df['peak']) / df['peak']
        max_drawdown = df['drawdown'].min()
        
        # Calculate win rate
        closed_positions = [p for p in self.positions if p.pnl is not None]
        if closed_positions:
            wins = sum(1 for p in closed_positions if p.pnl > 0)
            win_rate = wins / len(closed_positions)
        else:
            win_rate = 0
            
        return {
            'total_return': total_return,
            'cagr': cagr,
            'max_drawdown': max_drawdown,
            'win_rate': win_rate
        }

    def run(self, data: Dict[str, pd.DataFrame]) -> Dict[str, float]:
        """Run the strategy on historical data"""
        # Sort all dates
        all_dates = sorted(set().union(*[df.index for df in data.values()]))
        
        for date in all_dates:
            # Get current prices
            current_prices = {
                symbol: df.loc[date, 'Close'] 
                for symbol, df in data.items() 
                if date in df.index
            }
            
            # Check for sells
            for position in self.positions[:]:  # Copy to avoid modification during iteration
                if not position.exit_date and self.should_sell(position, date):
                    if position.symbol in current_prices:
                        trade = self.execute_sell(
                            position,
                            date,
                            current_prices[position.symbol]
                        )
                        if trade:
                            self.positions.remove(trade)
            
            # Check for buys
            if self.should_buy(position.symbol, date):
                for symbol in self.symbols:
                    if symbol in current_prices:
                        trade = self.execute_buy(
                            symbol,
                            date,
                            current_prices[symbol],
                            self.initial_capital - self.position_size * self.initial_capital
                        )
                        if trade:
                            self.positions.append(trade)
            
            # Update portfolio value and history
            total_value, open_positions = self.calculate_portfolio_value(date, current_prices)
            self.initial_capital = total_value
            self.update_portfolio_history(date, total_value, self.initial_capital - self.position_size * self.initial_capital, open_positions)
        
        return self.get_performance_metrics()
