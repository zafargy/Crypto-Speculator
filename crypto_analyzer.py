import streamlit as st
import plotly.graph_objects as go
from datetime import datetime, timedelta
import pandas as pd
from utils.data_fetcher import get_crypto_data, get_available_coins
from utils.technical_analysis import calculate_indicators
from utils.recommendations import generate_recommendations
import os
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Page configuration
st.set_page_config(
    page_title="Crypto Analysis Tool",
    page_icon="📈",
    layout="wide"
)

def main():
    # Title and description
    st.title("💹 Cryptocurrency Analysis Tool")
    st.markdown("""
    This tool analyzes cryptocurrency performance and provides trading recommendations based on technical indicators.
    """)

    try:
        # Check for API key
        api_key = os.getenv('CRYPTOCOMPARE_API_KEY')
        if not api_key:
            logger.error("CryptoCompare API key is missing")
            st.error("⚠️ CryptoCompare API key is missing!")
            st.warning("Please provide your CryptoCompare API key to use this application.")
            st.info("If you don't have an API key, you can get one for free at https://www.cryptocompare.com/cryptopian/signup")
            st.stop()
            return

        # Log API key status (without exposing the key)
        logger.info("API Key verification successful")

        # Sidebar
        st.sidebar.header("Settings")

        try:
            # Get available cryptocurrencies
            logger.info("Fetching available cryptocurrencies")
            available_coins = get_available_coins()

            # Sidebar controls
            selected_crypto = st.sidebar.selectbox(
                "Select Cryptocurrency",
                available_coins,
                key='crypto_selector'
            )

            timeframe = st.sidebar.selectbox(
                "Select Timeframe",
                ["24h", "7d", "30d", "90d"],
                key='timeframe_selector'
            )

            # Convert timeframe to days
            timeframe_days = {
                "24h": 1,
                "7d": 7,
                "30d": 30,
                "90d": 90
            }

            # Add a loading spinner while fetching data
            with st.spinner(f'Fetching {selected_crypto} data...'):
                logger.info(f"Fetching data for {selected_crypto} over {timeframe}")
                # Fetch data
                df = get_crypto_data(selected_crypto, timeframe_days[timeframe])

                if df is None or df.empty:
                    st.error(f"No data available for {selected_crypto}")
                    return

                # Calculate technical indicators
                df = calculate_indicators(df)

                # Create main price chart
                fig = go.Figure()

                fig.add_trace(go.Candlestick(
                    x=df.index,
                    open=df['open'],
                    high=df['high'],
                    low=df['low'],
                    close=df['close'],
                    name='Price'
                ))

                fig.update_layout(
                    title=f"{selected_crypto} Price Chart",
                    yaxis_title="Price (USD)",
                    xaxis_title="Date",
                    template="plotly_dark",
                    height=600
                )

                st.plotly_chart(fig, use_container_width=True)

                # Display metrics in columns
                col1, col2, col3, col4 = st.columns(4)

                with col1:
                    price_change = ((df['close'].iloc[-1] - df['close'].iloc[-2]) / df['close'].iloc[-2] * 100)
                    st.metric(
                        "Current Price",
                        f"${df['close'].iloc[-1]:.2f}",
                        f"{price_change:.2f}%",
                        delta_color="normal" if price_change >= 0 else "inverse"
                    )

                with col2:
                    st.metric(
                        "24h Volume",
                        f"${df['volume'].iloc[-1]:,.0f}"
                    )

                with col3:
                    st.metric(
                        "RSI",
                        f"{df['RSI'].iloc[-1]:.2f}"
                    )

                with col4:
                    st.metric(
                        "MACD",
                        f"{df['MACD'].iloc[-1]:.2f}"
                    )

                # Generate and display recommendations
                recommendations = generate_recommendations(df)

                st.header("Trading Recommendations")

                # Style the recommendation based on the signal
                signal_colors = {
                    "BUY": "success",
                    "SELL": "danger",
                    "HOLD": "warning"
                }

                st.markdown(f"""
                <div style='padding: 20px; border-radius: 5px; background-color: {'green' if recommendations['signal'] == 'BUY' else 'red' if recommendations['signal'] == 'SELL' else 'orange'}; opacity: 0.7;'>
                    <h3 style='color: white; margin: 0;'>Signal: {recommendations['signal']}</h3>
                    <p style='color: white; margin: 10px 0;'>Confidence: {recommendations['confidence']}%</p>
                    <p style='color: white; margin: 0;'>Reasoning: {recommendations['reasoning']}</p>
                </div>
                """, unsafe_allow_html=True)

                # Technical Analysis Charts
                st.header("Technical Indicators")

                # RSI Chart
                fig_rsi = go.Figure()
                fig_rsi.add_trace(go.Scatter(x=df.index, y=df['RSI'], name='RSI'))
                fig_rsi.add_hline(y=70, line_dash="dash", line_color="red")
                fig_rsi.add_hline(y=30, line_dash="dash", line_color="green")
                fig_rsi.update_layout(
                    title="Relative Strength Index (RSI)",
                    height=300,
                    yaxis_title="RSI",
                    template="plotly_dark"
                )
                st.plotly_chart(fig_rsi, use_container_width=True)

                # MACD Chart
                fig_macd = go.Figure()
                fig_macd.add_trace(go.Scatter(x=df.index, y=df['MACD'], name='MACD'))
                fig_macd.add_trace(go.Scatter(x=df.index, y=df['MACD_Signal'], name='Signal Line'))
                fig_macd.update_layout(
                    title="MACD",
                    height=300,
                    yaxis_title="MACD",
                    template="plotly_dark"
                )
                st.plotly_chart(fig_macd, use_container_width=True)

        except ValueError as e:
            logger.error(f"Value error: {str(e)}")
            st.error("⚠️ Error:")
            st.error(str(e))
            st.warning("Please check your input values and try again.")
        except Exception as e:
            logger.error(f"Application error: {str(e)}")
            st.error("⚠️ An error occurred!")
            st.error(str(e))
            st.warning("Please check your settings and try again. If the problem persists, contact support.")

    except Exception as e:
        logger.error(f"Critical error: {str(e)}")
        st.error("⚠️ A critical error occurred!")
        st.error(str(e))
        st.warning("The application encountered a critical error. Please try again later.")

if __name__ == "__main__":
    main()