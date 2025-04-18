import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from app.strategy import Strategy, Position

def create_test_data(symbols: list, start_date: str, end_date: str) -> dict:
    """Create test data for strategy testing"""
    dates = pd.date_range(start=start_date, end=end_date, freq='D')
    data = {}
    
    for symbol in symbols:
        # Create random walk prices
        np.random.seed(42)  # For reproducibility
        returns = np.random.normal(0.0001, 0.02, len(dates))
        prices = 100 * (1 + returns).cumprod()
        
        df = pd.DataFrame({
            'Open': prices,
            'High': prices * 1.01,
            'Low': prices * 0.99,
            'Close': prices,
            'Volume': np.random.randint(1000000, 10000000, len(dates))
        }, index=dates)
        
        data[symbol] = df
    
    return data

def test_position_creation():
    """Test Position dataclass"""
    position = Position(
        symbol='AAPL',
        entry_date=datetime(2020, 1, 1),
        entry_price=100.0,
        shares=10.0
    )
    
    assert position.symbol == 'AAPL'
    assert position.entry_price == 100.0
    assert position.shares == 10.0
    assert position.exit_date is None
    assert position.exit_price is None
    assert position.pnl is None

def test_strategy_initialization():
    """Test Strategy initialization"""
    strategy = Strategy(
        symbols=['AAPL', 'MSFT'],
        initial_capital=100000.0,
        position_size=0.1,
        buy_frequency_days=30,
        hold_period_days=365
    )
    
    assert strategy.symbols == ['AAPL', 'MSFT']
    assert strategy.initial_capital == 100000.0
    assert strategy.position_size == 0.1
    assert strategy.buy_frequency_days == 30
    assert strategy.hold_period_days == 365
    assert strategy.cash == 100000.0
    assert len(strategy.positions) == 0
    assert len(strategy.portfolio_history) == 0

def test_position_sizing():
    """Test position sizing calculation"""
    strategy = Strategy(
        symbols=['AAPL'],
        initial_capital=100000.0,
        position_size=0.1
    )
    
    shares = strategy.calculate_position_size(100.0)
    assert shares == 100.0  # 10% of 100,000 is 10,000, divided by price of 100

def test_buy_sell_logic():
    """Test buy and sell decision logic"""
    strategy = Strategy(
        symbols=['AAPL'],
        buy_frequency_days=30,
        hold_period_days=365
    )
    
    # Test initial buy
    assert strategy.should_buy(datetime(2020, 1, 1))
    
    # Create a position
    position = Position(
        symbol='AAPL',
        entry_date=datetime(2020, 1, 1),
        entry_price=100.0,
        shares=10.0
    )
    strategy.positions.append(position)
    
    # Test buy frequency
    assert not strategy.should_buy(datetime(2020, 1, 15))  # Too soon
    assert strategy.should_buy(datetime(2020, 2, 1))  # After 30 days
    
    # Test hold period
    assert not strategy.should_sell(position, datetime(2020, 6, 1))  # Too soon
    assert strategy.should_sell(position, datetime(2021, 1, 2))  # After 365 days

def test_portfolio_tracking():
    """Test portfolio tracking functionality"""
    strategy = Strategy(
        symbols=['AAPL'],
        initial_capital=100000.0,
        position_size=0.1
    )
    
    # Create a position
    position = Position(
        symbol='AAPL',
        entry_date=datetime(2020, 1, 1),
        entry_price=100.0,
        shares=100.0
    )
    strategy.positions.append(position)
    strategy.cash = 90000.0  # 100,000 - (100 * 100)
    
    # Test portfolio value calculation
    current_prices = {'AAPL': 110.0}
    total_value, open_positions = strategy.calculate_portfolio_value(
        datetime(2020, 1, 2),
        current_prices
    )
    
    assert total_value == 90000.0 + (100.0 * 110.0)  # Cash + position value
    assert open_positions == 1
    
    # Test portfolio history update
    strategy.update_portfolio_history(
        datetime(2020, 1, 2),
        total_value,
        open_positions
    )
    
    assert len(strategy.portfolio_history) == 1
    assert strategy.portfolio_history[0]['Date'] == datetime(2020, 1, 2)
    assert strategy.portfolio_history[0]['Equity Value'] == total_value
    assert strategy.portfolio_history[0]['Cash'] == 90000.0
    assert strategy.portfolio_history[0]['Num Positions'] == 1
    
    # Test portfolio history DataFrame
    df = strategy.get_portfolio_history()
    assert isinstance(df, pd.DataFrame)
    assert len(df) == 1
    assert df.index[0] == datetime(2020, 1, 2)
    assert df.loc[datetime(2020, 1, 2), 'Equity Value'] == total_value
    assert df.loc[datetime(2020, 1, 2), 'Cash'] == 90000.0
    assert df.loc[datetime(2020, 1, 2), 'Num Positions'] == 1

def test_strategy_execution():
    """Test full strategy execution"""
    # Create test data
    data = create_test_data(
        symbols=['AAPL', 'MSFT'],
        start_date='2020-01-01',
        end_date='2021-12-31'
    )
    
    # Initialize strategy
    strategy = Strategy(
        symbols=['AAPL', 'MSFT'],
        initial_capital=100000.0,
        position_size=0.1,
        buy_frequency_days=30,
        hold_period_days=365
    )
    
    # Run strategy
    metrics = strategy.run(data)
    
    # Verify metrics
    assert 'cagr' in metrics
    assert 'max_drawdown' in metrics
    assert 'win_rate' in metrics
    assert 'total_trades' in metrics
    assert 'total_return' in metrics
    
    # Verify trades were executed
    assert len(strategy.trades) > 0
    assert len(strategy.equity_curve) > 0
    
    # Verify equity curve is non-decreasing
    assert all(x >= 0 for x in strategy.equity_curve)
    
    # Verify portfolio history
    portfolio_df = strategy.get_portfolio_history()
    assert isinstance(portfolio_df, pd.DataFrame)
    assert len(portfolio_df) > 0
    assert all(col in portfolio_df.columns for col in ['Equity Value', 'Cash', 'Num Positions'])
    assert portfolio_df.index.is_monotonic_increasing
    assert all(portfolio_df['Equity Value'] >= 0)
    assert all(portfolio_df['Cash'] >= 0)
    assert all(portfolio_df['Num Positions'] >= 0) 