# app/data_fetcher.py

import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta
import logging
import time
from requests.exceptions import RequestException
from urllib3.exceptions import MaxRetryError
import requests
import json
import os
from pathlib import Path

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def save_to_csv(symbol: str, df: pd.DataFrame) -> str:
    """
    Save DataFrame to CSV in data/ directory.
    Creates directory if it doesn't exist.
    
    Args:
        symbol (str): Stock symbol
        df (pd.DataFrame): DataFrame to save
        
    Returns:
        str: Path to saved file
    """
    data_dir = Path("data")
    data_dir.mkdir(exist_ok=True)
    
    file_path = data_dir / f"{symbol.lower()}_historical.csv"
    df.to_csv(file_path)
    logger.info(f"Saved {symbol} data to {file_path}")
    return str(file_path)

def fetch_yahoo_api_data(symbol: str, start: int, end: int) -> pd.DataFrame:
    """
    Fetch data directly from Yahoo Finance API.
    
    Args:
        symbol (str): Stock symbol
        start (int): Start timestamp
        end (int): End timestamp
        
    Returns:
        pd.DataFrame: Historical data or empty DataFrame if request fails
    """
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
    }
    
    try:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?period1={start}&period2={end}&interval=1d"
        response = requests.get(url, headers=headers, timeout=10)
        
        if response.status_code == 200:
            data = response.json()
            if 'chart' in data and 'result' in data['chart'] and data['chart']['result']:
                result = data['chart']['result'][0]
                df = pd.DataFrame({
                    'Date': pd.to_datetime(result['timestamp'], unit='s'),
                    'Open': result['indicators']['quote'][0]['open'],
                    'High': result['indicators']['quote'][0]['high'],
                    'Low': result['indicators']['quote'][0]['low'],
                    'Close': result['indicators']['quote'][0]['close'],
                    'Volume': result['indicators']['quote'][0]['volume']
                })
                df.set_index('Date', inplace=True)
                return df
    except Exception as e:
        logger.warning(f"Yahoo API request failed for {symbol}: {str(e)}")
    
    return pd.DataFrame()

def fetch_historical_data(symbol: str, period: str = "5y") -> pd.DataFrame:
    """
    Fetch historical stock data with multiple fallback methods.
    """
    # Try direct HTTP request first
    try:
        logger.info(f"Attempting direct HTTP request for {symbol}...")
        end = int(datetime.now().timestamp())
        start = int((datetime.now() - timedelta(days=365*5)).timestamp())
        
        df = fetch_yahoo_api_data(symbol, start, end)
        if not df.empty:
            logger.info(f"Successfully fetched data for {symbol} using direct HTTP request")
            save_to_csv(symbol, df)  # Cache the successful result
            return df
    except Exception as e:
        logger.warning(f"Direct HTTP request failed for {symbol}: {str(e)}")

    # Try yfinance methods as fallback
    for attempt in range(3):
        try:
            logger.info(f"Attempt {attempt + 1}/3: Trying yfinance for {symbol}...")
            
            # Method 1: Using Ticker
            try:
                ticker = yf.Ticker(symbol)
                df = ticker.history(period=period)
                if not df.empty:
                    logger.info(f"Successfully fetched data for {symbol} using Ticker method")
                    save_to_csv(symbol, df)  # Cache the successful result
                    return df
            except Exception as e:
                logger.warning(f"Ticker method failed for {symbol}: {str(e)}")

            # Method 2: Using yf.download
            try:
                df = yf.download(symbol, period=period, progress=False)
                if not df.empty:
                    logger.info(f"Successfully fetched data for {symbol} using download method")
                    save_to_csv(symbol, df)  # Cache the successful result
                    return df
            except Exception as e:
                logger.warning(f"Download method failed for {symbol}: {str(e)}")

            time.sleep(2 ** attempt)  # Exponential backoff
        except Exception as e:
            logger.error(f"All methods failed for {symbol} on attempt {attempt + 1}: {str(e)}")
            if attempt < 2:
                time.sleep(2 ** attempt)
            continue

    logger.error(f"Failed to fetch data for {symbol} after all attempts")
    return pd.DataFrame()  # Return empty DataFrame if all methods fail
