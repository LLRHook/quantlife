import os
from typing import Dict, Optional, List
import logging
from datetime import datetime
import alpaca_trade_api as tradeapi
from dotenv import load_dotenv
import time
from .trade_logger import TradeLogger

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class AlpacaTrader:
    def __init__(self, api_key: str, api_secret: str, base_url: str):
        """Initialize the Alpaca trader with API credentials."""
        self.api = tradeapi.REST(api_key, api_secret, base_url)
        self.trade_logger = TradeLogger()
        self.logger = logging.getLogger(__name__)
        
    def _handle_api_error(self, func, *args, **kwargs):
        """Handle API errors with retries and logging."""
        max_retries = 3
        retry_delay = 1  # seconds
        
        for attempt in range(max_retries):
            try:
                return func(*args, **kwargs)
            except Exception as e:
                self.logger.error(f"API error (attempt {attempt + 1}/{max_retries}): {str(e)}")
                if attempt < max_retries - 1:
                    time.sleep(retry_delay * (attempt + 1))  # Exponential backoff
                else:
                    raise
                    
    def get_account(self) -> Dict:
        """Get account information with error handling."""
        return self._handle_api_error(self.api.get_account)
        
    def get_positions(self) -> Dict[str, Dict]:
        """Get positions with error handling."""
        positions = self._handle_api_error(self.api.list_positions)
        return {p.symbol: {
            'qty': int(p.qty),
            'avg_entry_price': float(p.avg_entry_price),
            'current_price': float(p.current_price),
            'market_value': float(p.market_value),
            'unrealized_pl': float(p.unrealized_pl)
        } for p in positions}
        
    def get_portfolio_state(self) -> Dict:
        """Get complete portfolio state with error handling."""
        try:
            account = self.get_account()
            positions = self.get_positions()
            
            total_value = float(account.equity)
            cash = float(account.cash)
            positions_value = sum(p['market_value'] for p in positions.values())
            
            return {
                'account': account,
                'positions': positions,
                'total_value': total_value,
                'cash': cash,
                'positions_value': positions_value,
                'last_updated': datetime.now().isoformat()
            }
            
        except Exception as e:
            self.logger.error(f"Error getting portfolio state: {str(e)}")
            raise
            
    def get_live_prices(self, symbols: List[str]) -> Dict[str, Dict[str, float]]:
        """Get live prices for multiple symbols"""
        try:
            prices = {}
            for symbol in symbols:
                try:
                    # Get the latest trade for the symbol
                    trade = self.api.get_latest_trade(symbol)
                    if trade:
                        prices[symbol] = {
                            'bid': float(trade.price),
                            'ask': float(trade.price),
                            'last': float(trade.price),
                            'volume': int(trade.size),
                            'timestamp': trade.timestamp
                        }
                    else:
                        logger.warning(f"No trade data available for {symbol}")
                        prices[symbol] = {
                            'bid': 0.0,
                            'ask': 0.0,
                            'last': 0.0,
                            'volume': 0,
                            'timestamp': datetime.now()
                        }
                except Exception as e:
                    logger.warning(f"Error getting trade data for {symbol}: {str(e)}")
                    prices[symbol] = {
                        'bid': 0.0,
                        'ask': 0.0,
                        'last': 0.0,
                        'volume': 0,
                        'timestamp': datetime.now()
                    }
            return prices
        except Exception as e:
            logger.error(f"Error getting live prices: {str(e)}")
            raise
            
    def place_order(self, symbol: str, qty: int, side: str, order_type: str = 'market') -> Dict:
        """Place an order with error handling and logging."""
        try:
            # Prepare trade data for logging
            trade_data = {
                'symbol': symbol,
                'qty': qty,
                'side': side,
                'order_type': order_type,
                'price': None  # Will be updated after order execution
            }
            
            # Check for duplicate trades
            if self.trade_logger.is_duplicate_trade(trade_data):
                self.logger.warning(f"Skipping duplicate trade: {symbol} {side} {qty}")
                return None
                
            # Place the order
            order = self._handle_api_error(
                self.api.submit_order,
                symbol=symbol,
                qty=qty,
                side=side,
                type=order_type
            )
            
            # Update trade data with execution price
            trade_data['price'] = float(order.filled_avg_price) if order.filled_avg_price else None
            
            # Log the trade
            self.trade_logger.log_trade(trade_data)
            
            return order
            
        except Exception as e:
            self.logger.error(f"Error placing order: {str(e)}")
            raise
            
    def get_orders(self, status: str = 'open') -> List[Dict]:
        """Get orders with error handling."""
        return self._handle_api_error(self.api.list_orders, status=status)
        
    def cancel_all_orders(self) -> None:
        """Cancel all open orders with error handling."""
        try:
            orders = self.get_orders()
            for order in orders:
                self._handle_api_error(self.api.cancel_order, order.id)
            self.logger.info("All orders cancelled")
        except Exception as e:
            self.logger.error(f"Error cancelling orders: {str(e)}")
            raise
            
    def liquidate_positions(self) -> None:
        """Liquidate all positions with error handling."""
        try:
            positions = self.get_positions()
            for symbol, position in positions.items():
                self.place_order(
                    symbol=symbol,
                    qty=position['qty'],
                    side='sell',
                    order_type='market'
                )
            self.logger.info("All positions liquidated")
        except Exception as e:
            self.logger.error(f"Error liquidating positions: {str(e)}")
            raise
            
    def get_bars(
        self,
        symbol: str,
        timeframe: str = '1D',
        limit: int = 100
    ) -> Optional[Dict]:
        """Get historical bars"""
        try:
            bars = self.api.get_bars(symbol, timeframe, limit=limit)
            return {
                'timestamp': [bar.t for bar in bars],
                'open': [float(bar.o) for bar in bars],
                'high': [float(bar.h) for bar in bars],
                'low': [float(bar.l) for bar in bars],
                'close': [float(bar.c) for bar in bars],
                'volume': [int(bar.v) for bar in bars]
            }
        except Exception as e:
            logger.error(f"Error getting bars: {e}")
            return None 