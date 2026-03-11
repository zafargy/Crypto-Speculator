import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd
import numpy as np
from datetime import datetime
import os, logging

from utils.data_fetcher import get_crypto_data, get_daily_data, get_available_coins
from utils.technical_analysis import calculate_indicators, get_trend_summary
from utils.recommendations import generate_recommendations
from utils.macro_signals import get_macro_sentiment
from utils.cycle_analysis import (
    get_cycle_position, compute_downside_scenarios,
    get_long_term_support_levels, HALVINGS
)
from utils.fear_greed import get_fear_greed

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

st.set_page_config(page_title="Crypto Analyzer", page_icon="📈", layout="wide")

# ── Compact dark UI (Harvey / Monaco style) ──────────────────────────────────
st.markdown("""
<style>
  /* Global font reduction */
  html, body, [class*="css"] { font-size: 12px !important; }
  .main .block-container { padding: 0.8rem 1.4rem 1rem; max-width: 100%; }

  /* Sidebar */
  [data-testid="stSidebar"] { width: 200px !important; min-width: 200px !important; }
  [data-testid="stSidebar"] .block-container { padding: 0.8rem 0.8rem; }
  [data-testid="stSidebar"] label { font-size: 11px !important; }

  /* Headings */
  h1 { font-size: 1.05rem !important; font-weight: 700 !important; margin: 0 0 4px !important; letter-spacing: -0.01em; }
  h2 { font-size: 0.78rem !important; font-weight: 700 !important; text-transform: uppercase; letter-spacing: 0.08em; color: #8a8f98 !important; margin: 14px 0 6px !important; }
  h3 { font-size: 0.75rem !important; font-weight: 600 !important; margin: 8px 0 4px !important; }

  /* Metrics */
  [data-testid="metric-container"] { background: rgba(255,255,255,0.03); border: 1px solid rgba(255,255,255,0.07); border-radius: 6px; padding: 8px 12px !important; }
  [data-testid="stMetricValue"] { font-size: 1.15rem !important; font-weight: 600 !important; font-variant-numeric: tabular-nums; }
  [data-testid="stMetricLabel"] { font-size: 0.65rem !important; text-transform: uppercase; letter-spacing: 0.07em; color: #8a8f98 !important; }
  [data-testid="stMetricDelta"] { font-size: 0.7rem !important; }

  /* Tabs */
  .stTabs [data-baseweb="tab-list"] { gap: 2px; border-bottom: 1px solid rgba(255,255,255,0.08); }
  .stTabs [data-baseweb="tab"] { font-size: 0.72rem !important; font-weight: 600; text-transform: uppercase; letter-spacing: 0.06em; padding: 6px 14px !important; color: #8a8f98; }
  .stTabs [aria-selected="true"] { color: #fff !important; border-bottom: 2px solid #fff !important; }

  /* Dataframe */
  [data-testid="stDataFrame"] { font-size: 11px !important; }
  [data-testid="stDataFrame"] th { font-size: 10px !important; text-transform: uppercase; letter-spacing: 0.05em; color: #8a8f98 !important; }

  /* Divider */
  hr { border-color: rgba(255,255,255,0.07) !important; margin: 8px 0 !important; }

  /* Buttons */
  .stButton > button { font-size: 0.7rem !important; padding: 4px 12px !important; border-radius: 4px; }

  /* Selectbox / inputs */
  .stSelectbox label, .stNumberInput label, .stSlider label { font-size: 0.68rem !important; text-transform: uppercase; letter-spacing: 0.06em; }
  .stSelectbox > div > div { font-size: 0.78rem !important; }

  /* Expander */
  .streamlit-expanderHeader { font-size: 0.72rem !important; font-weight: 600; text-transform: uppercase; letter-spacing: 0.06em; }

  /* Caption */
  .stMarkdown small, .stCaption { font-size: 0.65rem !important; color: #8a8f98 !important; }

  /* Progress bar */
  .stProgress > div > div { height: 3px !important; border-radius: 2px; }
</style>
""", unsafe_allow_html=True)


