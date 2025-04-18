import pandas as pd
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import logging
from pathlib import Path
import json
from .trading import AlpacaTrader
from .strategy import Strategy

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class LiveTrader:
    def __init__(
        self,
        trader: AlpacaTrader,
        strategy: Strategy,
        buy_frequency_days: int = 30,
        hold_period_days: int = 365
    ):
        """
        Initialize live trading system.
        
        Args:
            trader: AlpacaTrader instance for executing trades
            strategy: Strategy instance for position sizing and signals
            buy_frequency_days: Number of days between buy signals
            hold_period_days: Number of days to hold positions
        """
        self.trader = trader
        self.strategy = strategy
        self.buy_frequency_days = buy_frequency_days
        self.hold_period_days = hold_period_days
        self.data_dir = Path("data/live")
        self.data_dir.mkdir(parents=True, exist_ok=True)
        
        # Load existing trades if any
        self.trades_file = self.data_dir / "live_trades.csv"
        self.trades = self._load_trades()
        
        # Load last buy date
        self.last_buy_file = self.data_dir / "last_buy.json"
        self.last_buy_date = self._load_last_buy_date()
        
    def _load_trades(self) -> pd.DataFrame:
        """Load existing trades from CSV file"""
        if self.trades_file.exists():
            return pd.read_csv(self.trades_file, parse_dates=['entry_date', 'exit_date'])
        return pd.DataFrame(columns=[
            'symbol', 'entry_date', 'exit_date', 'entry_price', 'exit_price',
            'shares', 'pnl', 'hold_days', 'status'
        ])
    
    def _save_trades(self):
        """Save trades to CSV file"""
        self.trades.to_csv(self.trades_file, index=False)
        
    def _load_last_buy_date(self) -> Optional[datetime]:
        """Load last buy date from JSON file"""
        if self.last_buy_file.exists():
            with open(self.last_buy_file, 'r') as f:
                data = json.load(f)
                return datetime.fromisoformat(data['last_buy_date'])
        return None
    
    def _save_last_buy_date(self):
        """Save last buy date to JSON file"""
        with open(self.last_buy_file, 'w') as f:
            json.dump({'last_buy_date': self.last_buy_date.isoformat()}, f)
        
    def _should_buy(self) -> bool:
        """Check if it's time to buy based on frequency."""
        if self.last_buy_date is None:
            return True
            
        days_since_last_buy = (datetime.now() - self.last_buy_date).days
        return days_since_last_buy >= self.buy_frequency_days
        
    def _should_sell(self, position: Dict) -> bool:
        """Check if position should be sold based on hold period."""
        entry_date = datetime.fromisoformat(position['entry_date'])
        days_held = (datetime.now() - entry_date).days
        return days_held >= self.hold_period_days
        
    def _execute_buy(self, symbol: str, price: float, cash: float) -> None:
        """Execute a buy order."""
        try:
            # Calculate position size
            shares = self.strategy.calculate_position_size(cash, price)
            if shares <= 0:
                logger.warning(f"Not enough cash to buy {symbol} at {price}")
                return
                
            # Place order
            order = self.trader.place_order(
                symbol=symbol,
                qty=shares,
                side='buy',
                order_type='market'
            )
            
            if order:
                logger.info(f"Bought {shares} shares of {symbol} at {price}")
                self.last_buy_date = datetime.now()
                self._save_last_buy_date()
                
        except Exception as e:
            logger.error(f"Error executing buy for {symbol}: {str(e)}")
            raise
            
    def _execute_sell(self, symbol: str, position: Dict, price: float) -> None:
        """Execute a sell order."""
        try:
            # Place order
            order = self.trader.place_order(
                symbol=symbol,
                qty=int(position['qty']),
                side='sell',
                order_type='market'
            )
            
            if order:
                logger.info(f"Sold {position['qty']} shares of {symbol} at {price}")
                
        except Exception as e:
            logger.error(f"Error executing sell for {symbol}: {str(e)}")
            raise
        
    def run(self) -> None:
        """Execute one trading cycle."""
        try:
            # Get current portfolio state
            portfolio_state = self.trader.get_portfolio_state()
            cash = portfolio_state['cash']
            
            # Get current positions
            positions = portfolio_state['positions']
            
            # Get live prices for all symbols
            symbols = self.strategy.get_symbols()
            prices = self.trader.get_live_prices(symbols)
            
            # Check for sells
            for symbol, position in positions.items():
                if self._should_sell(position):
                    if symbol in prices and prices[symbol]['last'] > 0:
                        self._execute_sell(symbol, position, prices[symbol]['last'])
                    
            # Check for buys
            if self._should_buy():
                for symbol in symbols:
                    if symbol not in positions and symbol in prices:
                        if prices[symbol]['last'] > 0:
                            self._execute_buy(symbol, prices[symbol]['last'], cash)
                        
        except Exception as e:
            logger.error(f"Error in trading cycle: {str(e)}")
            raise
        
    def compare_performance(self, backtest_file: str) -> Dict:
        """
        Compare live vs backtest performance
        
        Args:
            backtest_file: Path to backtest results CSV
            
        Returns:
            Dictionary with performance comparison metrics
        """
        if not Path(backtest_file).exists():
            logger.error(f"Backtest file not found: {backtest_file}")
            return {}
            
        # Load backtest results
        backtest = pd.read_csv(backtest_file, parse_dates=['date'])
        
        # Calculate live performance metrics
        closed_trades = self.trades[self.trades['status'] == 'closed']
        live_returns = closed_trades['pnl'].sum()
        live_trades = len(closed_trades)
        live_win_rate = len(closed_trades[closed_trades['pnl'] > 0]) / live_trades if live_trades > 0 else 0.0
        
        # Calculate backtest metrics
        backtest_returns = backtest['pnl'].sum()
        backtest_trades = len(backtest)
        backtest_win_rate = len(backtest[backtest['pnl'] > 0]) / backtest_trades if backtest_trades > 0 else 0.0
        
        return {
            'live_returns': live_returns,
            'backtest_returns': backtest_returns,
            'live_trades': live_trades,
            'backtest_trades': backtest_trades,
            'live_win_rate': live_win_rate,
            'backtest_win_rate': backtest_win_rate,
            'return_difference': live_returns - backtest_returns,
            'win_rate_difference': live_win_rate - backtest_win_rate
        } 