import pytest
import pandas as pd
from datetime import datetime, timedelta
import os
from pathlib import Path
from app.trade_logger import TradeLogger

@pytest.fixture
def trade_logger(tmp_path):
    """Create a trade logger with a temporary directory."""
    return TradeLogger(log_dir=str(tmp_path))

@pytest.fixture
def sample_trade():
    """Create a sample trade for testing."""
    return {
        'symbol': 'AAPL',
        'qty': 100,
        'side': 'buy',
        'order_type': 'market',
        'price': 150.0
    }

def test_trade_logger_initialization(trade_logger, tmp_path):
    """Test trade logger initialization."""
    assert isinstance(trade_logger.log_dir, Path)
    assert trade_logger.log_dir.exists()
    assert (trade_logger.log_dir / "trading.log").exists()
    
def test_log_trade(trade_logger, sample_trade):
    """Test logging a trade."""
    trade_logger.log_trade(sample_trade)
    
    # Check if trade was logged to CSV
    log_file = trade_logger.log_dir / "trades.csv"
    assert log_file.exists()
    
    df = pd.read_csv(log_file)
    assert len(df) == 1
    assert df.iloc[0]['symbol'] == sample_trade['symbol']
    assert df.iloc[0]['qty'] == sample_trade['qty']
    assert df.iloc[0]['side'] == sample_trade['side']
    
def test_duplicate_trade_detection(trade_logger, sample_trade):
    """Test duplicate trade detection."""
    # Log first trade
    trade_logger.log_trade(sample_trade)
    
    # Try to log same trade again
    trade_logger.log_trade(sample_trade)
    
    # Check that only one trade was logged
    log_file = trade_logger.log_dir / "trades.csv"
    df = pd.read_csv(log_file)
    assert len(df) == 1
    
def test_get_trade_history(trade_logger, sample_trade):
    """Test retrieving trade history."""
    # Log a trade
    trade_logger.log_trade(sample_trade)
    
    # Get trade history
    history = trade_logger.get_trade_history()
    
    assert isinstance(history, pd.DataFrame)
    assert len(history) == 1
    assert history.iloc[0]['symbol'] == sample_trade['symbol']
    
def test_get_trade_history_with_date_filter(trade_logger, sample_trade):
    """Test retrieving trade history with date filter."""
    # Log a trade
    trade_logger.log_trade(sample_trade)
    
    # Get trade history with future date filter
    future_date = datetime.now() + timedelta(days=1)
    history = trade_logger.get_trade_history(start_date=future_date)
    
    assert isinstance(history, pd.DataFrame)
    assert len(history) == 0
    
def test_clear_trade_history(trade_logger, sample_trade):
    """Test clearing trade history."""
    # Log a trade
    trade_logger.log_trade(sample_trade)
    
    # Clear history
    trade_logger.clear_trade_history()
    
    # Try to log same trade again
    trade_logger.log_trade(sample_trade)
    
    # Check that both trades were logged (since history was cleared)
    log_file = trade_logger.log_dir / "trades.csv"
    df = pd.read_csv(log_file)
    assert len(df) == 2 