# ── Card helpers ──────────────────────────────────────────────────────────────
def card(content_html, bg="rgba(255,255,255,0.03)", border="rgba(255,255,255,0.08)"):
    st.markdown(
        f"<div style='background:{bg};border:1px solid {border};border-radius:7px;"
        f"padding:12px 16px;margin-bottom:8px;line-height:1.5'>{content_html}</div>",
        unsafe_allow_html=True
    )

def signal_pill(text, color):
    return (f"<span style='background:{color};color:#fff;padding:2px 9px;"
            f"border-radius:10px;font-size:0.7rem;font-weight:700;letter-spacing:0.04em'>{text}</span>")

def prob_bar_html(prob, color):
    return (f"<div style='background:rgba(255,255,255,0.07);border-radius:3px;height:3px;margin-top:3px'>"
            f"<div style='background:{color};width:{prob}%;height:3px;border-radius:3px'></div></div>")

def label_val(label, val, muted=False):
    val_style = "color:#8a8f98" if muted else "color:#e8eaed;font-weight:500"
    return (f"<span style='font-size:0.63rem;text-transform:uppercase;letter-spacing:0.06em;"
            f"color:#8a8f98'>{label}</span>&nbsp;&nbsp;"
            f"<span style='font-size:0.82rem;font-variant-numeric:tabular-nums;{val_style}'>{val}</span>")

def row_divider():
    st.markdown("<hr>", unsafe_allow_html=True)


# ── Cached data fetchers ──────────────────────────────────────────────────────
@st.cache_data(ttl=300, show_spinner=False)
def fetch_all_data(symbol):
    df_daily = get_daily_data(symbol, days=365)
    df_recent = get_crypto_data(symbol, 90)
    fg = get_fear_greed(30)
    macro = get_macro_sentiment(symbol)
    return df_daily, df_recent, fg, macro


