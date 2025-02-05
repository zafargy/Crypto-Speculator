def generate_recommendations(df):
    """Generate trading recommendations based on technical indicators"""
    
    # Get latest values
    current_rsi = df['RSI'].iloc[-1]
    current_macd = df['MACD'].iloc[-1]
    current_signal = df['MACD_Signal'].iloc[-1]
    current_price = df['close'].iloc[-1]
    sma_20 = df['SMA_20'].iloc[-1]
    sma_50 = df['SMA_50'].iloc[-1]
    
    # Initialize variables
    signal = "HOLD"
    confidence = 50
    reasons = []
    
    # RSI Analysis
    if current_rsi > 70:
        signal = "SELL"
        confidence += 20
        reasons.append("RSI indicates overbought conditions")
    elif current_rsi < 30:
        signal = "BUY"
        confidence += 20
        reasons.append("RSI indicates oversold conditions")
    
    # MACD Analysis
    if current_macd > current_signal:
        if signal == "HOLD":
            signal = "BUY"
        confidence += 15
        reasons.append("MACD is above signal line")
    elif current_macd < current_signal:
        if signal == "HOLD":
            signal = "SELL"
        confidence += 15
        reasons.append("MACD is below signal line")
    
    # Moving Average Analysis
    if sma_20 > sma_50:
        if signal == "BUY":
            confidence += 15
            reasons.append("Short-term MA above long-term MA indicates upward trend")
    else:
        if signal == "SELL":
            confidence += 15
            reasons.append("Short-term MA below long-term MA indicates downward trend")
    
    # Cap confidence at 100%
    confidence = min(confidence, 100)
    
    return {
        "signal": signal,
        "confidence": confidence,
        "reasoning": " | ".join(reasons) if reasons else "No strong signals detected"
    }
