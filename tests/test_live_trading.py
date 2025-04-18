import pytest
from datetime import datetime, timedelta
import pandas as pd
import os
from pathlib import Path
from app.live_trading import LiveTrader
from app.trading import AlpacaTrader
from app.strategy import Strategy

@pytest.fixture
def mock_trader():
    """Create a mock AlpacaTrader for testing"""
    class MockTrader:
        def get_positions(self):
            return {
                'AAPL': {'qty': 10, 'current_price': 150.0},
                'MSFT': {'qty': 5, 'current_price': 200.0}
            }
            
        def get_portfolio_state(self):
            return {
                'cash': 10000.0,
                'positions': {
                    'AAPL': {'qty': 10, 'market_value': 1500.0},
                    'MSFT': {'qty': 5, 'market_value': 1000.0}
                }
            }
            
        def get_live_prices(self, symbols):
            return {
                'AAPL': {'last': 150.0},
                'MSFT': {'last': 200.0}
            }
            
        def place_order(self, symbol, qty, side, order_type):
            return {'id': '123', 'status': 'filled'}
            
    return MockTrader()

@pytest.fixture
def mock_strategy():
    """Create a mock Strategy for testing"""
    class MockStrategy:
        def get_symbols(self):
            return ['AAPL', 'MSFT']
            
        def calculate_position_size(self, symbol, cash):
            return cash * 0.1  # 10% of cash per position
            
    return MockStrategy()

@pytest.fixture
def live_trader(mock_trader, mock_strategy, tmp_path):
    """Create a LiveTrader instance for testing"""
    return LiveTrader(
        trader=mock_trader,
        strategy=mock_strategy,
        buy_frequency_days=30,
        hold_period_days=366,
        data_dir=str(tmp_path)
    )

def test_initialization(live_trader):
    """Test LiveTrader initialization"""
    assert live_trader.buy_frequency_days == 30
    assert live_trader.hold_period_days == 366
    assert isinstance(live_trader.trades, pd.DataFrame)
    assert live_trader.last_buy_date is None

def test_should_buy_today(live_trader):
    """Test buy day determination"""
    # First run should return True
    assert live_trader.should_buy_today()
    
    # Set last buy date to today
    live_trader.last_buy_date = datetime.now()
    assert not live_trader.should_buy_today()
    
    # Set last buy date to 30 days ago
    live_trader.last_buy_date = datetime.now() - timedelta(days=30)
    assert live_trader.should_buy_today()

def test_get_positions_to_sell(live_trader):
    """Test position sell determination"""
    # Add some test trades
    test_trades = pd.DataFrame([
        {
            'symbol': 'AAPL',
            'entry_date': datetime.now() - timedelta(days=400),
            'exit_date': None,
            'entry_price': 100.0,
            'exit_price': None,
            'shares': 10,
            'pnl': None,
            'hold_days': None,
            'status': 'open'
        },
        {
            'symbol': 'MSFT',
            'entry_date': datetime.now() - timedelta(days=200),
            'exit_date': None,
            'entry_price': 150.0,
            'exit_price': None,
            'shares': 5,
            'pnl': None,
            'hold_days': None,
            'status': 'open'
        }
    ])
    live_trader.trades = test_trades
    
    positions_to_sell = live_trader.get_positions_to_sell()
    assert len(positions_to_sell) == 1
    assert positions_to_sell[0]['symbol'] == 'AAPL'
    assert positions_to_sell[0]['shares'] == 10

def test_execute_buys(live_trader):
    """Test buy execution"""
    live_trader.execute_buys()
    
    # Check that trades were recorded
    assert len(live_trader.trades) == 2
    assert set(live_trader.trades['symbol']) == {'AAPL', 'MSFT'}
    assert all(live_trader.trades['status'] == 'open')
    
    # Check that last buy date was updated
    assert live_trader.last_buy_date is not None

def test_execute_sells(live_trader):
    """Test sell execution"""
    # Add a test trade that should be sold
    test_trade = pd.DataFrame([{
        'symbol': 'AAPL',
        'entry_date': datetime.now() - timedelta(days=400),
        'exit_date': None,
        'entry_price': 100.0,
        'exit_price': None,
        'shares': 10,
        'pnl': None,
        'hold_days': None,
        'status': 'open'
    }])
    live_trader.trades = test_trade
    
    live_trader.execute_sells()
    
    # Check that trade was updated
    assert live_trader.trades.iloc[0]['status'] == 'closed'
    assert live_trader.trades.iloc[0]['exit_price'] == 150.0
    assert live_trader.trades.iloc[0]['pnl'] == 500.0  # (150 - 100) * 10

def test_compare_performance(live_trader, tmp_path):
    """Test performance comparison"""
    # Create test backtest file
    backtest_file = tmp_path / "backtest.csv"
    backtest_data = pd.DataFrame([
        {'date': '2023-01-01', 'pnl': 100.0},
        {'date': '2023-02-01', 'pnl': -50.0},
        {'date': '2023-03-01', 'pnl': 200.0}
    ])
    backtest_data.to_csv(backtest_file, index=False)
    
    # Add some test trades
    test_trades = pd.DataFrame([
        {
            'symbol': 'AAPL',
            'entry_date': datetime.now() - timedelta(days=400),
            'exit_date': datetime.now() - timedelta(days=40),
            'entry_price': 100.0,
            'exit_price': 150.0,
            'shares': 10,
            'pnl': 500.0,
            'hold_days': 360,
            'status': 'closed'
        }
    ])
    live_trader.trades = test_trades
    
    # Compare performance
    comparison = live_trader.compare_performance(str(backtest_file))
    
    assert comparison['live_returns'] == 500.0
    assert comparison['backtest_returns'] == 250.0
    assert comparison['live_trades'] == 1
    assert comparison['backtest_trades'] == 3
    assert comparison['live_win_rate'] == 1.0
    assert comparison['backtest_win_rate'] == pytest.approx(2/3)
    assert comparison['return_difference'] == 250.0
    assert comparison['win_rate_difference'] == pytest.approx(1/3) 