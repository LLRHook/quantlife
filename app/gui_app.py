import sys
from pathlib import Path
import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
import plotly.graph_objects as go
import plotly.express as px
from typing import Dict, Optional
import json
import logging
import smtplib
from email.mime.text import MIMEText
import os
from dotenv import load_dotenv

# Add project root to Python path
project_root = str(Path(__file__).parent.parent)
if project_root not in sys.path:
    sys.path.append(project_root)

from app.trading import AlpacaTrader
from app.strategy import Strategy
from app.live_trading import LiveTrader
from app.data_fetcher import fetch_historical_data
from app.backtest_report import BacktestReport

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('trading.log')
    ]
)
logger = logging.getLogger(__name__)

# Page config
st.set_page_config(
    page_title="QuantLife Backtester",
    page_icon="📈",
    layout="wide"
)

# Initialize session state
if 'backtest_results' not in st.session_state:
    st.session_state.backtest_results = None
if 'cached_data' not in st.session_state:
    st.session_state.cached_data = {}

class TradingGUI:
    def __init__(self):
        """Initialize the trading GUI"""
        self.load_config()
        self.setup_components()
        
    def load_config(self):
        """Load configuration from session state or initialize defaults"""
        if 'config' not in st.session_state:
            st.session_state.config = {
                'symbols': ['AAPL', 'MSFT', 'GOOGL'],
                'buy_frequency_days': 30,
                'hold_period_days': 366,
                'initial_capital': 100000,
                'position_size': 0.1,
                'email_alerts': False,
                'email': '',
                'alert_thresholds': {
                    'drawdown': 0.1,
                    'profit': 0.1
                }
            }
            
    def setup_components(self):
        """Initialize trading components"""
        # Get API credentials from environment variables
        api_key = os.getenv('ALPACA_KEY')
        api_secret = os.getenv('ALPACA_SECRET')
        base_url = os.getenv('ALPACA_BASE_URL')
        
        if not all([api_key, api_secret, base_url]):
            st.error("Missing Alpaca API credentials. Please set ALPACA_KEY, ALPACA_SECRET, and ALPACA_BASE_URL environment variables.")
            st.stop()
            
        self.trader = AlpacaTrader(
            api_key=api_key,
            api_secret=api_secret,
            base_url=base_url
        )
        
        self.strategy = Strategy(
            symbols=st.session_state.config['symbols'],
            position_size=st.session_state.config['position_size']
        )
        
        self.live_trader = LiveTrader(
            trader=self.trader,
            strategy=self.strategy,
            buy_frequency_days=st.session_state.config['buy_frequency_days'],
            hold_period_days=st.session_state.config['hold_period_days']
        )
        
    def send_alert(self, subject: str, message: str):
        """Send alert through configured channels"""
        # Always log alerts
        logger.info(f"Alert - {subject}: {message}")
        
        # Send email if configured
        if st.session_state.config['email_alerts'] and st.session_state.config['email']:
            try:
                msg = MIMEText(message)
                msg['Subject'] = f"QuantLife Alert: {subject}"
                msg['From'] = "trading.alerts@quantlife.com"
                msg['To'] = st.session_state.config['email']
                
                with smtplib.SMTP('smtp.gmail.com', 587) as server:
                    server.starttls()
                    server.login(
                        st.secrets["EMAIL_USER"],
                        st.secrets["EMAIL_PASSWORD"]
                    )
                    server.send_message(msg)
                    
                logger.info(f"Email alert sent: {subject}")
            except Exception as e:
                logger.error(f"Failed to send email alert: {e}")
            
    def check_alert_conditions(self, portfolio_state: Dict):
        """Check if any alert conditions are met"""
        # Calculate metrics
        total_value = portfolio_state['total_value']
        initial_value = st.session_state.config['initial_capital']
        drawdown = (initial_value - total_value) / initial_value
        profit = (total_value - initial_value) / initial_value
        
        # Check thresholds
        if drawdown >= st.session_state.config['alert_thresholds']['drawdown']:
            self.send_alert(
                "Drawdown Alert",
                f"Portfolio drawdown of {drawdown:.1%} has exceeded threshold"
            )
            
        if profit >= st.session_state.config['alert_thresholds']['profit']:
            self.send_alert(
                "Profit Alert",
                f"Portfolio profit of {profit:.1%} has exceeded threshold"
            )
            
    def plot_equity_curves(
        self,
        live_data: pd.DataFrame,
        backtest_data: pd.DataFrame
    ):
        """Plot live vs backtest equity curves"""
        fig = go.Figure()
        
        # Add live equity curve
        fig.add_trace(go.Scatter(
            x=live_data.index,
            y=live_data['equity_value'],
            name='Live Trading',
            line=dict(color='blue')
        ))
        
        # Add backtest equity curve
        fig.add_trace(go.Scatter(
            x=backtest_data.index,
            y=backtest_data['equity_value'],
            name='Backtest',
            line=dict(color='green', dash='dash')
        ))
        
        fig.update_layout(
            title='Live vs Backtest Performance',
            xaxis_title='Date',
            yaxis_title='Portfolio Value ($)',
            hovermode='x unified'
        )
        
        return fig
        
    def display_account_info(self):
        """Display Alpaca account information"""
        try:
            account = self.trader.get_account()
            positions = self.trader.get_positions()
            
            # Account summary
            st.subheader("Account Summary")
            col1, col2, col3 = st.columns(3)
            
            with col1:
                st.metric("Equity", f"${float(account.equity):,.2f}")
            with col2:
                st.metric("Cash", f"${float(account.cash):,.2f}")
            with col3:
                st.metric("Buying Power", f"${float(account.buying_power):,.2f}")
                
            # Positions table
            if positions:
                st.subheader("Current Positions")
                positions_df = pd.DataFrame.from_dict(positions, orient='index')
                positions_df['unrealized_pl_pct'] = (
                    positions_df['unrealized_pl'] / 
                    (positions_df['qty'] * positions_df['avg_entry_price'])
                )
                
                st.dataframe(
                    positions_df[[
                        'qty', 'avg_entry_price', 'current_price',
                        'market_value', 'unrealized_pl', 'unrealized_pl_pct'
                    ]].style.format({
                        'avg_entry_price': '${:,.2f}',
                        'current_price': '${:,.2f}',
                        'market_value': '${:,.2f}',
                        'unrealized_pl': '${:,.2f}',
                        'unrealized_pl_pct': '{:.1%}'
                    })
                )
            else:
                st.info("No positions currently held")
                
        except Exception as e:
            st.error(f"Error fetching account information: {str(e)}")
            logger.error(f"Error in display_account_info: {str(e)}")
            
    def display_manual_controls(self):
        """Display manual trading controls"""
        st.subheader("Manual Controls")
        
        col1, col2, col3 = st.columns(3)
        
        with col1:
            if st.button("🛑 Emergency Sell All"):
                try:
                    self.trader.liquidate_positions()
                    st.success("Emergency sell orders placed")
                    self.send_alert(
                        "Emergency Sell",
                        "All positions have been sold"
                    )
                except Exception as e:
                    st.error(f"Error liquidating positions: {str(e)}")
                    logger.error(f"Error in emergency sell: {str(e)}")
                    
        with col2:
            if st.button("⏸️ Pause Trading"):
                st.session_state.trading_paused = True
                st.rerun()
                
        with col3:
            if st.button("▶️ Resume Trading"):
                st.session_state.trading_paused = False
                st.rerun()
                
                # Immediately trigger one trading cycle
                try:
                    self.live_trader.run()
                    st.rerun()  # Refresh the dashboard
                except Exception as e:
                    st.error(f"Error executing trading cycle: {str(e)}")
                    logger.error(f"Error in trading cycle: {str(e)}")
                    
    def display_settings(self):
        """Display and update settings"""
        st.sidebar.subheader("Settings")
        
        # Trading parameters
        st.sidebar.subheader("Trading Parameters")
        symbols = st.sidebar.multiselect(
            "Trading Symbols",
            options=['AAPL', 'MSFT', 'GOOGL', 'AMZN', 'META'],
            default=st.session_state.config['symbols']
        )
        
        # Quick-test mode
        quick_test = st.sidebar.checkbox("Quick-test Mode", value=False)
        if quick_test:
            buy_frequency = 0  # Buy every day
            hold_period = 1    # Hold for 1 day
        else:
            buy_frequency = st.sidebar.number_input(
                "Buy Frequency (days)",
                min_value=1,
                value=st.session_state.config['buy_frequency_days']
            )
            hold_period = st.sidebar.number_input(
                "Hold Period (days)",
                min_value=1,
                value=st.session_state.config['hold_period_days']
            )
            
        position_size = st.sidebar.slider(
            "Position Size (%)",
            min_value=1,
            max_value=100,
            value=int(st.session_state.config['position_size'] * 100)
        ) / 100
        
        # Alert settings
        st.sidebar.subheader("Alert Settings")
        email_alerts = st.sidebar.checkbox(
            "Email Alerts",
            value=st.session_state.config['email_alerts']
        )
        if email_alerts:
            email = st.sidebar.text_input(
                "Email Address",
                value=st.session_state.config['email']
            )
            
        # Alert thresholds
        drawdown_threshold = st.sidebar.slider(
            "Drawdown Alert Threshold (%)",
            min_value=1,
            max_value=50,
            value=int(st.session_state.config['alert_thresholds']['drawdown'] * 100)
        ) / 100
        
        profit_threshold = st.sidebar.slider(
            "Profit Alert Threshold (%)",
            min_value=1,
            max_value=50,
            value=int(st.session_state.config['alert_thresholds']['profit'] * 100)
        ) / 100
        
        # Save settings
        if st.sidebar.button("Save Settings"):
            st.session_state.config.update({
                'symbols': symbols,
                'buy_frequency_days': buy_frequency,
                'hold_period_days': hold_period,
                'position_size': position_size,
                'email_alerts': email_alerts,
                'email': email if email_alerts else '',
                'alert_thresholds': {
                    'drawdown': drawdown_threshold,
                    'profit': profit_threshold
                }
            })
            self.setup_components()
            st.sidebar.success("Settings saved!")
            
    def run(self):
        """Run the Streamlit GUI"""
        st.title("QuantLife Trading Dashboard")
        
        # Display settings sidebar
        self.display_settings()
        
        # Main content
        tab1, tab2, tab3 = st.tabs([
            "📈 Performance",
            "💰 Account",
            "🎮 Controls"
        ])
        
        with tab1:
            # Get performance data
            portfolio_history = pd.DataFrame(self.live_trader.trades)
            backtest_file = "data/backtest/results.csv"
            
            if Path(backtest_file).exists():
                backtest_data = pd.read_csv(backtest_file)
                comparison = self.live_trader.compare_performance(backtest_file)
                
                # Display metrics
                col1, col2, col3, col4 = st.columns(4)
                with col1:
                    st.metric(
                        "Live Returns",
                        f"${comparison['live_returns']:,.2f}",
                        f"{comparison['return_difference']:+,.2f}"
                    )
                with col2:
                    st.metric(
                        "Live Win Rate",
                        f"{comparison['live_win_rate']:.1%}",
                        f"{comparison['win_rate_difference']:+.1%}"
                    )
                with col3:
                    st.metric(
                        "Live Trades",
                        comparison['live_trades']
                    )
                with col4:
                    st.metric(
                        "Backtest Trades",
                        comparison['backtest_trades']
                    )
                    
                # Plot equity curves
                fig = self.plot_equity_curves(portfolio_history, backtest_data)
                st.plotly_chart(fig, use_container_width=True)
                
        with tab2:
            self.display_account_info()
            
        with tab3:
            self.display_manual_controls()
            
        # Check alert conditions
        portfolio_state = self.trader.get_portfolio_state()
        self.check_alert_conditions(portfolio_state)
        
        # Run trading loop if not paused
        if not st.session_state.get("trading_paused", False):
            try:
                self.live_trader.run()
            except Exception as e:
                st.error(f"Error in trading loop: {str(e)}")
                logger.error(f"Error in trading loop: {str(e)}")

        # Add a refresh button
        if st.button('Refresh Data'):
            st.rerun()

def main():
    gui = TradingGUI()
    gui.run()
    
if __name__ == "__main__":
    main()
