from datetime import datetime, timedelta
import pandas as pd
import numpy as np
import pytest

from app.backtest_report import BacktestReport, TradeLog
from app.strategy import Position


@pytest.fixture
def report(tmp_path):
    return BacktestReport(tmp_path)


def create_test_portfolio_history():
    """Create test portfolio history data."""
    dates = pd.date_range(start='2023-01-01', end='2023-12-31', freq='D')
    initial_value = 100000
    
    # Create a series with some realistic price movements
    rng = np.random.RandomState(42)
    returns = rng.normal(0.0001, 0.02, len(dates))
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

def test_trade_log_generation(report):
    """Test trade log generation"""
    trades = create_test_trades()
    
    # Generate trade log
    trade_df = report.generate_trade_log(trades)
    
    # Verify DataFrame
    assert trade_df is not None
    assert len(trade_df) == len(trades)
    assert all(col in trade_df.columns for col in ['Symbol', 'Entry Date', 'Exit Date', 'P&L'])
    
    # Verify file creation
    assert (report.output_dir / "trade_log.csv").exists()

def test_performance_metrics(report):
    """Test performance metrics calculation"""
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

def test_performance_plot(report):
    """Test performance plot generation"""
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

def test_summary_report(report):
    """Test summary report generation"""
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

def test_complete_report(report):
    """Test complete report generation"""
    portfolio_history = create_test_portfolio_history()
    trades = create_test_trades()
    
    # Generate complete report
    report.generate_report(portfolio_history, trades)
    
    # Verify all output files were created
    assert (report.output_dir / "trade_log.csv").exists()
    assert (report.output_dir / "performance_chart.png").exists()
    assert (report.output_dir / "summary_report.txt").exists()

def test_empty_data_handling(report):
    """Test handling of empty data"""
    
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
    assert not list(report.output_dir.iterdir())


@pytest.fixture
def mixed_history():
    # Repeated peaks, unequal intervals and stale columns from an earlier report.
    return pd.DataFrame(
        {'Equity Value': [100., 125., 100., 125., 75., 90.],
         'Peak': -1., 'Drawdown': -1., 'Returns': -1.},
        index=pd.to_datetime(['2020-01-01', '2020-02-01', '2020-03-01',
                              '2020-04-01', '2020-07-01', '2020-12-31']),
    )


def synthetic_trades(pnls):
    day = datetime(2020, 1, 1)
    return [TradeLog('FIX', day, day + timedelta(days=1), 100., 100. + pnl, 1, pnl, 1)
            for pnl in pnls]


def test_exact_report_metrics(report, mixed_history):
    trades = synthetic_trades([5., -3., 0., 15., -2.])
    returns = pd.Series([125 / 100 - 1, 100 / 125 - 1, 125 / 100 - 1,
                         75 / 125 - 1, 90 / 75 - 1])
    excess = returns - 0.02 / 252
    metrics = report.calculate_performance_metrics(mixed_history, trades)

    assert metrics == {
        'cagr': 90 / 100 - 1,
        'sharpe_ratio': np.sqrt(252) * excess.mean() / returns.std(),
        'sortino_ratio': np.sqrt(252) * excess.mean() / returns[returns < 0].std(),
        'max_drawdown': -0.4,
        'win_rate': 2 / 5,
        'avg_win': 0.1,
        'avg_loss': -0.025,
        'total_trades': 5,
        'total_return': 90 / 100 - 1,
        'annual_volatility': returns.std() * np.sqrt(252),
    }
    assert mixed_history['Returns'].isna().tolist() == [True] + [False] * 5
    assert mixed_history['Returns'].iloc[1:].tolist() == returns.tolist()
    assert (mixed_history[['Peak', 'Drawdown']] == -1).all().all()


