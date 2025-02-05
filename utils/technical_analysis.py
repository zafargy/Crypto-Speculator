import pandas as pd
import numpy as np

def calculate_indicators(df):
    """Calculate technical indicators for the dataset"""
    
    # Calculate RSI
    def calculate_rsi(data, periods=14):
        delta = data['close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=periods).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=periods).mean()
        
        rs = gain / loss
        rsi = 100 - (100 / (1 + rs))
        return rsi
    
    # Calculate MACD
    def calculate_macd(data, fast=12, slow=26, signal=9):
        exp1 = data['close'].ewm(span=fast, adjust=False).mean()
        exp2 = data['close'].ewm(span=slow, adjust=False).mean()
        macd = exp1 - exp2
        signal_line = macd.ewm(span=signal, adjust=False).mean()
        return macd, signal_line
    
    # Calculate Moving Averages
    df['SMA_20'] = df['close'].rolling(window=20).mean()
    df['SMA_50'] = df['close'].rolling(window=50).mean()
    
    # Calculate RSI
    df['RSI'] = calculate_rsi(df)
    
    # Calculate MACD
    df['MACD'], df['MACD_Signal'] = calculate_macd(df)
    
    # Calculate Bollinger Bands
    df['BB_middle'] = df['close'].rolling(window=20).mean()
    df['BB_upper'] = df['BB_middle'] + 2 * df['close'].rolling(window=20).std()
    df['BB_lower'] = df['BB_middle'] - 2 * df['close'].rolling(window=20).std()
    
    return df
