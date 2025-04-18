import pytest
from datetime import datetime, timedelta
from app.trading import AlpacaTrader

@pytest.fixture
def trader():
    return AlpacaTrader()

def test_get_account(trader):
    """Test getting account information"""
    account = trader.get_account()
    assert isinstance(account, dict)
    assert 'equity' in account
    assert 'cash' in account
    assert 'buying_power' in account
    assert 'daytrade_count' in account
    assert 'status' in account

def test_get_positions(trader):
    """Test getting positions"""
    positions = trader.get_positions()
    assert isinstance(positions, dict)
    # If there are positions, check their structure
    if positions:
        for symbol, position in positions.items():
            assert isinstance(symbol, str)
            assert isinstance(position, dict)
            assert 'qty' in position
            assert 'avg_entry_price' in position
            assert 'current_price' in position
            assert 'market_value' in position
            assert 'unrealized_pl' in position

def test_get_portfolio_state(trader):
    """Test getting complete portfolio state"""
    portfolio = trader.get_portfolio_state()
    assert isinstance(portfolio, dict)
    assert 'account' in portfolio
    assert 'positions' in portfolio
    assert 'total_value' in portfolio
    assert 'cash' in portfolio
    assert 'positions_value' in portfolio
    assert 'last_updated' in portfolio
    
    # Verify account data
    account = portfolio['account']
    assert 'equity' in account
    assert 'cash' in account
    assert 'buying_power' in account
    
    # Verify positions data
    positions = portfolio['positions']
    assert isinstance(positions, dict)
    
    # Verify calculations
    assert portfolio['total_value'] == account['equity']
    assert portfolio['cash'] == account['cash']
    assert abs(portfolio['positions_value'] - (portfolio['total_value'] - portfolio['cash'])) < 0.01

def test_get_live_prices(trader):
    """Test getting live prices for multiple symbols"""
    symbols = ['AAPL', 'MSFT', 'GOOGL']
    prices = trader.get_live_prices(symbols)
    
    assert isinstance(prices, dict)
    for symbol in symbols:
        if symbol in prices:
            price_data = prices[symbol]
            assert 'bid' in price_data
            assert 'ask' in price_data
            assert 'last' in price_data
            assert 'volume' in price_data
            assert 'timestamp' in price_data
            
            # Verify price relationships
            assert price_data['bid'] <= price_data['ask']
            assert price_data['last'] >= 0
            assert price_data['volume'] >= 0

def test_get_orders(trader):
    """Test getting orders"""
    orders = trader.get_orders()
    assert isinstance(orders, dict)
    # If there are orders, check their structure
    if orders:
        for order_id, order in orders.items():
            assert isinstance(order_id, str)
            assert isinstance(order, dict)
            assert 'symbol' in order
            assert 'qty' in order
            assert 'side' in order
            assert 'type' in order
            assert 'status' in order

def test_get_bars(trader):
    """Test getting historical bars"""
    bars = trader.get_bars('AAPL', timeframe='1D', limit=5)
    assert isinstance(bars, dict)
    if bars:
        assert 'timestamp' in bars
        assert 'open' in bars
        assert 'high' in bars
        assert 'low' in bars
        assert 'close' in bars
        assert 'volume' in bars
        assert len(bars['timestamp']) <= 5  # Check limit 