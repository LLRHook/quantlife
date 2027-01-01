# QuantLife Trading System

A quantitative trading system with backtesting and live trading capabilities.

## Compare two exports offline

Run these examples from the project root with Python 3.11 or newer. The
comparison uses only the standard library. It opens the two named files and
writes a new HTML file. Open that file locally in a browser with JavaScript
enabled. All samples are fictional.

```bash
python -m app.review examples/history.json examples/trade_log.csv differences.html
python -m unittest discover -s tests -p test_review.py
```

The sample has three changed pairs, three matches, one pair on each side
without a counterpart and two unpaired records. Choose **Changed**, then
**MOSS** to see how a single recorded quantity differs from the two sides
of a pair. **Save results** writes all filtered results as JSON. **Print page**
includes up to ten results. The HTML contains the entire comparison. Keep it
private even if the current filter hides some rows.

- Use two QuantLife `trade_log.csv` files, two Longinvest
  `longinvest/history-v1` JSON exports or one of each. For a JSON export run
  `python -m src.history_review examples/observations.json --out review.json`
  from the Longinvest project. Each input must be UTF-8 and at most 64 MiB.
- Keys are exact symbols and entry times, to microsecond precision. Dates
  start at midnight. Offset times normalize to UTC. A time with no offset
  stays distinct from UTC. Matching does not round prices or quantities.
- Each CSV row supplies the same quantity for entry and exit. Check both
  prices, both dates and both quantities. Two CSV inputs also compare P&L
  and hold days. In mixed reports those two fields are absent.
- Within a duplicate key, identical records match first. A single pair of
  remaining rows can be compared. Multiple possible pairings stay visible as
  ambiguous. A match describes the exported fields only.

## Replay saved daily closes

For offline simulations install just the reporting dependencies in a fresh
environment. The two output directories and the HTML path must be new.

```bash
python -m pip install -r requirements-report.txt
python -m app.replay examples/quotes.csv earlier
python -m app.replay examples/revised.csv later
python -m app.review earlier/trade_log.csv later/trade_log.csv replay.html
```

The revised fixture changes one exit price and one exit date. Each run
produces `history.csv` and `trade_log.csv`. Only completed pairs enter the
trade log. A run with no completed pairs produces a header-only log.

Use one `Date,Symbol,Close` per day and symbol. Dates use YYYY-MM-DD.
Input order sets symbol priority on shared days. Missing quotes carry
forward the last observed value for the history only. Replaying cannot open
or close a position on an absent quote. Cash is debited once at entry and
credited once at exit. The simulation uses the existing whole-share sizing
rule and omits fees and execution costs.

Each `Strategy.run` starts a fresh replay. Read open entries in `positions`
and completed ones in `trades`. `get_portfolio_history()` now uses the
report's `Date` index and `Equity Value`, `Cash` and `Num Positions` columns.
Migrate consumers of the old lowercase history fields before switching.
The two-argument `calculate_position_size(cash, price)` interface is retained.

To run the offline checks without network calls, install `pytest` and
`pytest-socket` in this environment.

```bash
python -m pytest --disable-socket tests/test_review.py tests/test_replay.py tests/test_strategy.py tests/test_backtest_report.py
```

## Full application setup

1. Clone the repository:
```bash
git clone https://github.com/LLRHook/quantlife.git
cd quantlife
```

2. Create and activate a virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Set up environment variables:
   - Copy `.env.example` to `.env`:
     ```bash
     cp .env.example .env
     ```
   - Edit `.env` and add your Alpaca API credentials:
     ```
     ALPACA_KEY=your_api_key_here
     ALPACA_SECRET=your_api_secret_here
     ALPACA_BASE_URL=https://paper-api.alpaca.markets
     ```
   - For email alerts, add your email settings:
     ```
     EMAIL_USER=your_email@gmail.com
     EMAIL_PASSWORD=your_app_password
     ```

5. Run the Streamlit app:
```bash
streamlit run app/gui_app.py
```

## Features

- Backtesting with customizable parameters
- Live trading with Alpaca
- Trade logging and deduplication
- Email alerts for important events
- Performance tracking and visualization

## Project Structure

```
quantlife/
├── app/
│   ├── gui_app.py          # Streamlit GUI
│   ├── trading.py          # Alpaca trading interface
│   ├── strategy.py         # Trading strategy implementation
│   ├── live_trading.py     # Live trading logic
│   ├── data_fetcher.py     # Historical data fetching
│   ├── backtest_report.py  # Backtest results generation
│   └── trade_logger.py     # Trade logging and deduplication
├── tests/
│   ├── test_trading.py     # Trading tests
│   ├── test_strategy.py    # Strategy tests
│   └── test_trade_logger.py # Trade logger tests
├── data/
│   └── trades/            # Trade logs and history
├── requirements.txt       # Python dependencies
├── .env.example          # Environment variables template
└── README.md             # This file
```

## Testing

Run tests with pytest:
```bash
python -m pytest tests/ -v
```

## Logging

- Trade logs are stored in `data/trades/trades.csv`
- Application logs are written to `trading.log`
- Log level can be configured in `.env`

## Safety Features

- Trade deduplication to prevent duplicate orders
- Error handling with retries for API calls
- Account cleanup functionality
- Emergency sell all positions
- Configurable alert thresholds

## Contributing

1. Fork the repository
2. Create a feature branch
3. Commit your changes
4. Push to the branch
5. Create a Pull Request

## License

MIT License
