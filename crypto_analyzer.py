import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd
import numpy as np
from datetime import datetime
import os
import logging

from utils.data_fetcher import get_crypto_data, get_daily_data, get_available_coins
from utils.technical_analysis import calculate_indicators, get_trend_summary
from utils.recommendations import generate_recommendations
from utils.macro_signals import get_macro_sentiment
from utils.cycle_analysis import (
    get_cycle_position, analyze_drawdown_probability,
    analyze_risk_reward, get_long_term_support_levels, HALVINGS
)
from utils.fear_greed import get_fear_greed

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

st.set_page_config(page_title="Crypto Long-Term Analyzer", page_icon="📈", layout="wide")


def color_signal(signal):
    return {'BUY': '#1a9e4a', 'SELL': '#c0392b', 'HOLD': '#d68910'}.get(signal, '#888')


def verdict_box(text, color, sub=None):
    sub_html = f"<p style='margin:8px 0 0;font-size:0.9em;opacity:0.9'>{sub}</p>" if sub else ""
    st.markdown(
        f"<div style='background:{color};padding:18px 22px;border-radius:10px;margin-bottom:12px'>"
        f"<b style='font-size:1.05em;color:white'>{text}</b>{sub_html}</div>",
        unsafe_allow_html=True
    )


def main():
    api_key = os.getenv('CRYPTOCOMPARE_API_KEY')
    if not api_key:
        st.error("⚠️ CryptoCompare API key missing. Please add it as a secret.")
        st.stop()

    # ─── Sidebar ───────────────────────────────────────────────────────────
    st.sidebar.header("Your Strategy")
    selected_crypto = st.sidebar.selectbox("Coin", get_available_coins(), key='coin')

    st.sidebar.markdown("**Entry / Exit Targets**")
    target_buy = st.sidebar.number_input("Target buy price ($)", value=50000, step=1000,
                                         help="Price you'd want to buy at if it dips")
    target_sell = st.sidebar.number_input("Target sell price ($)", value=200000, step=5000,
                                          help="Your 3-year price target")
    hold_years = st.sidebar.slider("Planned hold (years)", 1, 5, 3)

    st.sidebar.markdown("---")
    show_macro = st.sidebar.checkbox("Load news & Polymarket signals", value=True)

    # ─── Data loading ──────────────────────────────────────────────────────
    with st.spinner(f"Loading {selected_crypto} data..."):
        df_daily = get_daily_data(selected_crypto, days=365)
        df_recent = get_crypto_data(selected_crypto, 90)  # 90-day hourly for technical charts

    if df_daily is None or df_daily.empty:
        st.error("No data available.")
        return

    df_recent = calculate_indicators(df_recent) if df_recent is not None and not df_recent.empty else None

    current_price = df_daily['close'].iloc[-1]
    support_levels = get_long_term_support_levels(df_daily)
    cycle = get_cycle_position()
    dip_analysis = analyze_drawdown_probability(current_price, target_buy)
    rr = analyze_risk_reward(current_price, target_buy, target_sell)

    macro_sentiment = None
    if show_macro:
        with st.spinner("Fetching macro signals..."):
            macro_sentiment = get_macro_sentiment(selected_crypto)

    fear_greed = get_fear_greed(30)

    # ─── Short-term technical recommendation (context only) ─────────────────
    short_term_recs = None
    if df_recent is not None:
        short_term_recs = generate_recommendations(df_recent, macro_sentiment)

    # ═══════════════════════════════════════════════════════════════════════
    st.title(f"📈 {selected_crypto} Long-Term Investment Analysis")
    st.markdown(
        f"**Your question:** Should I buy **{selected_crypto}** now at **${current_price:,.0f}**, "
        f"or wait for **${target_buy:,}** and hold {hold_years} years to sell at **${target_sell:,}**?"
    )

    tab1, tab2, tab3, tab4 = st.tabs([
        "🎯 Investor Verdict",
        "📅 Cycle & History",
        "📊 Technical Charts",
        "🌍 Macro & Sentiment"
    ])

    # ═══════════════════════════════════════════════════════════════════════
    with tab1:
        st.header("Buy Now vs. Wait for the Dip")

        # ── Key numbers ──
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Current Price", f"${current_price:,.0f}")
        c2.metric("Drop needed to reach target", f"{rr['pct_drop_to_target']:.1f}%")
        c3.metric("Gain buying now → $200k", f"{rr['gain_if_buy_now_pct']:.0f}%")
        c4.metric("Gain buying at dip → $200k", f"{rr['gain_if_dip_and_buy_pct']:.0f}%")

        st.markdown("---")

        # ── Scenario analysis ──
        col_a, col_b = st.columns(2)

        with col_a:
            st.subheader("🟢 Scenario A: Buy Now")
            st.markdown(f"**Entry:** ${current_price:,.0f}")
            st.markdown(f"**Target sell:** ${target_sell:,}")
            st.markdown(f"**Potential gain:** {rr['gain_if_buy_now_pct']:.0f}%")
            invest = st.number_input("Investment amount ($)", value=10000, step=1000, key='inv')
            gain_now = invest * rr['gain_if_buy_now_pct'] / 100
            st.markdown(f"**Projected P&L on ${invest:,}:** +${gain_now:,.0f}")
            st.markdown("**Risk:** Price drops to your dip target after buying — you're "
                        f"down {abs(rr['pct_drop_to_target']):.0f}% on paper before recovery.")

        with col_b:
            st.subheader("⏳ Scenario B: Wait for ${:,}".format(target_buy))
            st.markdown(f"**Entry:** ${target_buy:,}")
            st.markdown(f"**Target sell:** ${target_sell:,}")
            st.markdown(f"**Potential gain:** {rr['gain_if_dip_and_buy_pct']:.0f}%")
            gain_dip = invest * rr['gain_if_dip_and_buy_pct'] / 100
            st.markdown(f"**Projected P&L on ${invest:,}:** +${gain_dip:,.0f}")
            st.markdown(f"**Risk:** {rr['prob_no_dip_pct']}% chance the dip never comes and "
                        f"{selected_crypto} runs past your sell target without you.")

        st.markdown("---")

        # ── Historical drawdown probability ──
        st.subheader(f"How likely is a drop to ${target_buy:,}?")
        prob = dip_analysis['probability_estimate']
        pct_drop = dip_analysis['pct_drop_needed']

        col_p1, col_p2 = st.columns([1, 2])
        with col_p1:
            color = '#2ecc71' if prob < 35 else ('#e67e22' if prob < 60 else '#e74c3c')
            st.markdown(
                f"<div style='background:{color};padding:20px;border-radius:10px;text-align:center'>"
                f"<div style='font-size:2.5em;font-weight:bold;color:white'>{prob}%</div>"
                f"<div style='color:white;opacity:0.9'>Historical probability</div>"
                f"<div style='color:white;opacity:0.8;font-size:0.85em'>of a {pct_drop:.0f}% drawdown</div>"
                f"</div>",
                unsafe_allow_html=True
            )
        with col_p2:
            st.markdown(f"""
Based on **{dip_analysis['historical_corrections_count']} historical BTC corrections**:
- **{dip_analysis['corrections_this_deep']}** reached a drawdown of {pct_drop:.0f}% or deeper
- A drop to ${target_buy:,} requires **{pct_drop:.1f}% from current price**
- In previous bull markets, intra-trend corrections ranged from -29% to -56%
- Bear markets (post-peak) averaged **-85% from ATH**
            """)

        st.markdown("---")

        # ── Cycle position context ──
        st.subheader("Where are we in the Bitcoin cycle?")
        cp1, cp2, cp3 = st.columns(3)

        cp1.metric("Days since Apr 2024 halving", f"{cycle['days_since_halving']}")
        hist_peak_label = f"{cycle['days_to_avg_historical_peak']:+d} days" if cycle['past_avg_peak'] else f"{cycle['days_to_avg_historical_peak']} days away"
        cp2.metric("Avg historical cycle peak", f"~{cycle['avg_peak_days_post_halving']} days post-halving",
                   f"{'Past avg peak' if cycle['past_avg_peak'] else hist_peak_label}")
        cp3.metric("Next halving (est.)", "~Mar 2028",
                   f"{cycle['days_to_next_halving']} days away")

        if cycle['past_avg_peak']:
            verdict_box(
                "⚠️ We are past the average historical cycle peak (530 days post-halving).",
                "#c0392b",
                sub="This doesn't guarantee a top — cycle 4 may run longer — but historically this is the zone "
                    "where corrections can be sharp. A dip toward your target becomes more plausible."
            )
        else:
            verdict_box(
                "📈 We are still within the typical pre-peak window of the halving cycle.",
                "#1a9e4a",
                sub=f"Historically, BTC peaks ~530 days post-halving. Waiting risks missing the continuation move."
            )

        st.markdown("---")

        # ── Overall verdict ──
        st.subheader("💡 Analysis Summary")

        ev_buy = rr['ev_buy_now']
        ev_wait = rr['ev_wait']

        if prob < 30 and not cycle['past_avg_peak']:
            verdict_color = '#1a9e4a'
            verdict_text = "Lean: Consider buying now (or DCA in)"
            verdict_sub = (
                f"The dip to ${target_buy:,} is statistically unlikely given cycle timing. "
                f"If you wait and it doesn't come, you risk missing a {rr['gain_if_buy_now_pct']:.0f}% gain. "
                f"Dollar-cost averaging now reduces timing risk."
            )
        elif prob > 55 or cycle['past_avg_peak']:
            verdict_color = '#e67e22'
            verdict_text = "Lean: Consider waiting / phased entry"
            verdict_sub = (
                f"We're past the average cycle peak window and a correction toward ${target_buy:,} is plausible. "
                f"A staged buy (e.g. 25% now, 75% if we approach your target) balances FOMO vs dip risk."
            )
        else:
            verdict_color = '#8e44ad'
            verdict_text = "Balanced: Split your entry"
            verdict_sub = (
                f"Neither scenario has a clear edge. A common approach: buy 50% now at ${current_price:,.0f} "
                f"and set a limit order for the other 50% at ${target_buy:,}. "
                f"This way you profit in both scenarios."
            )

        verdict_box(verdict_text, verdict_color, sub=verdict_sub)

        st.markdown(f"""
| | Buy Now | Wait for ${target_buy:,} |
|---|---|---|
| Entry price | ${current_price:,.0f} | ${target_buy:,} |
| Potential gain to ${target_sell:,} | {rr['gain_if_buy_now_pct']:.0f}% | {rr['gain_if_dip_and_buy_pct']:.0f}% |
| Probability of reaching entry | ~100% | ~{prob}% |
| Risk if wrong | Paper loss if dip occurs | Miss the move entirely |
| Expected value (simplified) | {ev_buy:.0f}% | {ev_wait:.0f}% |
        """)

        st.caption(
            "⚠️ This is an analytical framework, not financial advice. "
            "Probability estimates are based on historical BTC cycle patterns and may not reflect future outcomes."
        )

    # ═══════════════════════════════════════════════════════════════════════
    with tab2:
        st.header("Bitcoin Halving Cycles & Historical Context")

        # ── Long-term price chart with halvings ──
        fig_lt = go.Figure()

        fig_lt.add_trace(go.Scatter(
            x=df_daily.index, y=df_daily['close'],
            name='BTC Price', line=dict(color='#f39c12', width=2),
            fill='tozeroy', fillcolor='rgba(243,156,18,0.07)'
        ))

        # Long-term MAs
        if len(df_daily) >= 200:
            df_daily['MA200'] = df_daily['close'].rolling(200).mean()
            fig_lt.add_trace(go.Scatter(x=df_daily.index, y=df_daily['MA200'],
                                        name='200-Day MA', line=dict(color='#3498db', width=2)))
        if len(df_daily) >= 50:
            df_daily['MA50'] = df_daily['close'].rolling(50).mean()
            fig_lt.add_trace(go.Scatter(x=df_daily.index, y=df_daily['MA50'],
                                        name='50-Day MA', line=dict(color='#9b59b6', width=1.5)))

        # Target levels
        fig_lt.add_hline(y=target_buy, line_dash='dash', line_color='#2ecc71',
                         annotation_text=f"Your buy target ${target_buy:,}", annotation_position="right")
        fig_lt.add_hline(y=target_sell, line_dash='dash', line_color='#e74c3c',
                         annotation_text=f"Your sell target ${target_sell:,}", annotation_position="right")
        fig_lt.add_hline(y=current_price, line_dash='dot', line_color='rgba(255,255,255,0.4)',
                         annotation_text=f"Now ${current_price:,.0f}", annotation_position="right")

        # Halving markers
        for h in HALVINGS:
            if h['date'] >= df_daily.index[0]:
                fig_lt.add_vline(x=h['date'], line_dash='dot', line_color='rgba(255,215,0,0.6)',
                                 annotation_text=f"Halving #{h['cycle']}", annotation_position="top")

        fig_lt.update_layout(
            title=f"{selected_crypto} Long-Term Price (Daily) with Halvings",
            height=550, template="plotly_dark",
            yaxis_title="Price (USD)", yaxis_type="log",
            xaxis_title="Date",
        )
        st.plotly_chart(fig_lt, use_container_width=True)
        st.caption("Log scale used to show percentage moves clearly across multiple cycles.")

        # ── Support levels ──
        st.subheader("Key Long-Term Price Levels")
        lvl_cols = st.columns(4)
        levels_display = {
            '200-Day MA': support_levels.get('200d_ma') or support_levels.get('200w_ma'),
            '50-Day MA': support_levels.get('50w_ma'),
            'ATH in Data': support_levels.get('ath_in_data'),
            'Draw from ATH': f"{support_levels.get('drawdown_from_ath', 0):.1f}%",
        }
        for i, (label, val) in enumerate(levels_display.items()):
            with lvl_cols[i]:
                if isinstance(val, float):
                    st.metric(label, f"${val:,.0f}")
                elif val:
                    st.metric(label, str(val))

        # ── Drawdown from ATH chart ──
        if len(df_daily) > 10:
            rolling_max = df_daily['close'].cummax()
            drawdown = (df_daily['close'] - rolling_max) / rolling_max * 100

            fig_dd = go.Figure()
            fig_dd.add_trace(go.Scatter(
                x=df_daily.index, y=drawdown,
                fill='tozeroy', fillcolor='rgba(231,76,60,0.3)',
                line=dict(color='#e74c3c'), name='Drawdown from ATH'
            ))
            pct_drop = rr['pct_drop_to_target']
            fig_dd.add_hline(y=pct_drop, line_dash='dash', line_color='#2ecc71',
                             annotation_text=f"Drop to ${target_buy:,} ({pct_drop:.0f}%)")
            fig_dd.update_layout(
                title="Drawdown from All-Time High (%)",
                height=350, template="plotly_dark",
                yaxis_title="% from ATH", xaxis_title="Date"
            )
            for h in HALVINGS:
                if h['date'] >= df_daily.index[0]:
                    fig_dd.add_vline(x=h['date'], line_dash='dot', line_color='rgba(255,215,0,0.5)')

            st.plotly_chart(fig_dd, use_container_width=True)

        # ── Cycle timing table ──
        st.subheader("Historical Halving Cycle Timing")
        cycle_data = pd.DataFrame([
            {'Halving': 'Nov 2012', 'Cycle Peak': '~Apr 2013 + Nov 2013', 'Days to Peak': '~371', 'Peak Price': '$1,163', 'Bear Low': '$152'},
            {'Halving': 'Jul 2016', 'Cycle Peak': '~Dec 2017', 'Days to Peak': '~526', 'Peak Price': '$19,891', 'Bear Low': '$3,122'},
            {'Halving': 'May 2020', 'Cycle Peak': '~Nov 2021', 'Days to Peak': '~546', 'Peak Price': '$68,789', 'Bear Low': '$15,476'},
            {'Halving': 'Apr 2024', 'Cycle Peak': 'TBD', 'Days to Peak': f'~{cycle["days_since_halving"]} so far', 'Peak Price': 'TBD', 'Bear Low': 'TBD'},
        ])
        st.dataframe(cycle_data, use_container_width=True, hide_index=True)
        st.markdown(f"*We are currently **{cycle['days_since_halving']} days** post the April 2024 halving. "
                    f"The historical average peak is ~530 days post-halving.*")

    # ═══════════════════════════════════════════════════════════════════════
    with tab3:
        st.header("90-Day Technical Chart (Short-Term Context)")
        if df_recent is None:
            st.warning("Could not load recent data.")
        else:
            trend = short_term_recs['trend_summary'] if short_term_recs else {}
            t1, t2, t3, t4 = st.columns(4)
            t1.metric("RSI", f"{trend.get('rsi', 'N/A')}", help="<30 oversold, >70 overbought")
            t2.metric("MACD", trend.get('macd_cross', 'N/A'))
            t3.metric("Trend", trend.get('trend', 'N/A'))
            t4.metric("ADX Strength", trend.get('strength', 'N/A'))

            if short_term_recs:
                sig = short_term_recs['signal']
                sig_color = color_signal(sig)
                st.markdown(
                    f"**Short-term signal:** "
                    f"<span style='background:{sig_color};color:white;padding:3px 12px;border-radius:12px;font-weight:bold'>{sig}</span> "
                    f"({short_term_recs['confidence']}% confidence) — "
                    f"*note: short-term signals matter less for a 3-year hold*",
                    unsafe_allow_html=True
                )

            fib = df_recent.attrs.get('fib_levels', {})

            fig = make_subplots(rows=3, cols=1, shared_xaxes=True,
                                vertical_spacing=0.04, row_heights=[0.55, 0.25, 0.2],
                                subplot_titles=("Price + BBands + SMAs", "MACD", "RSI + Stochastic"))

            fig.add_trace(go.Candlestick(x=df_recent.index, open=df_recent['open'],
                high=df_recent['high'], low=df_recent['low'], close=df_recent['close'],
                name='Price', increasing_line_color='#2ecc71', decreasing_line_color='#e74c3c'), row=1, col=1)

            fig.add_trace(go.Scatter(x=df_recent.index, y=df_recent['BB_upper'], name='BB Upper',
                line=dict(color='rgba(100,149,237,0.5)', dash='dash')), row=1, col=1)
            fig.add_trace(go.Scatter(x=df_recent.index, y=df_recent['BB_lower'], name='BB Lower',
                line=dict(color='rgba(100,149,237,0.5)', dash='dash'),
                fill='tonexty', fillcolor='rgba(100,149,237,0.07)'), row=1, col=1)
            fig.add_trace(go.Scatter(x=df_recent.index, y=df_recent['SMA_20'], name='SMA 20',
                line=dict(color='#f39c12', width=1.5)), row=1, col=1)
            fig.add_trace(go.Scatter(x=df_recent.index, y=df_recent['SMA_50'], name='SMA 50',
                line=dict(color='#9b59b6', width=1.5)), row=1, col=1)

            if fib:
                for level, val in fib.items():
                    if level in ('high', 'low'):
                        continue
                    fig.add_hline(y=val, line_dash='dot', line_color='rgba(255,215,0,0.4)',
                                  annotation_text=f"Fib {level}", row=1, col=1)

            hist_colors = ['#2ecc71' if v >= 0 else '#e74c3c' for v in df_recent['MACD_Hist']]
            fig.add_trace(go.Bar(x=df_recent.index, y=df_recent['MACD_Hist'],
                marker_color=hist_colors, showlegend=False), row=2, col=1)
            fig.add_trace(go.Scatter(x=df_recent.index, y=df_recent['MACD'], name='MACD',
                line=dict(color='#3498db', width=1.5)), row=2, col=1)
            fig.add_trace(go.Scatter(x=df_recent.index, y=df_recent['MACD_Signal'], name='Signal',
                line=dict(color='#e67e22', width=1.5)), row=2, col=1)

            fig.add_trace(go.Scatter(x=df_recent.index, y=df_recent['RSI'], name='RSI',
                line=dict(color='#1abc9c', width=1.5)), row=3, col=1)
            fig.add_trace(go.Scatter(x=df_recent.index, y=df_recent['Stoch_K'], name='Stoch %K',
                line=dict(color='#e74c3c', width=1.2, dash='dot')), row=3, col=1)
            fig.add_hline(y=70, line_dash='dash', line_color='rgba(231,76,60,0.5)', row=3, col=1)
            fig.add_hline(y=30, line_dash='dash', line_color='rgba(46,204,113,0.5)', row=3, col=1)

            fig.update_layout(height=750, template="plotly_dark",
                              xaxis_rangeslider_visible=False,
                              legend=dict(orientation="h", y=1.02, x=1, xanchor="right"))
            st.plotly_chart(fig, use_container_width=True)

    # ═══════════════════════════════════════════════════════════════════════
    with tab4:
        st.header("Macro & Sentiment Signals")

        # Fear & Greed
        fg_col, news_col = st.columns([1, 2])
        with fg_col:
            st.subheader("😨 Fear & Greed Index")
            if fear_greed:
                val = fear_greed['value']
                label = fear_greed['label']
                fg_color = ('#e74c3c' if val < 25 else '#e67e22' if val < 45
                            else '#f1c40f' if val < 55 else '#2ecc71' if val < 75 else '#1a9e4a')
                st.markdown(
                    f"<div style='background:{fg_color};padding:20px;border-radius:10px;text-align:center;margin-bottom:12px'>"
                    f"<div style='font-size:2.8em;font-weight:bold;color:white'>{val}</div>"
                    f"<div style='color:white;font-size:1.1em'>{label}</div>"
                    f"</div>", unsafe_allow_html=True
                )
                st.markdown("*Extreme Fear = historically good long-term buying zones.*")
                st.markdown("*Extreme Greed = caution, peaks often form here.*")

                # Mini chart
                fg_hist = fear_greed.get('history', [])
                if fg_hist:
                    fg_df = pd.DataFrame(fg_hist)
                    fig_fg = go.Figure(go.Scatter(
                        x=fg_df['date'], y=fg_df['value'],
                        fill='tozeroy', fillcolor='rgba(241,196,15,0.2)',
                        line=dict(color='#f1c40f')
                    ))
                    fig_fg.add_hline(y=25, line_dash='dot', line_color='#e74c3c', annotation_text='Extreme Fear')
                    fig_fg.add_hline(y=75, line_dash='dot', line_color='#2ecc71', annotation_text='Extreme Greed')
                    fig_fg.update_layout(height=200, template='plotly_dark',
                                        margin=dict(l=10, r=10, t=10, b=10),
                                        showlegend=False, yaxis=dict(range=[0, 100]))
                    st.plotly_chart(fig_fg, use_container_width=True)
            else:
                st.info("Fear & Greed data unavailable.")

        with news_col:
            st.subheader("📰 Macro News Sentiment")
            if macro_sentiment:
                articles = macro_sentiment.get('news_articles', [])
                news_score = macro_sentiment.get('news_score', 0)
                if articles:
                    label = "Positive 🟢" if news_score > 0.1 else ("Negative 🔴" if news_score < -0.1 else "Neutral 🟡")
                    st.markdown(f"**Aggregate sentiment:** {label} ({news_score:+.3f}) across {len(articles)} articles")
                    for a in articles[:8]:
                        icon = '🟢' if a['sentiment'] > 0.1 else ('🔴' if a['sentiment'] < -0.1 else '🟡')
                        st.markdown(
                            f"{icon} [{a['title']}]({a['url']})  \n"
                            f"<small>_{a['source']}_ · {a['published']}</small>",
                            unsafe_allow_html=True
                        )
                else:
                    st.info("No news found.")
            else:
                st.info("Enable macro signals in the sidebar.")

        st.markdown("---")

        # Polymarket
        st.subheader("🎲 Polymarket — Prediction Markets")
        if macro_sentiment:
            poly_markets = macro_sentiment.get('poly_markets', [])
            poly_score = macro_sentiment.get('polymarket_score')
            if poly_markets:
                if poly_score is not None:
                    st.markdown(f"**Average YES probability across {len(poly_markets)} markets:** {poly_score:.1f}%")
                    st.progress(poly_score / 100)
                for mkt in poly_markets:
                    prob = mkt.get('prob_yes')
                    prob_str = f"{prob:.1f}% YES" if prob is not None else "N/A"
                    prob_color = '#2ecc71' if (prob or 0) > 55 else ('#e74c3c' if (prob or 0) < 45 else '#f39c12')
                    st.markdown(
                        f"**[{mkt['question']}]({mkt['url']})**  \n"
                        f"<span style='background:{prob_color};color:white;padding:2px 8px;border-radius:8px;font-size:0.85em'>{prob_str}</span> "
                        f"· Expires: {mkt['end_date']}",
                        unsafe_allow_html=True
                    )
                    st.markdown("---")
            else:
                st.info(f"No active Polymarket markets found for {selected_crypto}.")
        else:
            st.info("Enable macro signals in the sidebar.")


if __name__ == "__main__":
    main()