@pytest.mark.parametrize('pnls, expected', [
    ([0., 0.], (0., 0., 0.)),
    ([1., 3.], (1., 0.02, 0.)),
    ([-3., -7.], (0., 0., -0.05)),
])
def test_flat_history_and_one_sided_trades(report, mixed_history, pnls, expected):
    mixed_history['Equity Value'] = 100.
    metrics = report.calculate_performance_metrics(mixed_history, synthetic_trades(pnls))
    assert (metrics['win_rate'], metrics['avg_win'], metrics['avg_loss']) == expected
    for key in ('sharpe_ratio', 'sortino_ratio', 'annual_volatility', 'max_drawdown'):
        assert metrics[key] == 0


def test_single_downside_sample_and_missing_pnl(report):
    history = pd.DataFrame(
        {'Equity Value': [100., 120., 110.]},
        index=pd.to_datetime(['2020-01-01', '2020-04-01', '2020-07-01']),
    )
    metrics = report.calculate_performance_metrics(history, synthetic_trades([5., np.nan]))
    assert metrics['cagr'] == (1 + (110 / 100 - 1)) ** (1 / (182 / 365)) - 1
    assert np.isnan(metrics['sortino_ratio'])
    assert metrics['win_rate'] == 0.5
    assert metrics['avg_win'] == 0.05
    assert metrics['avg_loss'] == 0


def test_bulk_metric_work(report, mixed_history, monkeypatch):
    class CountedTrades(list):
        visits = 0

        def __iter__(self):
            for trade in super().__iter__():
                self.visits += 1
                yield trade

    trades = CountedTrades(synthetic_trades([5., -3., 0., 15., -2.] * 1024))
    sizes = []
    original_std = pd.Series.std

    def counted_std(series, *args, **kwargs):
        sizes.append(len(series))
        return original_std(series, *args, **kwargs)

    monkeypatch.setattr(pd.Series, 'std', counted_std)
    metrics = report.calculate_performance_metrics(mixed_history, trades)
    assert metrics['total_trades'] == 5120
    assert metrics['win_rate'] == 0.4
    assert metrics['avg_win'] == 0.1
    assert metrics['avg_loss'] == -0.025
    assert trades.visits == len(trades)
    assert sorted(sizes) == [2, 5]  # One downside and one full sample.


def test_complete_report_reuses_only_current_drawdown(report, mixed_history, monkeypatch):
    # The complete report test above already checks PNG output.
    monkeypatch.setattr('app.backtest_report.plt.savefig', lambda *args, **kwargs: None)
    calls = 0
    original_expanding = pd.Series.expanding

    def counted_expanding(series, *args, **kwargs):
        nonlocal calls
        calls += 1
        return original_expanding(series, *args, **kwargs)

    monkeypatch.setattr(pd.Series, 'expanding', counted_expanding)
    day = datetime(2020, 1, 1)
    positions = [
        Position('ONE', day, 10., 2, day + timedelta(days=2), 12., 4.),
        Position('OPEN', day, 20., 3),
        Position('TWO', day, 30., 1, day + timedelta(days=1), 28., -2.),
    ]
    report.generate_report(mixed_history, positions)
    assert mixed_history['Peak'].tolist() == [100., 125., 125., 125., 125., 125.]
    assert mixed_history['Drawdown'].tolist() == [0., 0., -20., 0., -40., -35 / 125 * 100]
    assert calls == 1
    assert (report.output_dir / 'trade_log.csv').read_text().splitlines() == [
        'Symbol,Entry Date,Exit Date,Entry Price,Exit Price,Shares,P&L,Hold Days',
        'ONE,2020-01-01,2020-01-03,10.0,12.0,2,4.0,2',
        'TWO,2020-01-01,2020-01-02,30.0,28.0,1,-2.0,1',
    ]
    assert 'Max Drawdown: -40.00%' in (report.output_dir / 'summary_report.txt').read_text()

    mixed_history['Equity Value'] = 100.
    report.generate_report(mixed_history, positions)
    assert calls == 2
    assert (mixed_history['Drawdown'] == 0).all()
    assert 'Max Drawdown: 0.00%' in (report.output_dir / 'summary_report.txt').read_text()
