import pandas as pd
import numpy as np
from datetime import datetime
import matplotlib.pyplot as plt
from pathlib import Path
import logging
from typing import Dict, List, Optional
from dataclasses import dataclass
from functools import cached_property

from app.strategy import Position

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class TradeLog:
    symbol: str
    entry_date: datetime
    exit_date: datetime
    entry_price: float
    exit_price: float
    shares: int
    pnl: float
    hold_days: int


@dataclass
class _ReportHistory:
    """Share calculations within one report, even when the frame is reused later."""
    frame: pd.DataFrame

    @cached_property
    def peak(self) -> pd.Series:
        return self.frame['Equity Value'].expanding().max()

    @cached_property
    def drawdown(self) -> pd.Series:
        return (self.frame['Equity Value'] - self.peak) / self.peak


class BacktestReport:
    def __init__(self, output_dir: str = "backtest_results"):
        """Initialize BacktestReport with output directory."""
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)
        
    def _convert_positions_to_trades(self, positions: List[Position]) -> List[TradeLog]:
        """Convert Position objects to TradeLog objects."""
        trades = []
        for position in positions:
            if position.exit_date and position.exit_price:  # Only include closed positions
                hold_days = (position.exit_date - position.entry_date).days
                trades.append(TradeLog(
                    symbol=position.symbol,
                    entry_date=position.entry_date,
                    exit_date=position.exit_date,
                    entry_price=position.entry_price,
                    exit_price=position.exit_price,
                    shares=position.shares,
                    pnl=position.pnl,
                    hold_days=hold_days
                ))
        return trades

    def generate_trade_log(self, trades: List[TradeLog]) -> Optional[pd.DataFrame]:
        """Generate trade log DataFrame and save to CSV."""
        if not trades:
            logger.warning("No trades to log")
            return None
            
        rows = (
            (t.symbol, t.entry_date, t.exit_date, t.entry_price, t.exit_price,
             t.shares, t.pnl, t.hold_days)
            for t in trades
        )
        trade_df = pd.DataFrame.from_records(
            rows,
            columns=['Symbol', 'Entry Date', 'Exit Date', 'Entry Price',
                     'Exit Price', 'Shares', 'P&L', 'Hold Days'],
        )
        file_path = self.output_dir / "trade_log.csv"
        trade_df.to_csv(file_path, index=False)
        logger.info(f"Trade log saved to {file_path}")
        return trade_df

    def calculate_performance_metrics(self, portfolio_history: pd.DataFrame, trades: List[TradeLog]) -> Dict[str, float]:
        """Calculate performance metrics from portfolio history and trades."""
        return self._calculate_metrics(_ReportHistory(portfolio_history), trades)

    def _calculate_metrics(self, history: _ReportHistory, trades: List[TradeLog]) -> Dict[str, float]:
        portfolio_history = history.frame
        if portfolio_history.empty or not trades:
            logger.warning("Empty portfolio history or trades list")
            return {}

        try:
            # Calculate returns
            portfolio_history['Returns'] = portfolio_history['Equity Value'].pct_change()
            
            # Calculate metrics
            total_days = (portfolio_history.index[-1] - portfolio_history.index[0]).days
            total_years = total_days / 365.0
            
            start_value = portfolio_history['Equity Value'].iloc[0]
            end_value = portfolio_history['Equity Value'].iloc[-1]
            
            total_return = (end_value / start_value) - 1
            cagr = (1 + total_return) ** (1 / total_years) - 1 if total_years > 0 else 0
            
            # Risk metrics
            daily_returns = portfolio_history['Returns'].dropna()
            risk_free_rate = 0.02  # Assuming 2% risk-free rate
            excess_returns = daily_returns - risk_free_rate / 252
            
            daily_std = daily_returns.std()
            mean_excess = excess_returns.mean()
            annual_volatility = daily_std * np.sqrt(252)
            sharpe_ratio = np.sqrt(252) * mean_excess / daily_std if daily_std != 0 else 0

            downside_returns = daily_returns[daily_returns < 0]
            sortino_ratio = np.sqrt(252) * mean_excess / downside_returns.std() if len(downside_returns) > 0 else 0
            max_drawdown = history.drawdown.min()

            # Keep input order and NumPy's reduction for each group.
            gains, losses = [], []
            for trade in trades:
                pnl = trade.pnl
                if pnl > 0:
                    gains.append(pnl)
                elif pnl < 0:
                    losses.append(pnl)

            win_rate = len(gains) / len(trades)
            avg_win = np.mean(gains) / start_value if gains else 0
            avg_loss = np.mean(losses) / start_value if losses else 0
            
            return {
                'cagr': cagr,
                'sharpe_ratio': sharpe_ratio,
                'sortino_ratio': sortino_ratio,
                'max_drawdown': max_drawdown,
                'win_rate': win_rate,
                'avg_win': avg_win,
                'avg_loss': avg_loss,
                'total_trades': len(trades),
                'total_return': total_return,
                'annual_volatility': annual_volatility
            }
            
        except Exception as e:
            logger.error(f"Error calculating performance metrics: {e}")
            return {}

    def plot_performance(self, portfolio_history: pd.DataFrame, metrics: Dict[str, float]) -> None:
        """Generate performance plots including equity curve and drawdown."""
        self._plot_performance(_ReportHistory(portfolio_history), metrics)

    def _plot_performance(self, history: _ReportHistory, metrics: Dict[str, float]) -> None:
        portfolio_history = history.frame
        if portfolio_history.empty:
            logger.warning("Empty portfolio history, skipping plot generation")
            return
            
        try:
            plt.style.use('default')
            
            # Create figure with two subplots
            fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 8))
            
            # Plot equity curve
            ax1.plot(portfolio_history.index, portfolio_history['Equity Value'], label='Portfolio Value')
            ax1.set_title('Portfolio Equity Curve')
            ax1.set_xlabel('Date')
            ax1.set_ylabel('Value ($)')
            ax1.grid(True)
            
            # Add metrics text if available
            if metrics:
                metrics_text = (
                    f"CAGR: {metrics['cagr']:.2%}\n"
                    f"Sharpe: {metrics['sharpe_ratio']:.2f}\n"
                    f"Max DD: {metrics['max_drawdown']:.2%}\n"
                    f"Win Rate: {metrics['win_rate']:.2%}"
                )
                ax1.text(0.02, 0.98, metrics_text, transform=ax1.transAxes,
                        verticalalignment='top', bbox=dict(boxstyle='round', facecolor='white', alpha=0.8))
            ax1.legend()
            
            # Metrics use fractional drawdown, the chart uses percentages.
            portfolio_history['Peak'] = history.peak
            portfolio_history['Drawdown'] = history.drawdown * 100

            ax2.fill_between(portfolio_history.index, portfolio_history['Drawdown'], 0, color='red', alpha=0.3)
            ax2.set_title('Portfolio Drawdown')
            ax2.set_xlabel('Date')
            ax2.set_ylabel('Drawdown (%)')
            ax2.grid(True)
            
            plt.tight_layout()
            file_path = self.output_dir / "performance_chart.png"
            plt.savefig(file_path, dpi=300, bbox_inches='tight')
            logger.info(f"Performance chart saved to {file_path}")
            plt.close()
            
        except Exception as e:
            logger.error(f"Error generating performance plot: {e}")

    def generate_summary_report(self, metrics: Dict[str, float]) -> None:
        """Generate and save summary statistics."""
        if not metrics:
            logger.warning("No metrics available for summary report")
            return
            
        try:
            summary = "Backtest Summary Statistics:\n"
            summary += "=" * 50 + "\n"
            summary += f"Cagr: {metrics['cagr']:.2%}\n"
            summary += f"Sharpe Ratio: {metrics['sharpe_ratio']:.2f}\n"
            summary += f"Sortino Ratio: {metrics['sortino_ratio']:.2f}\n"
            summary += f"Max Drawdown: {metrics['max_drawdown']:.2%}\n"
            summary += f"Win Rate: {metrics['win_rate']:.2%}\n"
            summary += f"Avg Win: {metrics['avg_win']:.2%}\n"
            summary += f"Avg Loss: {metrics['avg_loss']:.2%}\n"
            summary += f"Total Trades: {metrics['total_trades']:.2f}\n"
            summary += f"Total Return: {metrics['total_return']:.2%}\n"
            summary += f"Annual Volatility: {metrics['annual_volatility']:.2f}\n"
            
            print("\n" + summary)
            
            file_path = self.output_dir / "summary_report.txt"
            with open(file_path, 'w') as f:
                f.write(summary)
            logger.info(f"Summary report saved to {file_path}")
            
        except Exception as e:
            logger.error(f"Error generating summary report: {e}")

    def generate_report(self, portfolio_history: pd.DataFrame, positions: List[Position]) -> None:
        """Generate complete backtest report including trade log, performance plots, and summary statistics."""
        try:
            # Convert positions to trades
            trades = self._convert_positions_to_trades(positions)
            
            # Generate trade log
            self.generate_trade_log(trades)
            
            # Reuse the reductions only when both public hooks are unchanged.
            # An extension may replace either hook or mutate the frame between calls.
            if (getattr(self.calculate_performance_metrics, "__func__", None)
                    is BacktestReport.calculate_performance_metrics
                    and getattr(self.plot_performance, "__func__", None)
                    is BacktestReport.plot_performance):
                history = _ReportHistory(portfolio_history)
                metrics = self._calculate_metrics(history, trades)
                self._plot_performance(history, metrics)
            else:
                metrics = self.calculate_performance_metrics(portfolio_history, trades)
                self.plot_performance(portfolio_history, metrics)
            self.generate_summary_report(metrics)
            
        except Exception as e:
            logger.error(f"Error generating complete report: {e}")
