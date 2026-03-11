import pandas as pd
import numpy as np


def calculate_indicators(df):
    """Calculate technical indicators for the dataset"""

    # --- Moving Averages ---
    df['SMA_20'] = df['close'].rolling(window=20).mean()
    df['SMA_50'] = df['close'].rolling(window=50).mean()
    df['EMA_12'] = df['close'].ewm(span=12, adjust=False).mean()
    df['EMA_26'] = df['close'].ewm(span=26, adjust=False).mean()

    # --- RSI ---
    delta = df['close'].diff()
    gain = delta.where(delta > 0, 0).rolling(window=14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
    rs = gain / loss
    df['RSI'] = 100 - (100 / (1 + rs))

    # --- MACD ---
    df['MACD'] = df['EMA_12'] - df['EMA_26']
    df['MACD_Signal'] = df['MACD'].ewm(span=9, adjust=False).mean()
    df['MACD_Hist'] = df['MACD'] - df['MACD_Signal']

    # --- Bollinger Bands ---
    df['BB_middle'] = df['close'].rolling(window=20).mean()
    df['BB_std'] = df['close'].rolling(window=20).std()
    df['BB_upper'] = df['BB_middle'] + 2 * df['BB_std']
    df['BB_lower'] = df['BB_middle'] - 2 * df['BB_std']
    df['BB_width'] = (df['BB_upper'] - df['BB_lower']) / df['BB_middle']
    df['BB_pct'] = (df['close'] - df['BB_lower']) / (df['BB_upper'] - df['BB_lower'])

    # --- Stochastic Oscillator ---
    low_14 = df['low'].rolling(window=14).min()
    high_14 = df['high'].rolling(window=14).max()
    df['Stoch_K'] = 100 * (df['close'] - low_14) / (high_14 - low_14)
    df['Stoch_D'] = df['Stoch_K'].rolling(window=3).mean()

    # --- ATR (Average True Range) ---
    df['TR'] = pd.concat([
        df['high'] - df['low'],
        (df['high'] - df['close'].shift()).abs(),
        (df['low'] - df['close'].shift()).abs()
    ], axis=1).max(axis=1)
    df['ATR'] = df['TR'].rolling(window=14).mean()

    # --- OBV (On Balance Volume) ---
    obv = [0]
    for i in range(1, len(df)):
        if df['close'].iloc[i] > df['close'].iloc[i - 1]:
            obv.append(obv[-1] + df['volume'].iloc[i])
        elif df['close'].iloc[i] < df['close'].iloc[i - 1]:
            obv.append(obv[-1] - df['volume'].iloc[i])
        else:
            obv.append(obv[-1])
    df['OBV'] = obv

    # --- ADX (Average Directional Index) for trend strength ---
    df['DM_plus'] = df['high'].diff().clip(lower=0)
    df['DM_minus'] = (-df['low'].diff()).clip(lower=0)
    df['DM_plus'] = df['DM_plus'].where(df['DM_plus'] > df['DM_minus'], 0)
    df['DM_minus'] = df['DM_minus'].where(df['DM_minus'] > df['DM_plus'], 0)

    atr_14 = df['ATR']
    di_plus = 100 * df['DM_plus'].rolling(14).mean() / atr_14
    di_minus = 100 * df['DM_minus'].rolling(14).mean() / atr_14
    dx = 100 * (di_plus - di_minus).abs() / (di_plus + di_minus)
    df['ADX'] = dx.rolling(14).mean()
    df['DI_plus'] = di_plus
    df['DI_minus'] = di_minus

    # --- Support & Resistance (recent pivot levels) ---
    df['support'] = df['low'].rolling(window=20).min()
    df['resistance'] = df['high'].rolling(window=20).max()

    # --- Trend Direction ---
    df['trend_slope'] = df['SMA_20'].diff(5)  # direction of 20-period SMA over 5 periods

    # --- Volume Trend ---
    df['vol_sma_20'] = df['volume'].rolling(window=20).mean()
    df['vol_ratio'] = df['volume'] / df['vol_sma_20']

    # --- Fibonacci Retracements (based on recent swing) ---
    recent_high = df['high'].rolling(window=60).max().iloc[-1]
    recent_low = df['low'].rolling(window=60).min().iloc[-1]
    diff = recent_high - recent_low
    df.attrs['fib_levels'] = {
        'high': recent_high,
        'low': recent_low,
        '0.236': recent_high - 0.236 * diff,
        '0.382': recent_high - 0.382 * diff,
        '0.500': recent_high - 0.500 * diff,
        '0.618': recent_high - 0.618 * diff,
    }

    return df


def get_trend_summary(df):
    """Produce a plain-English trend summary from indicators"""
    latest = df.iloc[-1]
    summary = {}

    # Trend direction
    if latest['SMA_20'] > latest['SMA_50']:
        summary['trend'] = 'Uptrend'
    else:
        summary['trend'] = 'Downtrend'

    # Trend strength via ADX
    adx = latest['ADX']
    if adx < 20:
        summary['strength'] = 'Weak / Ranging'
    elif adx < 40:
        summary['strength'] = 'Moderate'
    else:
        summary['strength'] = 'Strong'

    # Momentum
    summary['rsi'] = round(latest['RSI'], 1)
    summary['stoch_k'] = round(latest['Stoch_K'], 1)
    summary['macd_cross'] = 'Bullish' if latest['MACD'] > latest['MACD_Signal'] else 'Bearish'

    # Volatility
    summary['bb_pct'] = round(latest['BB_pct'] * 100, 1)
    summary['atr'] = round(latest['ATR'], 4)

    # Volume
    summary['vol_surge'] = latest['vol_ratio'] > 1.5

    # Support / Resistance proximity
    price = latest['close']
    support = latest['support']
    resistance = latest['resistance']
    summary['near_support'] = abs(price - support) / price < 0.02
    summary['near_resistance'] = abs(price - resistance) / price < 0.02

    return summary
