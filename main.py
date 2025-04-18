# main.py

from app.data_fetcher import fetch_historical_data

def main():
    ticker = "AAPL"
    df = fetch_historical_data(ticker)

    # Print summary
    print(df.head())
    print(f"\nTotal rows: {len(df)}")

if __name__ == "__main__":
    main()
