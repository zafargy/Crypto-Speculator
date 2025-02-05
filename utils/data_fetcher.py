import pandas as pd
import requests
from datetime import datetime, timedelta

def get_available_coins():
    """Return a list of available cryptocurrencies"""
    return ['BTC', 'ETH', 'BNB', 'ADA', 'DOT', 'XRP', 'DOGE', 'USDT', 'SOL', 'MATIC']

def get_crypto_data(symbol, days):
    """
    Fetch cryptocurrency data from CryptoCompare API
    """
    # Calculate timestamp for start date
    end_time = datetime.now()
    start_time = end_time - timedelta(days=days)
    
    # Convert to Unix timestamp
    end_ts = int(end_time.timestamp())
    
    # API endpoint
    url = f"https://min-api.cryptocompare.com/data/v2/histohour"
    
    params = {
        "fsym": symbol,
        "tsym": "USD",
        "limit": days * 24,  # Hours in the specified days
        "toTs": end_ts
    }
    
    try:
        response = requests.get(url, params=params)
        data = response.json()
        
        if data['Response'] == 'Success':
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
        else:
            raise Exception("Failed to fetch data from API")
            
    except Exception as e:
        raise Exception(f"Error fetching data: {str(e)}")
