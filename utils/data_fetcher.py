import pandas as pd
import requests
from datetime import datetime, timedelta
import os

def get_available_coins():
    """Return a list of available cryptocurrencies"""
    return ['BTC', 'ETH', 'BNB', 'ADA', 'DOT', 'XRP', 'DOGE', 'USDT', 'SOL', 'MATIC']

def get_crypto_data(symbol, days):
    """
    Fetch cryptocurrency data from CryptoCompare API
    """
    # Get API key from environment variables
    api_key = os.getenv('CRYPTOCOMPARE_API_KEY')
    if not api_key:
        raise Exception("CryptoCompare API key not found. Please provide an API key.")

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
        "limit": days * 24,  # Hours in the specified days
        "toTs": end_ts
    }

    try:
        response = requests.get(url, params=params, headers=headers)
        response.raise_for_status()  # Raise an exception for bad status codes
        data = response.json()

        if data.get('Response') == 'Error':
            raise Exception(f"API Error: {data.get('Message', 'Unknown error')}")

        if not data.get('Data', {}).get('Data'):
            raise Exception(f"No data available for {symbol}")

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

        return df

    except requests.exceptions.RequestException as e:
        raise Exception(f"Network error: {str(e)}")
    except ValueError as e:
        raise Exception(f"Error parsing API response: {str(e)}")
    except Exception as e:
        raise Exception(f"Error fetching data: {str(e)}")