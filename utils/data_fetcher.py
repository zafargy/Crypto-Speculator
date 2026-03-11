import pandas as pd
import requests
from datetime import datetime, timedelta
import os
import logging

# Configure logging
logger = logging.getLogger(__name__)

def get_available_coins():
    """Return a list of available cryptocurrencies"""
    return ['BTC', 'ETH', 'BNB', 'ADA', 'DOT', 'XRP', 'DOGE', 'USDT', 'SOL', 'MATIC']


def get_daily_data(symbol, days=730):
    """
    Fetch daily OHLCV data from CryptoCompare (histoday endpoint).
    Used for long-term cycle and trend analysis.
    """
    try:
        api_key = os.getenv('CRYPTOCOMPARE_API_KEY')
        if not api_key:
            raise ValueError("CryptoCompare API key not found.")

        url = "https://min-api.cryptocompare.com/data/v2/histoday"
        headers = {'authorization': f'Apikey {api_key}'}
        params = {
            "fsym": symbol,
            "tsym": "USD",
            "limit": min(days, 365),
        }

        logger.info(f"Fetching {days}-day daily data for {symbol}")
        response = requests.get(url, params=params, headers=headers, timeout=15)
        if response.status_code != 200:
            raise requests.exceptions.RequestException(f"HTTP {response.status_code}")

        data = response.json()
        if data.get('Response') == 'Error':
            raise ValueError(data.get('Message', 'Unknown API error'))
        if not data.get('Data', {}).get('Data'):
            raise ValueError(f"No daily data for {symbol}")

        df = pd.DataFrame(data['Data']['Data'])
        df['time'] = pd.to_datetime(df['time'], unit='s')
        df.set_index('time', inplace=True)
        df = df.rename(columns={'volumefrom': 'volume'})
        logger.info(f"Successfully fetched {len(df)} daily candles for {symbol}")
        return df

    except Exception as e:
        logger.error(f"Daily data fetch error: {e}")
        raise

def get_crypto_data(symbol, days):
    """
    Fetch cryptocurrency data from CryptoCompare API
    """
    try:
        # Get API key from environment variables
        api_key = os.getenv('CRYPTOCOMPARE_API_KEY')
        if not api_key:
            logger.error("CryptoCompare API key not found")
            raise ValueError("CryptoCompare API key not found. Please provide an API key.")

        # Calculate timestamp for start date
        end_time = datetime.now()
        start_time = end_time - timedelta(days=days)

        # Convert to Unix timestamp
        end_ts = int(end_time.timestamp())

        # API endpoint
        url = "https://min-api.cryptocompare.com/data/v2/histohour"

        headers = {
            'authorization': f'Apikey {api_key}'
        }

        params = {
            "fsym": symbol,
            "tsym": "USD",
            "limit": min(days * 24, 2000),
            "toTs": end_ts
        }

        logger.info(f"Fetching data for {symbol} from CryptoCompare API")
        response = requests.get(url, params=params, headers=headers)

        # Check for HTTP errors
        if response.status_code != 200:
            logger.error(f"API request failed with status code: {response.status_code}")
            raise requests.exceptions.RequestException(
                f"API request failed with status code: {response.status_code}"
            )

        data = response.json()

        if data.get('Response') == 'Error':
            error_message = data.get('Message', 'Unknown API error')
            logger.error(f"API Error: {error_message}")
            raise ValueError(f"API Error: {error_message}")

        if not data.get('Data', {}).get('Data'):
            logger.error(f"No data available for {symbol}")
            raise ValueError(f"No data available for {symbol}")

        df = pd.DataFrame(data['Data']['Data'])

        # Convert timestamp to datetime
        df['time'] = pd.to_datetime(df['time'], unit='s')
        df.set_index('time', inplace=True)

        # Rename columns
        df = df.rename(columns={
            'open': 'open',
            'high': 'high',
            'low': 'low',
            'close': 'close',
            'volumefrom': 'volume'
        })

        logger.info(f"Successfully fetched data for {symbol}")
        return df

    except requests.exceptions.RequestException as e:
        logger.error(f"Network error: {str(e)}")
        raise Exception(f"Failed to connect to the API: {str(e)}")
    except ValueError as e:
        logger.error(f"Value error: {str(e)}")
        raise
    except Exception as e:
        logger.error(f"Unexpected error: {str(e)}")
        raise Exception(f"An unexpected error occurred: {str(e)}")