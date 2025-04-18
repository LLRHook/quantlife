from datetime import datetime, timedelta
import pandas as pd
import numpy as np
from pathlib import Path

from app.backtest_report import BacktestReport, TradeLog

def create_test_portfolio_history():
    """Create test portfolio history data."""
    dates = pd.date_range(start='2023-01-01', end='2023-12-31', freq='D')
    initial_value = 100000
    
    # Create a series with some realistic price movements
    np.random.seed(42)
    returns = np.random.normal(0.0001, 0.02, len(dates))
    values = initial_value * (1 + returns).cumprod()
    
    df = pd.DataFrame({
        'Equity Value': values
    }, index=dates)
    
    return df

def create_test_trades():
    """Create test trade data."""
    trades = []
    start_date = datetime(2023, 1, 1)
    
    for i in range(10):
        entry_date = start_date + timedelta(days=i*30)
        exit_date = entry_date + timedelta(days=15)
        entry_price = 100 + i
        exit_price = entry_price * (1.2 if i % 3 == 0 else 0.9)  # Mix of wins and losses
        shares = 100
        pnl = (exit_price - entry_price) * shares
        
        trade = TradeLog(
            symbol='AAPL',
            entry_date=entry_date,
            exit_date=exit_date,
            entry_price=entry_price,
            exit_price=exit_price,
            shares=shares,
            pnl=pnl,
            hold_days=15
        )
        trades.append(trade)
    
    return trades

def test_trade_log_generation():
    """Test trade log generation"""
    report = BacktestReport()
    trades = create_test_trades()
    
    # Generate trade log
    trade_df = report.generate_trade_log(trades)
    
    # Verify DataFrame
    assert trade_df is not None
    assert len(trade_df) == len(trades)
    assert all(col in trade_df.columns for col in ['Symbol', 'Entry Date', 'Exit Date', 'P&L'])
    
    # Verify file creation
    assert (report.output_dir / "trade_log.csv").exists()

def test_performance_metrics():
    """Test performance metrics calculation"""
    report = BacktestReport()
    portfolio_history = create_test_portfolio_history()
    trades = create_test_trades()
    
    metrics = report.calculate_performance_metrics(portfolio_history, trades)
    
    # Verify metrics
    assert isinstance(metrics, dict)
    assert all(key in metrics for key in [
        'cagr', 'sharpe_ratio', 'sortino_ratio', 'max_drawdown',
        'win_rate', 'avg_win', 'avg_loss', 'total_trades'
    ])
    
    # Verify empty data handling
    assert report.calculate_performance_metrics(pd.DataFrame(), []) == {}
    assert report.calculate_performance_metrics(portfolio_history, []) == {}

def test_performance_plot():
    """Test performance plot generation"""
    report = BacktestReport()
    portfolio_history = create_test_portfolio_history()
    trades = create_test_trades()
    metrics = report.calculate_performance_metrics(portfolio_history, trades)
    
    # Generate plot
    report.plot_performance(portfolio_history, metrics)
    
    # Verify file creation
    assert (report.output_dir / "performance_chart.png").exists()
    
    # Test empty data handling
    report.plot_performance(pd.DataFrame(), {})
    # Should not raise an exception

def test_summary_report():
    """Test summary report generation"""
    report = BacktestReport()
    portfolio_history = create_test_portfolio_history()
    trades = create_test_trades()
    metrics = report.calculate_performance_metrics(portfolio_history, trades)
    
    # Generate summary
    report.generate_summary_report(metrics)
    
    # Verify file creation
    assert (report.output_dir / "summary_report.txt").exists()
    
    # Test empty data handling
    report.generate_summary_report({})
    # Should not raise an exception

def test_complete_report():
    """Test complete report generation"""
    report = BacktestReport()
    portfolio_history = create_test_portfolio_history()
    trades = create_test_trades()
    
    # Generate complete report
    report.generate_report(portfolio_history, trades)
    
    # Verify all output files were created
    assert (report.output_dir / "trade_log.csv").exists()
    assert (report.output_dir / "performance_chart.png").exists()
    assert (report.output_dir / "summary_report.txt").exists()

def test_empty_data_handling():
    """Test handling of empty data"""
    report = BacktestReport()
    
    # Test with empty portfolio history
    empty_history = pd.DataFrame()
    trades = create_test_trades()
    metrics = report.calculate_performance_metrics(empty_history, trades)
    assert metrics == {}
    
    # Test with empty trades
    portfolio_history = create_test_portfolio_history()
    empty_trades = []
    metrics = report.calculate_performance_metrics(portfolio_history, empty_trades)
    assert metrics == {}
    
    # Test report generation with empty data
    report.generate_report(empty_history, empty_trades)
    # Should not raise an exception 