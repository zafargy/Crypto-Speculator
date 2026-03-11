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
    compute_upside_scenarios, get_long_term_support_levels, HALVINGS
)
from utils.fear_greed import get_fear_greed

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

st.set_page_config(page_title="Crypto Analyzer", page_icon="📈", layout="wide")

# ── Minimal, focused CSS (no font size overrides) ──────────────────────────
st.markdown("""
<style>
  /* Tighter page padding */
  .main .block-container { padding: 0.75rem 1.2rem 1.5rem; max-width: 100%; }

  /* Compact tabs */
  .stTabs [data-baseweb="tab-list"] { gap: 0; border-bottom: 1px solid rgba(255,255,255,0.1); margin-bottom: 1rem; }
  .stTabs [data-baseweb="tab"] { font-weight: 600; letter-spacing: 0.04em; padding: 8px 18px; color: rgba(255,255,255,0.5); }
  .stTabs [aria-selected="true"] { color: #fff !important; border-bottom: 2px solid #4A90D9 !important; }

  /* Metric cards */
  [data-testid="metric-container"] {
    background: rgba(255,255,255,0.03);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 8px;
    padding: 10px 14px !important;
  }

  /* Divider */
  hr { border-color: rgba(255,255,255,0.08) !important; margin: 0.6rem 0 !important; }

  /* Button */
  .stButton > button { border-radius: 6px; font-weight: 600; }

  /* Responsive: single-column on narrow screens */
  @media (max-width: 768px) {
    .main .block-container { padding: 0.5rem 0.6rem; }
  }
</style>
""", unsafe_allow_html=True)

# ── Color palette (blue / slate / muted-red — no RAG) ─────────────────────
C_BLUE   = "#4A90D9"
C_SLATE  = "#6B7280"
C_RED    = "#C0392B"
C_LIGHT  = "#94A3B8"
C_UP     = "#4A90D9"   # upside = blue
C_DOWN   = "#C0392B"   # downside = muted red
C_NEUT   = "#6B7280"   # neutral = slate

TYPE_COLORS = {
    'fibonacci':  C_BLUE,
    'support':    C_SLATE,
    'resistance': C_SLATE,
    'historical': C_RED,
}
TYPE_LABELS = {
    'fibonacci':  'Fibonacci',
    'support':    'MA Support',
    'resistance': 'MA Resistance',
    'historical': 'Historical',
}


# ── HTML helpers ───────────────────────────────────────────────────────────
def pill(text, color, bg_opacity=0.15):
    return (f"<span style='background:rgba({_hex_to_rgb(color)},{bg_opacity});"
            f"color:{color};border:1px solid {color}40;padding:2px 9px;"
            f"border-radius:10px;font-size:0.78rem;font-weight:600'>{text}</span>")

def _hex_to_rgb(h):
    h = h.lstrip('#')
    r, g, b = int(h[0:2],16), int(h[2:4],16), int(h[4:6],16)
    return f"{r},{g},{b}"

def prob_bar(prob, color, height=3):
    return (f"<div style='background:rgba(255,255,255,0.08);border-radius:2px;height:{height}px;margin-top:4px'>"
            f"<div style='background:{color};width:{prob}%;height:{height}px;border-radius:2px'></div></div>")

def card(html, pad="12px 16px"):
    st.markdown(
        f"<div style='background:rgba(255,255,255,0.03);border:1px solid rgba(255,255,255,0.08);"
        f"border-radius:8px;padding:{pad};margin-bottom:10px'>{html}</div>",
        unsafe_allow_html=True
    )

def section_label(text):
    st.markdown(
        f"<p style='font-size:0.7rem;font-weight:700;text-transform:uppercase;"
        f"letter-spacing:0.1em;color:{C_LIGHT};margin:1rem 0 0.4rem'>{text}</p>",
        unsafe_allow_html=True
    )


# ── Cached data ─────────────────────────────────────────────────────────────
@st.cache_data(ttl=300, show_spinner=False)
def fetch_all_data(symbol):
    df_daily  = get_daily_data(symbol, days=365)
    df_recent = get_crypto_data(symbol, 90)
    fg        = get_fear_greed(14)
    macro     = get_macro_sentiment(symbol)
    return df_daily, df_recent, fg, macro