def main():
    api_key = os.getenv('CRYPTOCOMPARE_API_KEY')
    if not api_key:
        st.error("CryptoCompare API key missing.")
        st.stop()

    # ── Sidebar ──────────────────────────────────────────────────────────────
    with st.sidebar:
        st.markdown("**CRYPTO ANALYZER**")
        st.markdown("<hr>", unsafe_allow_html=True)
        coin = st.selectbox("Coin", get_available_coins(), label_visibility="collapsed")

        if st.button("↻  Refresh", use_container_width=True):
            fetch_all_data.clear()
            st.rerun()

        st.markdown("<br>", unsafe_allow_html=True)
        st.markdown("<span style='font-size:0.65rem;color:#8a8f98'>Data cached 5 min · CryptoCompare</span>",
                    unsafe_allow_html=True)

    # ── Load data ─────────────────────────────────────────────────────────────
    with st.spinner("Loading…"):
        df_daily, df_recent, fear_greed, macro_sentiment = fetch_all_data(coin)

    if df_daily is None or df_daily.empty:
        st.error("No data returned. Try refreshing.")
        return

    if df_recent is not None and not df_recent.empty:
        df_recent = calculate_indicators(df_recent)

    current_price = df_daily['close'].iloc[-1]
    prev_price = df_daily['close'].iloc[-2]
    price_chg = (current_price - prev_price) / prev_price * 100
    ath = df_daily['close'].max()
    dd_from_ath = (current_price - ath) / ath * 100

    cycle = get_cycle_position()
    support_levels = get_long_term_support_levels(df_daily)
    downside_scenarios = compute_downside_scenarios(current_price, df_daily, df_recent)
    recs = generate_recommendations(df_recent, macro_sentiment) if df_recent is not None else None
    trend = recs['trend_summary'] if recs else {}

    updated = datetime.now().strftime("%H:%M:%S")
    chg_color = "#2ecc71" if price_chg >= 0 else "#e74c3c"
    sig_color = {"BUY": "#1a9e4a", "SELL": "#c0392b", "HOLD": "#d68910"}.get(
        recs['signal'] if recs else "HOLD", "#888")

    # ── Header bar ───────────────────────────────────────────────────────────
    h1, h2, h3, h4, h5, h6, h7 = st.columns([2, 1.3, 1.3, 1.3, 1.3, 1.3, 1.3])
    with h1:
        st.markdown(
            f"<div style='padding:8px 0'>"
            f"<span style='font-size:1.1rem;font-weight:700'>{coin} / USD</span>&nbsp;&nbsp;"
            f"<span style='font-size:1.05rem;font-weight:600;font-variant-numeric:tabular-nums'>${current_price:,.0f}</span>&nbsp;"
            f"<span style='font-size:0.78rem;color:{chg_color}'>{price_chg:+.2f}% 24h</span>"
            f"</div>",
            unsafe_allow_html=True
        )
    with h2:
        st.metric("RSI", f"{trend.get('rsi', '—')}")
    with h3:
        st.metric("MACD", trend.get('macd_cross', '—'))
    with h4:
        st.metric("ADX", f"{df_recent['ADX'].iloc[-1]:.0f}" if df_recent is not None else "—",
                  help="Trend strength: >25 trending, >40 strong")
    with h5:
        fg_val = fear_greed['value'] if fear_greed else None
        fg_label = fear_greed['label'] if fear_greed else "—"
        st.metric("Fear & Greed", f"{fg_val}" if fg_val else "—", fg_label)
    with h6:
        st.metric("DD from ATH", f"{dd_from_ath:.1f}%")
    with h7:
        st.metric("Cycle Day", f"{cycle['days_since_halving']}",
                  f"of ~730 (halving cycle)")

    row_divider()

    # ── Tabs ─────────────────────────────────────────────────────────────────
    tab_overview, tab_cycle, tab_tech, tab_macro = st.tabs([
        "OVERVIEW", "CYCLE ANALYSIS", "TECHNICAL CHARTS", "MACRO & SENTIMENT"
    ])

    # ════════════════════════════════════════════════════════════════════════
    with tab_overview:
        left, right = st.columns([1.7, 1])

        with left:
            # ── Price chart (daily, 1 year) ───────────────────────────────
            fig = go.Figure()

            if len(df_daily) >= 200:
                df_daily['MA200'] = df_daily['close'].rolling(200).mean()
                fig.add_trace(go.Scatter(x=df_daily.index, y=df_daily['MA200'],
                    name='200D MA', line=dict(color='#3498db', width=1.2)))
            if len(df_daily) >= 50:
                df_daily['MA50'] = df_daily['close'].rolling(50).mean()
                fig.add_trace(go.Scatter(x=df_daily.index, y=df_daily['MA50'],
                    name='50D MA', line=dict(color='#9b59b6', width=1.2)))

            fig.add_trace(go.Scatter(
                x=df_daily.index, y=df_daily['close'],
                name='Price', line=dict(color='#f5a623', width=1.8),
                fill='tozeroy', fillcolor='rgba(245,166,35,0.06)'
            ))

            # Mark halvings
            for h in HALVINGS:
                if h['date'] >= df_daily.index[0]:
                    fig.add_vline(x=h['date'], line_dash='dot',
                                  line_color='rgba(255,255,255,0.2)', line_width=1)

            # Downside target lines
            type_colors_rgba = {
                'support': 'rgba(52,152,219,0.5)',
                'fibonacci': 'rgba(155,89,182,0.5)',
                'historical': 'rgba(231,76,60,0.5)'
            }
            for s in downside_scenarios[:5]:
                fig.add_hline(
                    y=s['price'],
                    line_dash='dot',
                    line_color=type_colors_rgba.get(s['type'], 'rgba(136,136,136,0.5)'),
                    line_width=1,
                    annotation_text=f"  {s['label']} {s['drop_pct']:.0f}%",
                    annotation_font_size=9,
                    annotation_position="right"
                )

            fig.update_layout(
                height=340, template="plotly_dark",
                margin=dict(l=10, r=90, t=10, b=20),
                showlegend=True,
                legend=dict(font_size=10, orientation="h", x=0, y=1.12),
                xaxis=dict(showgrid=False),
                yaxis=dict(showgrid=True, gridcolor='rgba(255,255,255,0.05)'),
                plot_bgcolor='rgba(0,0,0,0)',
                paper_bgcolor='rgba(0,0,0,0)',
            )
            st.plotly_chart(fig, use_container_width=True)

            # ── Drawdown chart ────────────────────────────────────────────
            rolling_max = df_daily['close'].cummax()
            dd = (df_daily['close'] - rolling_max) / rolling_max * 100

            fig_dd = go.Figure()
            fig_dd.add_trace(go.Scatter(
                x=df_daily.index, y=dd,
                fill='tozeroy', fillcolor='rgba(231,76,60,0.15)',
                line=dict(color='#e74c3c', width=1), name='DD from ATH'
            ))
            for s in downside_scenarios:
                if s['type'] == 'historical':
                    fig_dd.add_hline(y=s['drop_pct'], line_dash='dot',
                                     line_color='rgba(255,255,255,0.2)', line_width=1)

            fig_dd.update_layout(
                height=130, template="plotly_dark",
                margin=dict(l=10, r=90, t=5, b=15),
                showlegend=False,
                xaxis=dict(showgrid=False),
                yaxis=dict(showgrid=False, ticksuffix='%'),
                plot_bgcolor='rgba(0,0,0,0)',
                paper_bgcolor='rgba(0,0,0,0)',
            )
            st.plotly_chart(fig_dd, use_container_width=True)
            st.caption(f"Last updated {updated}  ·  {len(df_daily)} daily candles  ·  Log price view toggle in chart controls")

        with right:
            # ── Signal verdict ────────────────────────────────────────────
            if recs:
                sig = recs['signal']
                conf = recs['confidence']
                card(
                    f"<div style='display:flex;align-items:center;justify-content:space-between;margin-bottom:8px'>"
                    f"<span style='font-size:0.63rem;text-transform:uppercase;letter-spacing:0.08em;color:#8a8f98'>SIGNAL</span>"
                    f"{signal_pill(sig, sig_color)}</div>"
                    f"<div style='font-size:0.68rem;color:#8a8f98;margin-bottom:6px'>Confidence</div>"
                    f"<div style='font-size:1.1rem;font-weight:700;margin-bottom:4px'>{conf}%</div>"
                    f"{prob_bar_html(conf, sig_color)}"
                    f"<div style='font-size:0.68rem;color:#8a8f98;margin-top:10px'>"
                    f"Trend: {trend.get('trend','—')} &nbsp;·&nbsp; {trend.get('strength','—')}</div>"
                )

                # Signal reasons (compact)
                reasons_html = ""
                for r in recs['reasoning'][:6]:
                    dot = "🟢" if any(w in r.lower() for w in ['bullish','buy','oversold','rising','support','positive']) \
                          else "🔴" if any(w in r.lower() for w in ['bearish','sell','overbought','falling','resistance','negative']) \
                          else "⚪"
                    reasons_html += f"<div style='padding:3px 0;border-bottom:1px solid rgba(255,255,255,0.05);font-size:0.72rem'>{dot}&nbsp;{r}</div>"
                card(f"<div style='font-size:0.63rem;text-transform:uppercase;letter-spacing:0.08em;color:#8a8f98;margin-bottom:6px'>DRIVERS</div>{reasons_html}")

            # ── Cycle position ────────────────────────────────────────────
            phase_label = "⚠️ Past avg peak" if cycle['past_avg_peak'] else "📈 Pre-peak window"
            phase_color = "#e67e22" if cycle['past_avg_peak'] else "#1a9e4a"
            phase_span = f'<span style="color:{phase_color}">{phase_label}</span>'
            avg_peak_str = f'~{cycle["avg_peak_days_post_halving"]} days'
            days_str = str(cycle['days_since_halving'])
            card(
                f"<div style='font-size:0.63rem;text-transform:uppercase;letter-spacing:0.08em;color:#8a8f98;margin-bottom:8px'>HALVING CYCLE</div>"
                f"<div style='margin-bottom:6px'>{label_val('Phase', phase_span)}</div>"
                f"<div style='margin-bottom:4px'>{label_val('Days post-halving', days_str)}</div>"
                f"<div style='margin-bottom:4px'>{label_val('Avg hist. peak', avg_peak_str)}</div>"
                f"<div>{label_val('Next halving', '~Mar 2028')}</div>"
            )

        # ── Downside scenarios table (full width) ────────────────────────────
        st.markdown("## DOWNSIDE SCENARIOS")
        st.markdown(
            "<span style='font-size:0.68rem;color:#8a8f98'>Auto-derived from Fibonacci retracements, "
            "moving average support, and historical BTC correction distributions. "
            "Probability reflects cycle-adjusted historical frequency.</span>",
            unsafe_allow_html=True
        )

        type_colors_hex = {'support': '#3498db', 'fibonacci': '#9b59b6', 'historical': '#e74c3c'}
        type_labels = {'support': 'MA Support', 'fibonacci': 'Fibonacci', 'historical': 'Historical'}

        rows_html = ""
        for s in downside_scenarios:
            prob = s['prob']
            color = type_colors_hex.get(s['type'], '#888')
            bar = prob_bar_html(prob, color)
            tag = f"<span style='background:rgba(255,255,255,0.06);border:1px solid rgba(255,255,255,0.1);padding:1px 6px;border-radius:3px;font-size:0.63rem;color:#8a8f98'>{type_labels.get(s['type'],'')}</span>"
            rows_html += (
                f"<div style='display:grid;grid-template-columns:2fr 1fr 1fr 2fr 1fr;gap:0;"
                f"padding:7px 14px;border-bottom:1px solid rgba(255,255,255,0.05);align-items:center'>"
                f"<div style='font-size:0.78rem;font-weight:500'>{s['label']}</div>"
                f"<div style='font-size:0.78rem;font-variant-numeric:tabular-nums;color:#e8eaed'>${s['price']:,}</div>"
                f"<div style='font-size:0.78rem;color:#e74c3c;font-weight:600'>{s['drop_pct']:.1f}%</div>"
                f"<div style='padding-right:20px'>{bar}<span style='font-size:0.65rem;color:#8a8f98'>{prob}% historical probability</span></div>"
                f"<div>{tag}</div>"
                f"</div>"
            )

        st.markdown(
            f"<div style='background:rgba(255,255,255,0.02);border:1px solid rgba(255,255,255,0.08);"
            f"border-radius:7px;overflow:hidden'>"
            f"<div style='display:grid;grid-template-columns:2fr 1fr 1fr 2fr 1fr;gap:0;"
            f"padding:6px 14px;border-bottom:1px solid rgba(255,255,255,0.1);background:rgba(255,255,255,0.03)'>"
            f"<div style='font-size:0.63rem;text-transform:uppercase;letter-spacing:0.07em;color:#8a8f98'>Level</div>"
            f"<div style='font-size:0.63rem;text-transform:uppercase;letter-spacing:0.07em;color:#8a8f98'>Price</div>"
            f"<div style='font-size:0.63rem;text-transform:uppercase;letter-spacing:0.07em;color:#8a8f98'>Drop</div>"
            f"<div style='font-size:0.63rem;text-transform:uppercase;letter-spacing:0.07em;color:#8a8f98'>Probability</div>"
            f"<div style='font-size:0.63rem;text-transform:uppercase;letter-spacing:0.07em;color:#8a8f98'>Type</div>"
            f"</div>"
            f"{rows_html}</div>",
            unsafe_allow_html=True
        )
        st.caption("Not financial advice. Probabilities are statistical estimates from historical BTC data only.")

    # ════════════════════════════════════════════════════════════════════════
    with tab_cycle:
        st.markdown("## BITCOIN HALVING CYCLES")

        fig_cy = go.Figure()
        if len(df_daily) >= 200:
            fig_cy.add_trace(go.Scatter(x=df_daily.index, y=df_daily['MA200'],
                name='200D MA', line=dict(color='#3498db', width=1.5)))
        fig_cy.add_trace(go.Scatter(
            x=df_daily.index, y=df_daily['close'],
            name='Price', line=dict(color='#f5a623', width=1.8)
        ))

        for h in HALVINGS:
            if h['date'] >= df_daily.index[0]:
                fig_cy.add_vline(x=h['date'], line_dash='dot',
                                 line_color='rgba(255,215,0,0.5)', line_width=1,
                                 annotation_text=f"Halving #{h['cycle']}",
                                 annotation_font_size=9, annotation_font_color="#f5a623")

        fig_cy.update_layout(
            height=350, template="plotly_dark",
            margin=dict(l=10, r=20, t=10, b=20),
            yaxis_type="log", yaxis_title="Price (log)",
            xaxis=dict(showgrid=False),
            yaxis=dict(gridcolor='rgba(255,255,255,0.05)'),
            plot_bgcolor='rgba(0,0,0,0)', paper_bgcolor='rgba(0,0,0,0)',
            legend=dict(font_size=10, orientation="h", x=0, y=1.1)
        )
        st.plotly_chart(fig_cy, use_container_width=True)

        cy1, cy2 = st.columns(2)
        with cy1:
            st.markdown("## HISTORICAL CYCLES")
            hist_df = pd.DataFrame([
                {'Halving': 'Nov 2012', 'Peak (days)': 371, 'Peak Price': '$1,163', 'Bear Low': '$152', 'Bear DD': '−87%'},
                {'Halving': 'Jul 2016', 'Peak (days)': 526, 'Peak Price': '$19,891', 'Bear Low': '$3,122', 'Bear DD': '−84%'},
                {'Halving': 'May 2020', 'Peak (days)': 546, 'Peak Price': '$68,789', 'Bear Low': '$15,476', 'Bear DD': '−77%'},
                {'Halving': 'Apr 2024', 'Peak (days)': '?', 'Peak Price': 'TBD', 'Bear Low': 'TBD', 'Bear DD': 'TBD'},
            ])
            st.dataframe(hist_df, use_container_width=True, hide_index=True)
            st.caption(f"Now: {cycle['days_since_halving']} days post-halving. Avg peak: ~530 days.")

        with cy2:
            st.markdown("## KEY LEVELS")
            lvls = [
                ('200-Day MA', support_levels.get('200d_ma')),
                ('50-Day MA', support_levels.get('50w_ma')),
                ('ATH in Data', support_levels.get('ath_in_data')),
            ]
            lvl_html = ""
            for lbl, val in lvls:
                if val:
                    dist = (val - current_price) / current_price * 100
                    dist_color = "#2ecc71" if dist > 0 else "#e74c3c"
                    lvl_html += (
                        f"<div style='display:flex;justify-content:space-between;padding:6px 0;"
                        f"border-bottom:1px solid rgba(255,255,255,0.05)'>"
                        f"<span style='font-size:0.75rem;color:#8a8f98'>{lbl}</span>"
                        f"<span style='font-size:0.75rem;font-weight:600'>${val:,.0f} "
                        f"<span style='color:{dist_color};font-size:0.68rem'>{dist:+.1f}%</span></span>"
                        f"</div>"
                    )
            card(lvl_html or "Insufficient data")

    # ════════════════════════════════════════════════════════════════════════
    with tab_tech:
        if df_recent is None:
            st.warning("Recent data unavailable.")
        else:
            trend = recs['trend_summary'] if recs else {}
            tc = st.columns(6)
            labels_vals = [
                ("RSI", f"{trend.get('rsi','—')}"),
                ("Stoch %K", f"{trend.get('stoch_k','—')}"),
                ("MACD", trend.get('macd_cross', '—')),
                ("BB Pos.", f"{trend.get('bb_pct','—')}%"),
                ("Vol Surge", "Yes" if trend.get('vol_surge') else "No"),
                ("ADX", f"{df_recent['ADX'].iloc[-1]:.0f}"),
            ]
            for i, (lbl, val) in enumerate(labels_vals):
                tc[i].metric(lbl, val)

            fib = df_recent.attrs.get('fib_levels', {})
            fig2 = make_subplots(rows=3, cols=1, shared_xaxes=True,
                                 vertical_spacing=0.03, row_heights=[0.55, 0.25, 0.2],
                                 subplot_titles=("Price · BB · SMA", "MACD", "RSI · Stochastic"))

            fig2.add_trace(go.Candlestick(x=df_recent.index, open=df_recent['open'],
                high=df_recent['high'], low=df_recent['low'], close=df_recent['close'],
                name='Price', increasing_line_color='#2ecc71', decreasing_line_color='#e74c3c'), row=1, col=1)
            fig2.add_trace(go.Scatter(x=df_recent.index, y=df_recent['BB_upper'],
                line=dict(color='rgba(100,149,237,0.45)', dash='dash', width=1), showlegend=False), row=1, col=1)
            fig2.add_trace(go.Scatter(x=df_recent.index, y=df_recent['BB_lower'],
                line=dict(color='rgba(100,149,237,0.45)', dash='dash', width=1),
                fill='tonexty', fillcolor='rgba(100,149,237,0.05)', showlegend=False), row=1, col=1)
            fig2.add_trace(go.Scatter(x=df_recent.index, y=df_recent['SMA_20'],
                line=dict(color='#f39c12', width=1.2), name='SMA20'), row=1, col=1)
            fig2.add_trace(go.Scatter(x=df_recent.index, y=df_recent['SMA_50'],
                line=dict(color='#9b59b6', width=1.2), name='SMA50'), row=1, col=1)

            if fib:
                for lvl, val in fib.items():
                    if lvl in ('high', 'low'):
                        continue
                    fig2.add_hline(y=val, line_dash='dot', line_color='rgba(255,215,0,0.3)',
                                   annotation_text=f"Fib {lvl}", annotation_font_size=8, row=1, col=1)

            hc = ['#2ecc71' if v >= 0 else '#e74c3c' for v in df_recent['MACD_Hist']]
            fig2.add_trace(go.Bar(x=df_recent.index, y=df_recent['MACD_Hist'],
                marker_color=hc, showlegend=False), row=2, col=1)
            fig2.add_trace(go.Scatter(x=df_recent.index, y=df_recent['MACD'],
                line=dict(color='#3498db', width=1.2), name='MACD'), row=2, col=1)
            fig2.add_trace(go.Scatter(x=df_recent.index, y=df_recent['MACD_Signal'],
                line=dict(color='#e67e22', width=1.2), name='Signal'), row=2, col=1)

            fig2.add_trace(go.Scatter(x=df_recent.index, y=df_recent['RSI'],
                line=dict(color='#1abc9c', width=1.2), name='RSI'), row=3, col=1)
            fig2.add_trace(go.Scatter(x=df_recent.index, y=df_recent['Stoch_K'],
                line=dict(color='#e74c3c', width=1, dash='dot'), name='Stoch K'), row=3, col=1)
            for lvl in [30, 70]:
                fig2.add_hline(y=lvl, line_dash='dash', line_color='rgba(255,255,255,0.15)',
                               line_width=1, row=3, col=1)

            fig2.update_layout(
                height=680, template="plotly_dark",
                margin=dict(l=10, r=10, t=30, b=10),
                xaxis_rangeslider_visible=False,
                plot_bgcolor='rgba(0,0,0,0)', paper_bgcolor='rgba(0,0,0,0)',
                legend=dict(font_size=9, orientation="h", x=0, y=1.04),
                font=dict(size=10),
            )
            st.plotly_chart(fig2, use_container_width=True)

    # ════════════════════════════════════════════════════════════════════════
    with tab_macro:
        fg_col, news_col, poly_col = st.columns([0.8, 1.5, 1.5])

        with fg_col:
            st.markdown("## FEAR & GREED")
            if fear_greed:
                val = fear_greed['value']
                label = fear_greed['label']
                fg_color = ('#e74c3c' if val < 25 else '#e67e22' if val < 45
                            else '#f1c40f' if val < 55 else '#2ecc71' if val < 75 else '#1a9e4a')
                card(
                    f"<div style='text-align:center;padding:6px 0'>"
                    f"<div style='font-size:2.2rem;font-weight:700;color:{fg_color};font-variant-numeric:tabular-nums'>{val}</div>"
                    f"<div style='font-size:0.72rem;color:#8a8f98;margin-top:2px'>{label}</div>"
                    f"</div>"
                    f"{prob_bar_html(val, fg_color)}"
                    f"<div style='display:flex;justify-content:space-between;margin-top:6px'>"
                    f"<span style='font-size:0.62rem;color:#e74c3c'>Extreme Fear</span>"
                    f"<span style='font-size:0.62rem;color:#2ecc71'>Extreme Greed</span>"
                    f"</div>"
                )
                fg_hist = fear_greed.get('history', [])
                if fg_hist:
                    fg_df = pd.DataFrame(fg_hist[-14:])
                    fig_fg = go.Figure(go.Bar(
                        x=fg_df['date'], y=fg_df['value'],
                        marker_color=[
                            '#e74c3c' if v < 25 else '#e67e22' if v < 45
                            else '#f1c40f' if v < 55 else '#2ecc71'
                            for v in fg_df['value']
                        ]
                    ))
                    fig_fg.update_layout(
                        height=120, template='plotly_dark',
                        margin=dict(l=0, r=0, t=0, b=0), showlegend=False,
                        xaxis=dict(showticklabels=False, showgrid=False),
                        yaxis=dict(range=[0, 100], showgrid=False, showticklabels=False),
                        plot_bgcolor='rgba(0,0,0,0)', paper_bgcolor='rgba(0,0,0,0)',
                    )
                    st.plotly_chart(fig_fg, use_container_width=True)
            else:
                st.info("Unavailable")

        with news_col:
            st.markdown("## NEWS SENTIMENT")
            if macro_sentiment:
                articles = macro_sentiment.get('news_articles', [])
                news_score = macro_sentiment.get('news_score', 0)
                if articles:
                    score_color = '#2ecc71' if news_score > 0.1 else ('#e74c3c' if news_score < -0.1 else '#8a8f98')
                    score_label = 'Positive' if news_score > 0.1 else ('Negative' if news_score < -0.1 else 'Neutral')
                    st.markdown(
                        f"<div style='margin-bottom:8px'>{signal_pill(score_label, score_color)}"
                        f"&nbsp;<span style='font-size:0.68rem;color:#8a8f98'>{news_score:+.3f} avg across {len(articles)} articles</span></div>",
                        unsafe_allow_html=True
                    )
                    news_html = ""
                    for a in articles[:8]:
                        dot_color = '#2ecc71' if a['sentiment'] > 0.1 else ('#e74c3c' if a['sentiment'] < -0.1 else '#8a8f98')
                        news_html += (
                            f"<div style='padding:5px 0;border-bottom:1px solid rgba(255,255,255,0.05)'>"
                            f"<span style='display:inline-block;width:6px;height:6px;border-radius:50%;"
                            f"background:{dot_color};margin-right:6px;vertical-align:middle'></span>"
                            f"<a href='{a['url']}' target='_blank' style='color:#e8eaed;font-size:0.75rem;text-decoration:none'>{a['title']}</a>"
                            f"<div style='margin-left:12px;font-size:0.62rem;color:#8a8f98'>{a['source']} · {a['published']}</div>"
                            f"</div>"
                        )
                    card(news_html)
                else:
                    st.info("No articles found.")

        with poly_col:
            st.markdown("## POLYMARKET")
            if macro_sentiment:
                poly_markets = macro_sentiment.get('poly_markets', [])
                poly_score = macro_sentiment.get('polymarket_score')
                if poly_markets:
                    if poly_score is not None:
                        ps_color = '#2ecc71' if poly_score > 55 else ('#e74c3c' if poly_score < 45 else '#f39c12')
                        st.markdown(
                            f"<div style='margin-bottom:8px'>{signal_pill(f'{poly_score:.0f}% avg YES', ps_color)}"
                            f"&nbsp;<span style='font-size:0.68rem;color:#8a8f98'>across {len(poly_markets)} markets</span></div>",
                            unsafe_allow_html=True
                        )
                    for mkt in poly_markets:
                        prob = mkt.get('prob_yes')
                        prob_str = f"{prob:.0f}%" if prob is not None else "—"
                        p_color = '#2ecc71' if (prob or 0) > 55 else ('#e74c3c' if (prob or 0) < 45 else '#f39c12')
                        card(
                            f"<div style='display:flex;justify-content:space-between;align-items:flex-start'>"
                            f"<a href='{mkt['url']}' target='_blank' style='color:#e8eaed;font-size:0.73rem;text-decoration:none;flex:1;margin-right:10px'>{mkt['question']}</a>"
                            f"<span style='font-size:1rem;font-weight:700;color:{p_color};white-space:nowrap'>{prob_str}</span>"
                            f"</div>"
                            f"<div style='font-size:0.62rem;color:#8a8f98;margin-top:4px'>Expires {mkt['end_date']}</div>"
                            f"{prob_bar_html(prob or 0, p_color)}"
                        )
                else:
                    st.info(f"No active Polymarket markets for {coin}.")


if __name__ == "__main__":
    main()
