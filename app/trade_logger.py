import pandas as pd
from datetime import datetime
from pathlib import Path
import logging
from typing import Dict, Optional
import hashlib

class TradeLogger:
    def __init__(self, log_dir: str = "data/trades"):
        """Initialize the trade logger with a directory for storing trade logs."""
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        
        # Configure logging
        self.logger = logging.getLogger(__name__)
        self.logger.setLevel(logging.INFO)
        
        # Add file handler
        log_file = self.log_dir / "trading.log"
        file_handler = logging.FileHandler(log_file)
        file_handler.setFormatter(
            logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
        )
        self.logger.addHandler(file_handler)
        
        # Initialize trade history
        self.trade_history: Dict[str, datetime] = {}
        
    def _generate_trade_id(self, trade_data: Dict) -> str:
        """Generate a unique ID for a trade based on its parameters."""
        trade_str = f"{trade_data['symbol']}_{trade_data['side']}_{trade_data['qty']}_{trade_data['price']}"
        return hashlib.md5(trade_str.encode()).hexdigest()
        
    def is_duplicate_trade(self, trade_data: Dict) -> bool:
        """Check if a trade is a duplicate based on its parameters."""
        trade_id = self._generate_trade_id(trade_data)
        if trade_id in self.trade_history:
            # Check if the trade was executed within the last 5 minutes
            time_diff = datetime.now() - self.trade_history[trade_id]
            if time_diff.total_seconds() < 300:  # 5 minutes
                return True
        return False
        
    def log_trade(self, trade_data: Dict) -> None:
        """Log a trade to both CSV and the trade history."""
        try:
            # Check for duplicates
            if self.is_duplicate_trade(trade_data):
                self.logger.warning(f"Duplicate trade detected: {trade_data}")
                return
                
            # Add timestamp
            trade_data['timestamp'] = datetime.now().isoformat()
            
            # Generate trade ID
            trade_id = self._generate_trade_id(trade_data)
            self.trade_history[trade_id] = datetime.now()
            
            # Create DataFrame
            df = pd.DataFrame([trade_data])
            
            # Append to CSV
            log_file = self.log_dir / "trades.csv"
            df.to_csv(log_file, mode='a', header=not log_file.exists(), index=False)
            
            # Log to file
            self.logger.info(f"Trade executed: {trade_data}")
            
        except Exception as e:
            self.logger.error(f"Error logging trade: {e}")
            raise
            
    def get_trade_history(self, start_date: Optional[datetime] = None) -> pd.DataFrame:
        """Retrieve trade history from CSV file."""
        try:
            log_file = self.log_dir / "trades.csv"
            if not log_file.exists():
                return pd.DataFrame()
                
            df = pd.read_csv(log_file)
            df['timestamp'] = pd.to_datetime(df['timestamp'])
            
            if start_date:
                df = df[df['timestamp'] >= start_date]
                
            return df
            
        except Exception as e:
            self.logger.error(f"Error reading trade history: {e}")
            return pd.DataFrame()
            
    def clear_trade_history(self) -> None:
        """Clear the in-memory trade history."""
        self.trade_history.clear()
        self.logger.info("Trade history cleared") 