# ════════════════════════════════════════════════════════════════════════════
def main():
    api_key = os.getenv('CRYPTOCOMPARE_API_KEY')
    if not api_key:
        st.error("CryptoCompare API key missing.")
        st.stop()

    # ── Top navigation bar ─────────────────────────────────────────────────
    nav_left, nav_mid, nav_right = st.columns([1, 2, 1])
    with nav_left:
        st.markdown("### 📈 Crypto Analyzer")
    with nav_mid:
        coin = st.selectbox("Select coin", get_available_coins(),
                            label_visibility="collapsed", key="coin_top")
    with nav_right:
        st.markdown("<div style='padding-top:6px'>", unsafe_allow_html=True)
        if st.button("↻ Refresh", use_container_width=True):
            fetch_all_data.clear()
            st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)

    st.markdown("<hr>", unsafe_allow_html=True)

    # ── Load data ───────────────────────────────────────────────────────────
    with st.spinner(f"Loading {coin}…"):
        df_daily, df_recent, fear_greed, macro_sentiment = fetch_all_data(coin)

    if df_daily is None or df_daily.empty:
        st.error("No data returned. Try refreshing.")
        return

    if df_recent is not None and not df_recent.empty:
        df_recent = calculate_indicators(df_recent)

    current_price = df_daily['close'].iloc[-1]
    prev_price    = df_daily['close'].iloc[-2]
    price_chg     = (current_price - prev_price) / prev_price * 100
    ath           = df_daily['close'].max()
    dd_from_ath   = (current_price - ath) / ath * 100

    cycle            = get_cycle_position()
    support_levels   = get_long_term_support_levels(df_daily)
    downside_scen    = compute_downside_scenarios(current_price, df_daily, df_recent)
    upside_scen      = compute_upside_scenarios(current_price, df_daily, df_recent)
    recs             = generate_recommendations(df_recent, macro_sentiment) if df_recent is not None else None
    trend            = recs['trend_summary'] if recs else {}

    updated    = datetime.now().strftime("%H:%M UTC")
    chg_color  = C_BLUE if price_chg >= 0 else C_RED
    sig        = recs['signal'] if recs else "—"
    sig_color  = {
        "BUY":  C_BLUE,
        "SELL": C_RED,
        "HOLD": C_SLATE,
    }.get(sig, C_SLATE)

    # ── Stats bar ───────────────────────────────────────────────────────────
    s1, s2, s3, s4, s5, s6, s7 = st.columns(7)
    s1.metric("Price", f"${current_price:,.0f}",
              f"{price_chg:+.2f}% 24h")
    s2.metric("RSI (14)", f"{trend.get('rsi','—')}")
    s3.metric("MACD", trend.get('macd_cross','—'))
    s4.metric("ADX", f"{df_recent['ADX'].iloc[-1]:.0f}" if df_recent is not None else "—")
    s5.metric("Fear & Greed",
              f"{fear_greed['value']}" if fear_greed else "—",
              fear_greed['label'] if fear_greed else "")
    s6.metric("DD from ATH", f"{dd_from_ath:.1f}%")
    s7.metric("Cycle Day",   f"{cycle['days_since_halving']}",
              "of ~730 avg cycle")

    st.markdown("<hr>", unsafe_allow_html=True)

    # ── Tabs ────────────────────────────────────────────────────────────────
    tab_ov, tab_cy, tab_tech, tab_macro, tab_gloss = st.tabs([
        "Overview", "Cycle Analysis", "Technical Charts", "Macro & Sentiment", "Glossary"
    ])

    # ══════════════════════════════════════════════════════════════════════
    with tab_ov:
        chart_col, right_col = st.columns([1.65, 1])

        with chart_col:
            # ── Long-term price chart ──────────────────────────────────────
            fig = go.Figure()

            if len(df_daily) >= 200:
                df_daily['MA200'] = df_daily['close'].rolling(200).mean()
                fig.add_trace(go.Scatter(x=df_daily.index, y=df_daily['MA200'],
                    name='200D MA', line=dict(color=C_SLATE, width=1.2, dash='dot')))
            if len(df_daily) >= 50:
                df_daily['MA50'] = df_daily['close'].rolling(50).mean()
                fig.add_trace(go.Scatter(x=df_daily.index, y=df_daily['MA50'],
                    name='50D MA', line=dict(color=C_LIGHT, width=1, dash='dot')))

            fig.add_trace(go.Scatter(
                x=df_daily.index, y=df_daily['close'], name='Price',
                line=dict(color=C_BLUE, width=2),
                fill='tozeroy', fillcolor='rgba(74,144,217,0.07)'
            ))

            for h in HALVINGS:
                if h['date'] >= df_daily.index[0]:
                    fig.add_vline(x=h['date'], line_dash='dot',
                                  line_color='rgba(255,255,255,0.15)', line_width=1,
                                  annotation_text=f"Halving #{h['cycle']}",
                                  annotation_font_size=9,
                                  annotation_font_color=C_LIGHT)

            # Downside targets (muted red)
            for s in downside_scen[:4]:
                fig.add_hline(y=s['price'], line_dash='dot',
                              line_color='rgba(192,57,43,0.4)', line_width=1,
                              annotation_text=f"  ↓ ${s['price']:,}",
                              annotation_font_size=9,
                              annotation_font_color=C_RED,
                              annotation_position="right")

            # Upside targets (blue)
            for s in upside_scen[:3]:
                fig.add_hline(y=s['price'], line_dash='dot',
                              line_color='rgba(74,144,217,0.4)', line_width=1,
                              annotation_text=f"  ↑ ${s['price']:,}",
                              annotation_font_size=9,
                              annotation_font_color=C_BLUE,
                              annotation_position="right")

            fig.update_layout(
                height=320, template="plotly_dark",
                margin=dict(l=10, r=90, t=10, b=20),
                legend=dict(font_size=10, orientation="h", x=0, y=1.12,
                            bgcolor='rgba(0,0,0,0)'),
                xaxis=dict(showgrid=False),
                yaxis=dict(gridcolor='rgba(255,255,255,0.05)', tickprefix='$'),
                plot_bgcolor='rgba(0,0,0,0)',
                paper_bgcolor='rgba(0,0,0,0)',
            )
            st.plotly_chart(fig, use_container_width=True)

            # ── Drawdown chart ──────────────────────────────────────────────
            rolling_max = df_daily['close'].cummax()
            dd_series   = (df_daily['close'] - rolling_max) / rolling_max * 100

            fig_dd = go.Figure()
            fig_dd.add_trace(go.Scatter(
                x=df_daily.index, y=dd_series, name='DD from ATH',
                fill='tozeroy', fillcolor='rgba(192,57,43,0.12)',
                line=dict(color=C_RED, width=1)
            ))
            for h in HALVINGS:
                if h['date'] >= df_daily.index[0]:
                    fig_dd.add_vline(x=h['date'], line_dash='dot',
                                     line_color='rgba(255,255,255,0.12)', line_width=1)

            fig_dd.update_layout(
                height=120, template="plotly_dark",
                margin=dict(l=10, r=90, t=4, b=15),
                showlegend=False,
                xaxis=dict(showgrid=False),
                yaxis=dict(showgrid=False, ticksuffix='%', side='right'),
                plot_bgcolor='rgba(0,0,0,0)',
                paper_bgcolor='rgba(0,0,0,0)',
            )
            st.plotly_chart(fig_dd, use_container_width=True)
            st.caption(f"Daily candles · 365 days · updated {updated}")

        with right_col:
            # ── Signal card ────────────────────────────────────────────────
            if recs:
                conf = recs['confidence']
                card(
                    f"<div style='display:flex;justify-content:space-between;align-items:center;margin-bottom:8px'>"
                    f"<span style='font-size:0.7rem;text-transform:uppercase;letter-spacing:0.07em;color:{C_LIGHT}'>Signal</span>"
                    f"{pill(sig, sig_color)}</div>"
                    f"<div style='font-size:0.8rem;color:{C_LIGHT};margin-bottom:4px'>Confidence</div>"
                    f"<div style='font-size:1.4rem;font-weight:700;margin-bottom:2px'>{conf}%</div>"
                    f"{prob_bar(conf, sig_color, 4)}"
                    f"<div style='font-size:0.8rem;color:{C_LIGHT};margin-top:10px'>"
                    f"Trend: {trend.get('trend','—')} · {trend.get('strength','—')}</div>"
                )

                bull_words = ['bullish','buy','oversold','rising','support','positive']
                bear_words = ['bearish','sell','overbought','falling','resistance','negative']
                def _reason_color(txt):
                    t = txt.lower()
                    if any(w in t for w in bull_words): return C_BLUE
                    if any(w in t for w in bear_words): return C_RED
                    return C_SLATE
                reasons_html = "".join([
                    f"<div style='padding:4px 0;border-bottom:1px solid rgba(255,255,255,0.05);"
                    f"font-size:0.82rem;color:rgba(255,255,255,0.85)'>"
                    f"<span style='color:{_reason_color(r)}'>›</span>&nbsp;{r}</div>"
                    for r in recs['reasoning'][:6]
                ])
                card(
                    f"<div style='font-size:0.7rem;text-transform:uppercase;letter-spacing:0.07em;color:{C_LIGHT};margin-bottom:8px'>Signal Drivers</div>"
                    f"{reasons_html}"
                )

            # ── Cycle card ─────────────────────────────────────────────────
            phase_color = C_RED if cycle['past_avg_peak'] else C_BLUE
            phase_text  = "Past avg peak" if cycle['past_avg_peak'] else "Pre-peak window"
            card(
                f"<div style='font-size:0.7rem;text-transform:uppercase;letter-spacing:0.07em;color:{C_LIGHT};margin-bottom:10px'>Halving Cycle</div>"
                f"<div style='display:flex;justify-content:space-between;padding:4px 0;border-bottom:1px solid rgba(255,255,255,0.05)'>"
                f"<span style='color:{C_LIGHT};font-size:0.82rem'>Phase</span>"
                f"<span style='color:{phase_color};font-size:0.82rem;font-weight:600'>{phase_text}</span></div>"
                f"<div style='display:flex;justify-content:space-between;padding:4px 0;border-bottom:1px solid rgba(255,255,255,0.05)'>"
                f"<span style='color:{C_LIGHT};font-size:0.82rem'>Days post-halving</span>"
                f"<span style='font-size:0.82rem;font-weight:600'>{cycle['days_since_halving']}</span></div>"
                f"<div style='display:flex;justify-content:space-between;padding:4px 0;border-bottom:1px solid rgba(255,255,255,0.05)'>"
                f"<span style='color:{C_LIGHT};font-size:0.82rem'>Avg hist. peak at</span>"
                f"<span style='font-size:0.82rem;font-weight:600'>~{cycle['avg_peak_days_post_halving']} days</span></div>"
                f"<div style='display:flex;justify-content:space-between;padding:4px 0'>"
                f"<span style='color:{C_LIGHT};font-size:0.82rem'>Next halving</span>"
                f"<span style='font-size:0.82rem;font-weight:600'>~Mar 2028</span></div>"
            )

        # ── Price Scenarios (full width, two columns) ──────────────────────
        st.markdown("<hr>", unsafe_allow_html=True)
        section_label("Price Scenarios — Upside & Downside")
        st.caption(
            "Auto-derived from Fibonacci retracements/extensions, moving average levels, "
            "and historical BTC correction/rally distributions. Probabilities are cycle-adjusted historical frequencies."
        )

        def scenario_table(scenarios, direction):
            """Render a scenario table. direction = 'up' or 'down'"""
            pct_key   = 'gain_pct' if direction == 'up' else 'drop_pct'
            pct_label = 'Gain' if direction == 'up' else 'Drop'
            accent    = C_UP if direction == 'up' else C_DOWN
            sort_rev  = direction == 'down'
            scenarios = sorted(scenarios, key=lambda x: x['price'], reverse=sort_rev)

            header_html = (
                f"<div style='display:grid;grid-template-columns:1.8fr 1fr 0.8fr 1.6fr 1fr;"
                f"padding:6px 12px;border-bottom:1px solid rgba(255,255,255,0.1);"
                f"background:rgba(255,255,255,0.03)'>"
                f"<span style='font-size:0.68rem;text-transform:uppercase;letter-spacing:0.07em;color:{C_LIGHT}'>Level</span>"
                f"<span style='font-size:0.68rem;text-transform:uppercase;letter-spacing:0.07em;color:{C_LIGHT}'>Price</span>"
                f"<span style='font-size:0.68rem;text-transform:uppercase;letter-spacing:0.07em;color:{C_LIGHT}'>{pct_label}</span>"
                f"<span style='font-size:0.68rem;text-transform:uppercase;letter-spacing:0.07em;color:{C_LIGHT}'>Probability</span>"
                f"<span style='font-size:0.68rem;text-transform:uppercase;letter-spacing:0.07em;color:{C_LIGHT}'>Type</span>"
                f"</div>"
            )
            rows_html = ""
            for s in scenarios:
                pct_val  = s.get(pct_key, 0)
                prob     = s['prob']
                t_color  = TYPE_COLORS.get(s['type'], C_SLATE)
                t_label  = TYPE_LABELS.get(s['type'], s['type'])
                sign     = "+" if direction == 'up' else ""
                tag_html = (f"<span style='background:rgba(255,255,255,0.05);"
                            f"border:1px solid rgba(255,255,255,0.1);padding:1px 6px;"
                            f"border-radius:3px;font-size:0.68rem;color:{C_LIGHT}'>{t_label}</span>")
                rows_html += (
                    f"<div style='display:grid;grid-template-columns:1.8fr 1fr 0.8fr 1.6fr 1fr;"
                    f"padding:7px 12px;border-bottom:1px solid rgba(255,255,255,0.04);align-items:center'>"
                    f"<span style='font-size:0.82rem'>{s['label']}</span>"
                    f"<span style='font-size:0.82rem;font-weight:600'>${s['price']:,}</span>"
                    f"<span style='font-size:0.82rem;color:{accent};font-weight:600'>{sign}{pct_val:.0f}%</span>"
                    f"<div>{prob_bar(prob, accent, 3)}"
                    f"<span style='font-size:0.7rem;color:{C_LIGHT}'>{prob}% probability</span></div>"
                    f"<div>{tag_html}</div>"
                    f"</div>"
                )
            st.markdown(
                f"<div style='background:rgba(255,255,255,0.02);border:1px solid rgba(255,255,255,0.08);"
                f"border-radius:8px;overflow:hidden'>{header_html}{rows_html}</div>",
                unsafe_allow_html=True
            )

        up_col, dn_col = st.columns(2)
        with up_col:
            st.markdown(
                f"<p style='font-size:0.82rem;font-weight:600;color:{C_BLUE};margin-bottom:6px'>↑ Upside Targets</p>",
                unsafe_allow_html=True
            )
            scenario_table(upside_scen, 'up')

        with dn_col:
            st.markdown(
                f"<p style='font-size:0.82rem;font-weight:600;color:{C_RED};margin-bottom:6px'>↓ Downside Targets</p>",
                unsafe_allow_html=True
            )
            scenario_table(downside_scen, 'down')

        st.caption("Not financial advice. Statistical estimates based on historical BTC data only.")

    # ══════════════════════════════════════════════════════════════════════
    with tab_cy:
        section_label("Bitcoin Halving Cycles")

        fig_cy = go.Figure()
        if len(df_daily) >= 200:
            fig_cy.add_trace(go.Scatter(x=df_daily.index, y=df_daily.get('MA200', df_daily['close'].rolling(200).mean()),
                name='200D MA', line=dict(color=C_SLATE, width=1.2, dash='dot')))
        fig_cy.add_trace(go.Scatter(x=df_daily.index, y=df_daily['close'],
            name='Price', line=dict(color=C_BLUE, width=1.8)))

        for h in HALVINGS:
            if h['date'] >= df_daily.index[0]:
                fig_cy.add_vline(x=h['date'], line_dash='dot',
                                 line_color='rgba(255,255,255,0.2)', line_width=1,
                                 annotation_text=f"Halving #{h['cycle']}",
                                 annotation_font_size=9, annotation_font_color=C_LIGHT)

        fig_cy.update_layout(
            height=360, template="plotly_dark",
            margin=dict(l=10, r=20, t=10, b=20),
            yaxis_type="log", yaxis_title="Price (log scale)",
            xaxis=dict(showgrid=False),
            yaxis=dict(gridcolor='rgba(255,255,255,0.05)', tickprefix='$'),
            plot_bgcolor='rgba(0,0,0,0)', paper_bgcolor='rgba(0,0,0,0)',
            legend=dict(font_size=10, orientation="h", x=0, y=1.08, bgcolor='rgba(0,0,0,0)')
        )
        st.plotly_chart(fig_cy, use_container_width=True)

        cy1, cy2 = st.columns(2)
        with cy1:
            section_label("Historical Cycle Summary")
            hist_df = pd.DataFrame([
                {'Halving': 'Nov 2012', 'Days to Peak': 371,  'Peak Price': '$1,163',  'Bear Low': '$152',    'Max DD': '−87%'},
                {'Halving': 'Jul 2016', 'Days to Peak': 526,  'Peak Price': '$19,891', 'Bear Low': '$3,122',  'Max DD': '−84%'},
                {'Halving': 'May 2020', 'Days to Peak': 546,  'Peak Price': '$68,789', 'Bear Low': '$15,476', 'Max DD': '−77%'},
                {'Halving': 'Apr 2024', 'Days to Peak': '?',  'Peak Price': 'TBD',     'Bear Low': 'TBD',     'Max DD': 'TBD'},
            ])
            st.dataframe(hist_df, use_container_width=True, hide_index=True)
            st.caption(f"Now: {cycle['days_since_halving']} days post-halving · Avg peak: ~530 days")

        with cy2:
            section_label("Key Price Levels")
            levels = [
                ('200-Day MA', support_levels.get('200d_ma')),
                ('50-Day MA',  support_levels.get('50w_ma')),
                ('ATH in data', support_levels.get('ath_in_data')),
            ]
            lvl_html = ""
            for lbl, val in levels:
                if val:
                    dist = (val - current_price) / current_price * 100
                    dc   = C_BLUE if dist > 0 else C_RED
                    lvl_html += (
                        f"<div style='display:flex;justify-content:space-between;padding:6px 0;"
                        f"border-bottom:1px solid rgba(255,255,255,0.05)'>"
                        f"<span style='color:{C_LIGHT};font-size:0.85rem'>{lbl}</span>"
                        f"<span style='font-size:0.85rem;font-weight:600'>${val:,.0f}&nbsp;"
                        f"<span style='color:{dc};font-size:0.78rem'>{dist:+.1f}%</span></span>"
                        f"</div>"
                    )
            card(lvl_html or "<span style='color:#6B7280'>Insufficient data</span>")

    # ══════════════════════════════════════════════════════════════════════
    with tab_tech:
        if df_recent is None:
            st.warning("Recent hourly data unavailable.")
        else:
            tc = st.columns(6)
            for i, (lbl, val) in enumerate([
                ("RSI (14)",   f"{trend.get('rsi','—')}"),
                ("Stoch %K",   f"{trend.get('stoch_k','—')}"),
                ("MACD Cross", trend.get('macd_cross','—')),
                ("BB Position",f"{trend.get('bb_pct','—')}%"),
                ("Vol Surge",  "Yes" if trend.get('vol_surge') else "No"),
                ("ADX",        f"{df_recent['ADX'].iloc[-1]:.0f}"),
            ]):
                tc[i].metric(lbl, val)

            fib = df_recent.attrs.get('fib_levels', {})
            fig2 = make_subplots(rows=3, cols=1, shared_xaxes=True,
                                 vertical_spacing=0.03, row_heights=[0.55, 0.25, 0.2],
                                 subplot_titles=("Price · Bollinger Bands · SMAs", "MACD", "RSI · Stochastic"))

            fig2.add_trace(go.Candlestick(x=df_recent.index, open=df_recent['open'],
                high=df_recent['high'], low=df_recent['low'], close=df_recent['close'],
                name='Price', increasing_line_color='#4A90D9', decreasing_line_color='#C0392B'), row=1, col=1)

            fig2.add_trace(go.Scatter(x=df_recent.index, y=df_recent['BB_upper'],
                line=dict(color='rgba(148,163,184,0.4)', dash='dash', width=1), name='BB Upper'), row=1, col=1)
            fig2.add_trace(go.Scatter(x=df_recent.index, y=df_recent['BB_lower'],
                line=dict(color='rgba(148,163,184,0.4)', dash='dash', width=1),
                fill='tonexty', fillcolor='rgba(148,163,184,0.04)', name='BB Lower'), row=1, col=1)
            fig2.add_trace(go.Scatter(x=df_recent.index, y=df_recent['SMA_20'],
                line=dict(color=C_LIGHT, width=1.2), name='SMA 20'), row=1, col=1)
            fig2.add_trace(go.Scatter(x=df_recent.index, y=df_recent['SMA_50'],
                line=dict(color=C_SLATE, width=1.2), name='SMA 50'), row=1, col=1)

            if fib:
                for lvl, val in fib.items():
                    if lvl in ('high', 'low'):
                        continue
                    fig2.add_hline(y=val, line_dash='dot', line_color='rgba(255,255,255,0.15)',
                                   annotation_text=f"Fib {lvl}", annotation_font_size=8, row=1, col=1)

            hc = [C_BLUE if v >= 0 else C_RED for v in df_recent['MACD_Hist']]
            fig2.add_trace(go.Bar(x=df_recent.index, y=df_recent['MACD_Hist'],
                marker_color=hc, showlegend=False), row=2, col=1)
            fig2.add_trace(go.Scatter(x=df_recent.index, y=df_recent['MACD'],
                line=dict(color=C_BLUE, width=1.2), name='MACD'), row=2, col=1)
            fig2.add_trace(go.Scatter(x=df_recent.index, y=df_recent['MACD_Signal'],
                line=dict(color=C_SLATE, width=1.2), name='Signal'), row=2, col=1)

            fig2.add_trace(go.Scatter(x=df_recent.index, y=df_recent['RSI'],
                line=dict(color=C_BLUE, width=1.2), name='RSI'), row=3, col=1)
            fig2.add_trace(go.Scatter(x=df_recent.index, y=df_recent['Stoch_K'],
                line=dict(color=C_LIGHT, width=1, dash='dot'), name='Stoch %K'), row=3, col=1)

            for lvl in [30, 70]:
                fig2.add_hline(y=lvl, line_dash='dash', line_color='rgba(255,255,255,0.12)',
                               line_width=1, row=3, col=1)

            fig2.update_layout(
                height=680, template="plotly_dark",
                margin=dict(l=10, r=10, t=30, b=10),
                xaxis_rangeslider_visible=False,
                plot_bgcolor='rgba(0,0,0,0)', paper_bgcolor='rgba(0,0,0,0)',
                legend=dict(font_size=10, orientation="h", x=0, y=1.04, bgcolor='rgba(0,0,0,0)'),
            )
            st.plotly_chart(fig2, use_container_width=True)

    # ══════════════════════════════════════════════════════════════════════
    with tab_macro:
        # ── Fear & Greed — compact card, no bar chart ──────────────────────
        fg_col, news_col, poly_col = st.columns([0.7, 1.5, 1.5])

        with fg_col:
            section_label("Fear & Greed")
            if fear_greed:
                val   = fear_greed['value']
                lbl   = fear_greed['label']
                fc    = (C_RED    if val < 25 else
                         '#E67E22' if val < 45 else
                         C_SLATE   if val < 55 else
                         C_BLUE    if val < 75 else
                         '#1A7FBD')
                card(
                    f"<div style='text-align:center;padding:8px 0'>"
                    f"<div style='font-size:2.5rem;font-weight:700;color:{fc};font-variant-numeric:tabular-nums'>{val}</div>"
                    f"<div style='color:{C_LIGHT};font-size:0.85rem;margin-top:4px'>{lbl}</div>"
                    f"</div>"
                    f"{prob_bar(val, fc, 4)}"
                    f"<div style='display:flex;justify-content:space-between;margin-top:6px'>"
                    f"<span style='font-size:0.7rem;color:{C_RED}'>Extreme Fear</span>"
                    f"<span style='font-size:0.7rem;color:{C_BLUE}'>Extreme Greed</span>"
                    f"</div>"
                )
            else:
                st.info("Unavailable")

        with news_col:
            section_label("News Sentiment")
            if macro_sentiment:
                articles   = macro_sentiment.get('news_articles', [])
                news_score = macro_sentiment.get('news_score', 0)
                if articles:
                    s_color = C_BLUE if news_score > 0.1 else (C_RED if news_score < -0.1 else C_SLATE)
                    s_label = 'Positive' if news_score > 0.1 else ('Negative' if news_score < -0.1 else 'Neutral')
                    st.markdown(
                        f"{pill(s_label, s_color)}&nbsp;"
                        f"<span style='font-size:0.8rem;color:{C_LIGHT}'>{news_score:+.3f} avg · {len(articles)} articles</span>",
                        unsafe_allow_html=True
                    )
                    news_html = "".join([
                        f"<div style='padding:5px 0;border-bottom:1px solid rgba(255,255,255,0.05)'>"
                        f"<span style='display:inline-block;width:6px;height:6px;border-radius:50%;"
                        f"background:{C_BLUE if a['sentiment'] > 0.1 else C_RED if a['sentiment'] < -0.1 else C_SLATE};"
                        f"margin-right:6px;vertical-align:middle'></span>"
                        f"<a href='{a['url']}' target='_blank' "
                        f"style='color:rgba(255,255,255,0.85);font-size:0.82rem;text-decoration:none'>{a['title']}</a>"
                        f"<div style='margin-left:12px;font-size:0.72rem;color:{C_LIGHT}'>{a['source']} · {a['published']}</div>"
                        f"</div>"
                        for a in articles[:8]
                    ])
                    card(news_html)
                else:
                    st.info("No articles found.")
            else:
                st.info("Refresh to load macro data.")

        with poly_col:
            section_label("Polymarket")
            if macro_sentiment:
                poly_markets = macro_sentiment.get('poly_markets', [])
                poly_score   = macro_sentiment.get('polymarket_score')
                if poly_markets:
                    if poly_score is not None:
                        ps_color = C_BLUE if poly_score > 55 else (C_RED if poly_score < 45 else C_SLATE)
                        st.markdown(
                            f"{pill(f'{poly_score:.0f}% avg YES', ps_color)}&nbsp;"
                            f"<span style='font-size:0.8rem;color:{C_LIGHT}'>{len(poly_markets)} markets</span>",
                            unsafe_allow_html=True
                        )
                    for mkt in poly_markets:
                        prob     = mkt.get('prob_yes')
                        prob_str = f"{prob:.0f}%" if prob is not None else "—"
                        p_color  = C_BLUE if (prob or 0) > 55 else (C_RED if (prob or 0) < 45 else C_SLATE)
                        card(
                            f"<div style='display:flex;justify-content:space-between;align-items:flex-start'>"
                            f"<a href='{mkt['url']}' target='_blank' "
                            f"style='color:rgba(255,255,255,0.85);font-size:0.82rem;text-decoration:none;flex:1;margin-right:10px'>"
                            f"{mkt['question']}</a>"
                            f"<span style='font-size:1.05rem;font-weight:700;color:{p_color};white-space:nowrap'>{prob_str}</span>"
                            f"</div>"
                            f"<div style='font-size:0.72rem;color:{C_LIGHT};margin-top:4px'>Expires {mkt['end_date']}</div>"
                            f"{prob_bar(prob or 0, p_color, 3)}"
                        )
                else:
                    st.info(f"No active Polymarket markets for {coin}.")

    # ══════════════════════════════════════════════════════════════════════
    with tab_gloss:
        section_label("Indicator Glossary")

        glossary = [
            ("RSI — Relative Strength Index",
             "Momentum oscillator measuring speed of price changes over 14 periods. "
             "Ranges 0–100. **<30** = oversold (potential bounce); **>70** = overbought (potential pullback). "
             "Calculated as: RSI = 100 − 100/(1 + avg_gain/avg_loss) over 14 periods."),

            ("MACD — Moving Average Convergence/Divergence",
             "Trend-following momentum indicator. Calculated as the 12-period EMA minus the 26-period EMA. "
             "A 9-period EMA of the MACD (the 'signal line') is then plotted on top. "
             "**Bullish cross** = MACD crosses above signal line. **Bearish cross** = crosses below."),

            ("ADX — Average Directional Index",
             "Measures trend strength (not direction) on a 0–100 scale. "
             "**<20** = weak/ranging market; **20–40** = moderate trend; **>40** = strong trend. "
             "Does not tell you if price is going up or down — only how strongly it is trending."),

            ("Bollinger Bands (BB)",
             "Volatility bands placed 2 standard deviations above and below the 20-period SMA. "
             "Price touching the **lower band** can signal oversold conditions. "
             "Touching the **upper band** can signal overbought. "
             "**BB Width** measures how wide the bands are (narrow = low volatility, often precedes a breakout)."),

            ("SMA — Simple Moving Average",
             "Average closing price over N periods. "
             "**SMA 20** (short-term) and **SMA 50** (medium-term) are used here. "
             "When SMA 20 is above SMA 50, it confirms a short-term uptrend (and vice versa)."),

            ("EMA — Exponential Moving Average",
             "Like SMA but weights recent prices more heavily. "
             "Used in MACD calculation (12-period and 26-period EMAs). "
             "Reacts faster to price changes than the SMA."),

            ("Stochastic Oscillator (%K)",
             "Compares the current closing price to the price range over 14 periods. "
             "**<20** = oversold; **>80** = overbought. "
             "The %D line is a 3-period SMA of %K — a cross of %K above %D in oversold territory is a buy signal."),

            ("ATR — Average True Range",
             "Measures market volatility. Calculated as the average of the True Range (max of: "
             "high−low, |high−prev close|, |low−prev close|) over 14 periods. "
             "Higher ATR = more volatility. Useful for setting stop-loss levels."),

            ("OBV — On Balance Volume",
             "Cumulative volume indicator. Adds volume on up-days, subtracts on down-days. "
             "**Rising OBV** = buying pressure. **Falling OBV** = selling pressure. "
             "Divergence between OBV and price can signal a trend reversal."),

            ("Fear & Greed Index",
             "Composite sentiment index (0–100) produced by alternative.me. "
             "**0–24** = Extreme Fear; **25–44** = Fear; **45–55** = Neutral; **56–74** = Greed; **75–100** = Extreme Greed. "
             "Historically, extreme fear zones have coincided with good long-term buying opportunities."),

            ("Fibonacci Retracements",
             "Horizontal levels derived from key Fibonacci ratios (23.6%, 38.2%, 50%, 61.8%) "
             "applied to a recent price swing (high to low). These levels often act as support in uptrends. "
             "Used here based on the most recent 60-period swing."),

            ("Fibonacci Extensions",
             "Upside price projections beyond the recent swing high, using ratios 127.2%, 141.4%, 161.8%, 200%. "
             "Commonly used to identify potential resistance targets in bull markets."),

            ("DD from ATH — Drawdown from All-Time High",
             "Percentage decline from the highest price ever recorded in the dataset. "
             "E.g., −40% means the current price is 40% below the all-time high. "
             "Historically, deeper drawdowns in Bitcoin have corresponded to stronger long-term entry points."),

            ("Halving Cycle",
             "Bitcoin's block reward is halved approximately every 4 years (~210,000 blocks). "
             "This reduces new supply issuance. Historically, BTC price has peaked roughly 12–18 months after each halving, "
             "followed by a bear market drawdown of 77–93% from the peak. "
             "The most recent halving occurred on **April 19, 2024**."),

            ("Probability Estimates (Scenarios)",
             "Probabilities shown in the scenario tables are derived from the frequency of similar drawdowns or rallies "
             "in historical BTC data (intra-bull corrections: −29% to −56%; bear markets: −77% to −93%; "
             "bull runs: +30% to +280%). They are adjusted based on the current halving cycle position. "
             "These are statistical estimates only — not forecasts."),
        ]

        for title, desc in glossary:
            with st.expander(title):
                st.markdown(desc)


if __name__ == "__main__":
    main()
