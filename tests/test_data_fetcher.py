import pytest
import pandas as pd
from datetime import datetime, timedelta
from app.data_fetcher import fetch_yahoo_api_data, fetch_historical_data, save_to_csv
import os
from pathlib import Path

def test_save_to_csv():
    """Test saving DataFrame to CSV"""
    # Create test data
    test_df = pd.DataFrame({
        'Date': pd.date_range(start='2020-01-01', periods=5),
        'Close': [100, 101, 102, 103, 104]
    })
    test_df.set_index('Date', inplace=True)
    
    # Save and verify
    file_path = save_to_csv('TEST', test_df)
    assert os.path.exists(file_path)
    assert Path(file_path).name == 'test_historical.csv'
    
    # Cleanup
    os.remove(file_path)

def test_fetch_yahoo_api_data():
    """Test direct Yahoo API data fetching"""
    end = int(datetime.now().timestamp())
    start = int((datetime.now() - timedelta(days=7)).timestamp())
    
    # Test with a known stock
    df = fetch_yahoo_api_data('AAPL', start, end)
    
    # Verify DataFrame structure
    assert isinstance(df, pd.DataFrame)
    if not df.empty:
        assert all(col in df.columns for col in ['Open', 'High', 'Low', 'Close', 'Volume'])
        assert isinstance(df.index, pd.DatetimeIndex)

def test_fetch_historical_data():
    """Test the main data fetching function with fallbacks"""
    # Test with a known stock
    df = fetch_historical_data('AAPL', period='1mo')
    
    # Verify DataFrame structure
    assert isinstance(df, pd.DataFrame)
    if not df.empty:
        assert all(col in df.columns for col in ['Open', 'High', 'Low', 'Close', 'Volume'])
        assert isinstance(df.index, pd.DatetimeIndex)
        
        # Verify CSV was saved
        csv_path = Path('data') / 'aapl_historical.csv'
        assert csv_path.exists()
        
        # Cleanup
        csv_path.unlink()

def test_fetch_historical_data_invalid_symbol():
    """Test behavior with invalid symbol"""
    df = fetch_historical_data('INVALID_SYMBOL_123')
    assert df.empty

@pytest.mark.parametrize("symbol", ['AAPL', 'MSFT', 'GOOGL'])
def test_multiple_symbols(symbol):
    """Test data fetching with multiple symbols"""
    df = fetch_historical_data(symbol, period='1mo')
    assert isinstance(df, pd.DataFrame)
    if not df.empty:
        assert all(col in df.columns for col in ['Open', 'High', 'Low', 'Close', 'Volume'])
        
        # Cleanup
        csv_path = Path('data') / f'{symbol.lower()}_historical.csv'
        if csv_path.exists():
            csv_path.unlink() 