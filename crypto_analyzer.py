import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from datetime import datetime, timedelta
import pandas as pd
import numpy as np
from utils.data_fetcher import get_crypto_data, get_available_coins
from utils.technical_analysis import calculate_indicators, get_trend_summary
from utils.recommendations import generate_recommendations
from utils.macro_signals import get_macro_sentiment
import os
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

st.set_page_config(
    page_title="Crypto Analysis Tool",
    page_icon="📈",
    layout="wide"
)


def render_signal_badge(signal):
    color = {'BUY': '#1a9e4a', 'SELL': '#c0392b', 'HOLD': '#d68910'}.get(signal, '#888')
    return f"<span style='background:{color};color:white;padding:4px 14px;border-radius:20px;font-weight:bold;font-size:1.1em'>{signal}</span>"


def main():
    st.title("💹 Cryptocurrency Analysis Tool")
    st.markdown("Technical analysis + macro signals to support trading decisions.")

    api_key = os.getenv('CRYPTOCOMPARE_API_KEY')
    if not api_key:
        st.error("⚠️ CryptoCompare API key is missing. Add it as a secret to use this tool.")
        st.stop()

    # --- Sidebar ---
    st.sidebar.header("Settings")
    available_coins = get_available_coins()
    selected_crypto = st.sidebar.selectbox("Cryptocurrency", available_coins, key='crypto_selector')
    timeframe = st.sidebar.selectbox("Timeframe", ["24h", "7d", "30d", "90d"], key='timeframe_selector')
    show_macro = st.sidebar.checkbox("Include macro & sentiment signals", value=True)

    timeframe_days = {"24h": 1, "7d": 7, "30d": 30, "90d": 90}
    days = timeframe_days[timeframe]

    with st.spinner(f'Fetching {selected_crypto} data...'):
        df = get_crypto_data(selected_crypto, days)

    if df is None or df.empty:
        st.error(f"No data available for {selected_crypto}")
        return

    df = calculate_indicators(df)

    # --- Macro signals ---
    macro_sentiment = None
    if show_macro:
        with st.spinner("Fetching macro news & Polymarket signals..."):
            macro_sentiment = get_macro_sentiment(selected_crypto)

    # --- Recommendations ---
    poly_score = macro_sentiment.get('polymarket_score') if macro_sentiment else None
    recs = generate_recommendations(df, macro_sentiment)

    # =====================
    # TOP METRICS
    # =====================
    st.subheader(f"{selected_crypto} / USD — Overview")
    price = df['close'].iloc[-1]
    price_change = ((df['close'].iloc[-1] - df['close'].iloc[-2]) / df['close'].iloc[-2] * 100)
    trend = recs['trend_summary']

    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("Current Price", f"${price:,.4f}" if price < 1 else f"${price:,.2f}",
                f"{price_change:+.2f}%")
    col2.metric("24h Volume", f"${df['volume'].iloc[-1]:,.0f}")
    col3.metric("RSI", f"{trend['rsi']}", help="<30 oversold, >70 overbought")
    col4.metric("ADX (Trend Strength)", f"{df['ADX'].iloc[-1]:.1f}", help=">25 = trending, >40 = strong")
    col5.metric("BB Position", f"{trend['bb_pct']:.1f}%", help="0% = lower band, 100% = upper band")

    # =====================
    # RECOMMENDATION PANEL
    # =====================
    st.header("Recommendation")
    signal = recs['signal']
    confidence = recs['confidence']
    buy_score = recs['buy_score']
    sell_score = recs['sell_score']

    rc1, rc2 = st.columns([1, 2])
    with rc1:
        st.markdown(render_signal_badge(signal), unsafe_allow_html=True)
        st.markdown(f"**Confidence:** {confidence}%")
        st.progress(confidence / 100)
        st.markdown(f"**Trend:** {trend['trend']} — {trend['strength']}")
        st.markdown(f"**Momentum:** MACD {trend['macd_cross']}")

    with rc2:
        st.markdown("**Signal drivers:**")
        for r in recs['reasoning']:
            icon = "🟢" if any(w in r.lower() for w in ['bullish', 'buy', 'oversold', 'rising', 'support', 'positive']) else \
                   "🔴" if any(w in r.lower() for w in ['bearish', 'sell', 'overbought', 'falling', 'resistance', 'negative']) else "🟡"
            st.markdown(f"{icon} {r}")

    # =====================
    # MAIN PRICE CHART
    # =====================
    st.header("Price Chart & Technical Indicators")

    fib = df.attrs.get('fib_levels', {})

    fig = make_subplots(
        rows=4, cols=1,
        shared_xaxes=True,
        vertical_spacing=0.04,
        row_heights=[0.5, 0.18, 0.18, 0.14],
        subplot_titles=("Price + Bollinger Bands + SMAs", "MACD", "RSI & Stochastic", "Volume + OBV")
    )

    # --- Candlestick ---
    fig.add_trace(go.Candlestick(
        x=df.index, open=df['open'], high=df['high'],
        low=df['low'], close=df['close'], name='Price',
        increasing_line_color='#2ecc71', decreasing_line_color='#e74c3c'
    ), row=1, col=1)

    # Bollinger Bands
    fig.add_trace(go.Scatter(x=df.index, y=df['BB_upper'], name='BB Upper',
                             line=dict(color='rgba(100,149,237,0.5)', dash='dash'), showlegend=True), row=1, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=df['BB_lower'], name='BB Lower',
                             line=dict(color='rgba(100,149,237,0.5)', dash='dash'),
                             fill='tonexty', fillcolor='rgba(100,149,237,0.07)', showlegend=True), row=1, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=df['BB_middle'], name='BB Mid',
                             line=dict(color='rgba(100,149,237,0.4)', width=1), showlegend=False), row=1, col=1)

    # SMAs
    fig.add_trace(go.Scatter(x=df.index, y=df['SMA_20'], name='SMA 20',
                             line=dict(color='#f39c12', width=1.5)), row=1, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=df['SMA_50'], name='SMA 50',
                             line=dict(color='#9b59b6', width=1.5)), row=1, col=1)

    # Fibonacci levels
    if fib:
        for level, val in fib.items():
            if level in ('high', 'low'):
                continue
            fig.add_hline(y=val, line_dash='dot', line_color='rgba(255,215,0,0.5)',
                          annotation_text=f"Fib {level}", annotation_position="right",
                          row=1, col=1)

    # Support / Resistance
    fig.add_trace(go.Scatter(x=df.index, y=df['support'], name='Support',
                             line=dict(color='rgba(46,204,113,0.4)', dash='dot', width=1)), row=1, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=df['resistance'], name='Resistance',
                             line=dict(color='rgba(231,76,60,0.4)', dash='dot', width=1)), row=1, col=1)

    # --- MACD ---
    colors_hist = ['#2ecc71' if v >= 0 else '#e74c3c' for v in df['MACD_Hist']]
    fig.add_trace(go.Bar(x=df.index, y=df['MACD_Hist'], name='MACD Hist',
                         marker_color=colors_hist, showlegend=False), row=2, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=df['MACD'], name='MACD',
                             line=dict(color='#3498db', width=1.5)), row=2, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=df['MACD_Signal'], name='Signal',
                             line=dict(color='#e67e22', width=1.5)), row=2, col=1)

    # --- RSI + Stochastic ---
    fig.add_trace(go.Scatter(x=df.index, y=df['RSI'], name='RSI',
                             line=dict(color='#1abc9c', width=1.5)), row=3, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=df['Stoch_K'], name='Stoch %K',
                             line=dict(color='#e74c3c', width=1.2, dash='dot')), row=3, col=1)
    fig.add_hline(y=70, line_dash='dash', line_color='rgba(231,76,60,0.5)', row=3, col=1)
    fig.add_hline(y=30, line_dash='dash', line_color='rgba(46,204,113,0.5)', row=3, col=1)
    fig.add_hline(y=80, line_dash='dot', line_color='rgba(231,76,60,0.3)', row=3, col=1)
    fig.add_hline(y=20, line_dash='dot', line_color='rgba(46,204,113,0.3)', row=3, col=1)

    # --- Volume + OBV ---
    vol_colors = ['#2ecc71' if c >= o else '#e74c3c'
                  for c, o in zip(df['close'], df['open'])]
    fig.add_trace(go.Bar(x=df.index, y=df['volume'], name='Volume',
                         marker_color=vol_colors, showlegend=False), row=4, col=1)

    fig.update_layout(
        height=900,
        template="plotly_dark",
        showlegend=True,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="right", x=1),
        xaxis_rangeslider_visible=False,
        margin=dict(l=40, r=40, t=50, b=20),
    )
    fig.update_yaxes(title_text="Price (USD)", row=1, col=1)
    fig.update_yaxes(title_text="MACD", row=2, col=1)
    fig.update_yaxes(title_text="RSI / Stoch", row=3, col=1)
    fig.update_yaxes(title_text="Volume", row=4, col=1)

    st.plotly_chart(fig, use_container_width=True)

    # =====================
    # TREND ANALYSIS SUMMARY
    # =====================
    st.header("Trend & Pattern Analysis")
    ta1, ta2, ta3 = st.columns(3)

    with ta1:
        st.subheader("Trend")
        st.markdown(f"**Direction:** {trend['trend']}")
        st.markdown(f"**Strength (ADX):** {df['ADX'].iloc[-1]:.1f} — {trend['strength']}")
        sma20 = df['SMA_20'].iloc[-1]
        sma50 = df['SMA_50'].iloc[-1]
        st.markdown(f"**SMA 20:** ${sma20:,.4f}" if sma20 < 1 else f"**SMA 20:** ${sma20:,.2f}")
        st.markdown(f"**SMA 50:** ${sma50:,.4f}" if sma50 < 1 else f"**SMA 50:** ${sma50:,.2f}")

    with ta2:
        st.subheader("Momentum")
        st.markdown(f"**RSI:** {trend['rsi']}")
        st.markdown(f"**Stochastic %K:** {trend['stoch_k']}")
        st.markdown(f"**MACD Cross:** {trend['macd_cross']}")
        st.markdown(f"**Volume Surge:** {'Yes ⚡' if trend['vol_surge'] else 'No'}")

    with ta3:
        st.subheader("Volatility & Levels")
        st.markdown(f"**ATR:** {trend['atr']}")
        st.markdown(f"**BB Width:** {df['BB_width'].iloc[-1]:.4f}")
        st.markdown(f"**BB Position:** {trend['bb_pct']:.1f}% (0=low, 100=high)")
        st.markdown(f"**Near Support:** {'Yes 🟢' if trend['near_support'] else 'No'}")
        st.markdown(f"**Near Resistance:** {'Yes 🔴' if trend['near_resistance'] else 'No'}")

    # Fibonacci table
    if fib:
        st.subheader("Fibonacci Retracement Levels (60-period swing)")
        fib_data = {
            'Level': ['High (0%)', 'Fib 23.6%', 'Fib 38.2%', 'Fib 50.0%', 'Fib 61.8%', 'Low (100%)'],
            'Price': [
                fib['high'], fib['0.236'], fib['0.382'],
                fib['0.500'], fib['0.618'], fib['low']
            ]
        }
        fib_df = pd.DataFrame(fib_data)
        fib_df['Price'] = fib_df['Price'].apply(lambda x: f"${x:,.4f}" if x < 1 else f"${x:,.2f}")
        fib_df['Distance from Price'] = [
            f"{(v - price) / price * 100:+.2f}%"
            if isinstance(v, float) else ''
            for v in [fib['high'], fib['0.236'], fib['0.382'], fib['0.500'], fib['0.618'], fib['low']]
        ]
        st.dataframe(fib_df, use_container_width=True, hide_index=True)

    # =====================
    # MACRO & SENTIMENT
    # =====================
    if show_macro and macro_sentiment:
        st.header("Macro & Sentiment Signals")

        news_articles = macro_sentiment.get('news_articles', [])
        poly_markets = macro_sentiment.get('poly_markets', [])
        news_score = macro_sentiment.get('news_score', 0)
        polymarket_score = macro_sentiment.get('polymarket_score')

        ms1, ms2 = st.columns(2)

        with ms1:
            st.subheader("📰 News Sentiment")
            if news_articles:
                sentiment_label = "Positive 🟢" if news_score > 0.1 else ("Negative 🔴" if news_score < -0.1 else "Neutral 🟡")
                st.markdown(f"**Overall sentiment:** {sentiment_label} (score: {news_score:+.3f})")
                st.markdown(f"**Articles analysed:** {len(news_articles)}")
                for art in news_articles[:8]:
                    label_color = '🟢' if art['sentiment'] > 0.1 else ('🔴' if art['sentiment'] < -0.1 else '🟡')
                    st.markdown(f"{label_color} [{art['title']}]({art['url']})  \n"
                                f"<small>_{art['source']}_ · {art['published']}</small>",
                                unsafe_allow_html=True)
            else:
                st.info("No news articles found for this coin.")

        with ms2:
            st.subheader("🎲 Polymarket Prediction Markets")
            if poly_markets:
                if polymarket_score is not None:
                    bar_color = '#2ecc71' if polymarket_score > 55 else ('#e74c3c' if polymarket_score < 45 else '#f39c12')
                    st.markdown(f"**Avg bullish probability:** {polymarket_score:.1f}%")
                    st.progress(polymarket_score / 100)

                for mkt in poly_markets:
                    prob = mkt.get('prob_yes')
                    prob_str = f"{prob:.1f}% YES" if prob is not None else "N/A"
                    st.markdown(f"**[{mkt['question']}]({mkt['url']})**  \n"
                                f"Probability: `{prob_str}` · Expires: {mkt['end_date']}",
                                unsafe_allow_html=True)
                    st.markdown("---")
            else:
                st.info("No active Polymarket markets found for this coin.")


if __name__ == "__main__":
    main()
