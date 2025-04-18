# QuantLife Trading System

A quantitative trading system with backtesting and live trading capabilities.

## Setup

1. Clone the repository:
```bash
git clone https://github.com/yourusername/quantlife.git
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
