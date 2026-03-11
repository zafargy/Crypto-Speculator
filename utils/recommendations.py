import pandas as pd
import numpy as np
from utils.technical_analysis import get_trend_summary


def generate_recommendations(df, macro_sentiment=None):
    """
    Generate trading recommendations combining:
    - Technical indicators (RSI, MACD, Stochastic, Bollinger Bands, ADX, OBV, volume)
    - Trend analysis (SMA cross, ADX, trend slope)
    - Optional macro sentiment from external signals
    """

    latest = df.iloc[-1]
    prev = df.iloc[-2]
    trend = get_trend_summary(df)

    buy_score = 0
    sell_score = 0
    reasons = []

    # --- RSI ---
    rsi = latest['RSI']
    if rsi < 30:
        buy_score += 3
        reasons.append(f"RSI {rsi:.1f} — oversold, potential reversal up")
    elif rsi < 45:
        buy_score += 1
        reasons.append(f"RSI {rsi:.1f} — leaning oversold")
    elif rsi > 70:
        sell_score += 3
        reasons.append(f"RSI {rsi:.1f} — overbought, potential reversal down")
    elif rsi > 55:
        sell_score += 1
        reasons.append(f"RSI {rsi:.1f} — leaning overbought")

    # --- MACD Cross ---
    macd_cross_bullish = latest['MACD'] > latest['MACD_Signal'] and prev['MACD'] <= prev['MACD_Signal']
    macd_cross_bearish = latest['MACD'] < latest['MACD_Signal'] and prev['MACD'] >= prev['MACD_Signal']
    if macd_cross_bullish:
        buy_score += 3
        reasons.append("MACD bullish crossover — momentum shifting up")
    elif latest['MACD'] > latest['MACD_Signal']:
        buy_score += 1
        reasons.append("MACD above signal line — bullish momentum")
    elif macd_cross_bearish:
        sell_score += 3
        reasons.append("MACD bearish crossover — momentum shifting down")
    elif latest['MACD'] < latest['MACD_Signal']:
        sell_score += 1
        reasons.append("MACD below signal line — bearish momentum")

    # --- Moving Average Trend ---
    if latest['SMA_20'] > latest['SMA_50']:
        buy_score += 2
        reasons.append("20-SMA above 50-SMA — uptrend confirmed")
    else:
        sell_score += 2
        reasons.append("20-SMA below 50-SMA — downtrend confirmed")

    # --- ADX Trend Strength ---
    adx = latest['ADX']
    di_plus = latest['DI_plus']
    di_minus = latest['DI_minus']
    if adx > 25:
        if di_plus > di_minus:
            buy_score += 2
            reasons.append(f"ADX {adx:.1f} — strong uptrend in force")
        else:
            sell_score += 2
            reasons.append(f"ADX {adx:.1f} — strong downtrend in force")

    # --- Stochastic ---
    stoch_k = latest['Stoch_K']
    stoch_d = latest['Stoch_D']
    if stoch_k < 20 and stoch_k > stoch_d:
        buy_score += 2
        reasons.append(f"Stochastic {stoch_k:.1f} — oversold with bullish K/D cross")
    elif stoch_k > 80 and stoch_k < stoch_d:
        sell_score += 2
        reasons.append(f"Stochastic {stoch_k:.1f} — overbought with bearish K/D cross")

    # --- Bollinger Bands ---
    bb_pct = latest['BB_pct']
    if bb_pct < 0.05:
        buy_score += 2
        reasons.append("Price near lower Bollinger Band — potential bounce")
    elif bb_pct > 0.95:
        sell_score += 2
        reasons.append("Price near upper Bollinger Band — potential pullback")

    # --- OBV Trend ---
    obv_recent = df['OBV'].iloc[-5:]
    obv_slope = np.polyfit(range(len(obv_recent)), obv_recent, 1)[0]
    if obv_slope > 0:
        buy_score += 1
        reasons.append("OBV rising — buying pressure increasing")
    else:
        sell_score += 1
        reasons.append("OBV falling — selling pressure increasing")

    # --- Volume Surge ---
    if latest['vol_ratio'] > 1.5:
        if latest['close'] > prev['close']:
            buy_score += 1
            reasons.append("High volume on up move — bullish conviction")
        else:
            sell_score += 1
            reasons.append("High volume on down move — bearish conviction")

    # --- Support / Resistance ---
    if trend['near_support']:
        buy_score += 1
        reasons.append("Price near key support level")
    if trend['near_resistance']:
        sell_score += 1
        reasons.append("Price near key resistance level")

    # --- Macro Sentiment ---
    macro_boost = 0
    macro_reasons = []
    if macro_sentiment:
        news_score = macro_sentiment.get('news_score', 0)
        polymarket_score = macro_sentiment.get('polymarket_score', 0)

        if news_score > 0.1:
            buy_score += 2
            macro_reasons.append(f"Macro news sentiment positive ({news_score:+.2f})")
        elif news_score < -0.1:
            sell_score += 2
            macro_reasons.append(f"Macro news sentiment negative ({news_score:+.2f})")

        if polymarket_score > 60:
            buy_score += 2
            macro_reasons.append(f"Polymarket {polymarket_score:.0f}% bullish on crypto")
        elif polymarket_score < 40:
            sell_score += 2
            macro_reasons.append(f"Polymarket {polymarket_score:.0f}% — bearish expectation")

        reasons.extend(macro_reasons)

    # --- Final Signal ---
    total = buy_score + sell_score
    if total == 0:
        signal = "HOLD"
        confidence = 50
    else:
        if buy_score > sell_score:
            signal = "BUY"
            confidence = 50 + int(50 * (buy_score - sell_score) / max(total, 1))
        elif sell_score > buy_score:
            signal = "SELL"
            confidence = 50 + int(50 * (sell_score - buy_score) / max(total, 1))
        else:
            signal = "HOLD"
            confidence = 50

    confidence = min(confidence, 95)

    return {
        "signal": signal,
        "confidence": confidence,
        "reasoning": reasons,
        "buy_score": buy_score,
        "sell_score": sell_score,
        "trend_summary": trend
    }
