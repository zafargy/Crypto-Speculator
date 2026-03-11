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

st.set_page_config(page_title="Cryptospeculators", page_icon="📈", layout="wide")

st.markdown("""
<style>
  .main .block-container { padding: 0 1.4rem 1.5rem; max-width: 100%; }

  /* Brand header swim lane */
  .brand-header {
    background: rgba(255,255,255,0.03);
    border-bottom: 1px solid rgba(255,255,255,0.08);
    padding: 10px 1.4rem;
    margin: 0 -1.4rem 1.2rem;
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .brand-name {
    font-size: 1rem;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: #fff;
  }
  .brand-sub {
    font-size: 0.72rem;
    color: #6B7280;
    letter-spacing: 0.04em;
  }

  /* Tabs */
  .stTabs [data-baseweb="tab-list"] {
    gap: 0;
    border-bottom: 1px solid rgba(255,255,255,0.1);
    margin-bottom: 1rem;
  }
  .stTabs [data-baseweb="tab"] {
    font-weight: 600;
    letter-spacing: 0.03em;
    padding: 8px 18px;
    color: rgba(255,255,255,0.45);
  }
  .stTabs [aria-selected="true"] {
    color: #fff !important;
    border-bottom: 2px solid #4A90D9 !important;
  }

  /* Divider */
  hr { border-color: rgba(255,255,255,0.08) !important; margin: 0.8rem 0 !important; }

  /* Button */
  .stButton > button { border-radius: 6px; font-weight: 600; letter-spacing: 0.02em; }

  @media (max-width: 768px) {
    .main .block-container { padding: 0 0.6rem 1rem; }
    .brand-header { padding: 8px 0.6rem; margin: 0 -0.6rem 1rem; }
  }
</style>
""", unsafe_allow_html=True)

# ── Palette ────────────────────────────────────────────────────────────────
C_BLUE  = "#4A90D9"
C_SLATE = "#6B7280"
C_RED   = "#C0392B"
C_LIGHT = "#94A3B8"

TYPE_COLORS = {'fibonacci': C_BLUE, 'support': C_SLATE, 'resistance': C_SLATE, 'historical': C_RED}
TYPE_LABELS = {'fibonacci': 'Fibonacci', 'support': 'MA Support', 'resistance': 'MA Resist.', 'historical': 'Historical'}

BULL_WORDS = ['bullish','buy','oversold','rising','support','positive','bounce','continuation']
BEAR_WORDS = ['bearish','sell','overbought','falling','resistance','negative','correction','pullback']


def _reason_dot(r):
    t = r.lower()
    if any(w in t for w in BULL_WORDS): return C_BLUE
    if any(w in t for w in BEAR_WORDS): return C_RED
    return C_SLATE

def pill(text, color):
    return (f"<span style='background:rgba(74,144,217,0.12);color:{color};"
            f"border:1px solid {color}50;padding:2px 10px;border-radius:10px;"
            f"font-size:0.78rem;font-weight:600'>{text}</span>")

def prob_bar(pct, color, h=3):
    return (f"<div style='background:rgba(255,255,255,0.07);border-radius:2px;height:{h}px;margin-top:4px'>"
            f"<div style='background:{color};width:{min(pct,100)}%;height:{h}px;border-radius:2px'></div></div>")

def card(html, pad="12px 16px"):
    st.markdown(
        f"<div style='background:rgba(255,255,255,0.03);border:1px solid rgba(255,255,255,0.08);"
        f"border-radius:8px;padding:{pad};margin-bottom:10px'>{html}</div>",
        unsafe_allow_html=True)

def section_label(text):
    st.markdown(
        f"<p style='font-size:0.68rem;font-weight:700;text-transform:uppercase;"
        f"letter-spacing:0.1em;color:{C_LIGHT};margin:1.2rem 0 0.5rem'>{text}</p>",
        unsafe_allow_html=True)


# ── Synthesise price outlook from all signals ──────────────────────────────
def compute_price_outlook(recs, fear_greed, cycle, macro_sentiment, upside_scen, downside_scen, current_price):
    score = 0
    notes = []

    if recs:
        sig, conf = recs['signal'], recs['confidence']
        if sig == 'BUY':
            score += 2 if conf > 65 else 1
        elif sig == 'SELL':
            score -= 2 if conf > 65 else 1

    if fear_greed:
        fg = fear_greed['value']
        if fg < 20:
            score += 1
            notes.append("Extreme Fear historically marks long-term entry zones")
        elif fg > 80:
            score -= 1
            notes.append("Extreme Greed often precedes short-term corrections")

    if cycle['past_avg_peak']:
        score -= 1
        notes.append(f"We're {cycle['days_since_halving']} days post-halving — past the average cycle peak window")
    else:
        score += 1
        days_left = cycle['avg_peak_days_post_halving'] - cycle['days_since_halving']
        notes.append(f"~{days_left} days before average historical cycle peak")

    if macro_sentiment:
        ns = macro_sentiment.get('news_score', 0)
        if ns > 0.15:
            score += 1
        elif ns < -0.15:
            score -= 1

    # Map score to label + colour
    if score >= 3:
        label, color = "Strongly Bullish", C_BLUE
    elif score >= 1:
        label, color = "Mildly Bullish", C_BLUE
    elif score <= -3:
        label, color = "Strongly Bearish", C_RED
    elif score <= -1:
        label, color = "Mildly Bearish", C_RED
    else:
        label, color = "Neutral / Mixed", C_SLATE

    # Highest-probability scenario across ALL scenarios (up or down)
    all_scen = []
    for s in upside_scen:
        all_scen.append({**s, '_dir': 'up'})
    for s in downside_scen:
        all_scen.append({**s, '_dir': 'down'})

    if all_scen:
        top = max(all_scen, key=lambda x: x['prob'])
        if top['_dir'] == 'up':
            pct = top.get('gain_pct', 0)
            hp_price = round(current_price * (1 + pct / 100))
            hp_pct_str = f"+{pct:.0f}%"
            hp_color = C_BLUE
            hp_label = top['label']
        else:
            pct = top.get('drop_pct', 0)
            hp_price = round(current_price * (1 + pct / 100))
            hp_pct_str = f"{pct:.0f}%"
            hp_color = C_RED
            hp_label = top['label']
        hp_prob = top['prob']
    else:
        hp_price = current_price
        hp_pct_str = "0%"
        hp_color = C_SLATE
        hp_label = "—"
        hp_prob = 0

    if not notes:
        if recs:
            notes = recs['reasoning'][:2]
        else:
            notes = ["Insufficient data for synthesis"]

    return {
        'label': label, 'color': color, 'score': score,
        'hp_price': hp_price,
        'hp_pct_str': hp_pct_str,
        'hp_prob': hp_prob,
        'hp_color': hp_color,
        'hp_label': hp_label,
        'key_note': notes[0] if notes else "",
        'is_bullish': score >= 1,
    }


# ── Cached data fetcher ─────────────────────────────────────────────────────
@st.cache_data(ttl=300, show_spinner=False)
def fetch_all_data(symbol):
    df_daily  = get_daily_data(symbol, days=365)
    df_recent = get_crypto_data(symbol, 90)
    fg        = get_fear_greed(14)
    macro     = get_macro_sentiment(symbol)
    return df_daily, df_recent, fg, macro


def scenario_table(scenarios, direction):
    """Render a compact scenario table. direction = 'up' or 'down'"""
    pct_key = 'gain_pct' if direction == 'up' else 'drop_pct'
    label   = 'Gain' if direction == 'up' else 'Drop'
    accent  = C_BLUE if direction == 'up' else C_RED
    sign    = '+' if direction == 'up' else ''
    sorted_s = sorted(scenarios, key=lambda x: x['price'], reverse=(direction == 'down'))

    header = (
        f"<div style='display:grid;grid-template-columns:1.8fr 1fr 0.7fr 1.5fr 0.9fr;"
        f"padding:5px 12px;border-bottom:1px solid rgba(255,255,255,0.1);"
        f"background:rgba(255,255,255,0.03)'>"
        + "".join(
            f"<span style='font-size:0.65rem;text-transform:uppercase;letter-spacing:0.07em;color:{C_LIGHT}'>{h}</span>"
            for h in ['Level', 'Price', label, 'Probability', 'Type']
        ) + "</div>"
    )
    rows = ""
    for s in sorted_s:
        pct = s.get(pct_key, 0)
        prob = s['prob']
        tc = TYPE_COLORS.get(s['type'], C_SLATE)
        tl = TYPE_LABELS.get(s['type'], s['type'])
        tag = (f"<span style='background:rgba(255,255,255,0.04);border:1px solid rgba(255,255,255,0.1);"
               f"padding:1px 5px;border-radius:3px;font-size:0.65rem;color:{C_LIGHT}'>{tl}</span>")
        rows += (
            f"<div style='display:grid;grid-template-columns:1.8fr 1fr 0.7fr 1.5fr 0.9fr;"
            f"padding:7px 12px;border-bottom:1px solid rgba(255,255,255,0.04);align-items:center'>"
            f"<span style='font-size:0.82rem'>{s['label']}</span>"
            f"<span style='font-size:0.82rem;font-weight:600'>${s['price']:,}</span>"
            f"<span style='font-size:0.82rem;color:{accent};font-weight:600'>{sign}{pct:.0f}%</span>"
            f"<div>{prob_bar(prob, accent, 3)}"
            f"<span style='font-size:0.68rem;color:{C_LIGHT}'>{prob}% probability</span></div>"
            f"<div>{tag}</div>"
            f"</div>"
        )
    st.markdown(
        f"<div style='background:rgba(255,255,255,0.02);border:1px solid rgba(255,255,255,0.08);"
        f"border-radius:8px;overflow:hidden'>{header}{rows}</div>",
        unsafe_allow_html=True)


# ════════════════════════════════════════════════════════════════════════════
def main():
    api_key = os.getenv('CRYPTOCOMPARE_API_KEY')
    if not api_key:
        st.error("CryptoCompare API key missing.")
        st.stop()

    # ── Brand swim lane ───────────────────────────────────────────────────
    st.markdown(
        "<div class='brand-header'>"
        "<span style='font-size:1.3rem'>📈</span>"
        "<div>"
        "<div class='brand-name'>Cryptospeculators</div>"
        "<div class='brand-sub'>Long-term crypto cycle & sentiment analysis</div>"
        "</div>"
        "</div>",
        unsafe_allow_html=True
    )

    # ── Controls row: coin tile | summary | refresh ───────────────────────
    coin_col, summary_col, refresh_col = st.columns([1.1, 4, 0.7])

    with coin_col:
        st.markdown(
            f"<div style='background:rgba(255,255,255,0.03);border:1px solid rgba(255,255,255,0.08);"
            f"border-radius:8px;padding:10px 12px'>"
            f"<p style='font-size:0.65rem;text-transform:uppercase;letter-spacing:0.07em;"
            f"color:{C_LIGHT};margin:0 0 6px'>Select coin for analysis</p>",
            unsafe_allow_html=True
        )
        coin = st.selectbox("coin", get_available_coins(),
                            label_visibility="collapsed", key="coin_top")
        st.markdown("</div>", unsafe_allow_html=True)

    with refresh_col:
        st.markdown("<div style='padding-top:26px'>", unsafe_allow_html=True)
        if st.button("↻ Refresh", use_container_width=True, key="refresh_btn"):
            fetch_all_data.clear()
            st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)

    # ── Load data ─────────────────────────────────────────────────────────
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

    cycle          = get_cycle_position()
    support_levels = get_long_term_support_levels(df_daily)
    downside_scen  = compute_downside_scenarios(current_price, df_daily, df_recent)
    upside_scen    = compute_upside_scenarios(current_price, df_daily, df_recent)
    recs           = generate_recommendations(df_recent, macro_sentiment) if df_recent is not None else None
    trend          = recs['trend_summary'] if recs else {}

    # Limit to 5 representative scenarios each
    upside_scen_top   = upside_scen[:5]
    downside_scen_top = downside_scen[:5]

    # Compute synthesised outlook
    outlook = compute_price_outlook(
        recs, fear_greed, cycle, macro_sentiment,
        upside_scen_top, downside_scen_top, current_price
    )

    # Determine regime: bull or bear
    is_bull = outlook['is_bullish']

    # ── 3-metric summary (inside summary_col) ─────────────────────────────
    chg_color = C_BLUE if price_chg >= 0 else C_RED
    with summary_col:
        m1, m2, m3 = st.columns(3)

        # 1. Current price
        m1.markdown(
            f"<div style='background:rgba(255,255,255,0.03);border:1px solid rgba(255,255,255,0.08);"
            f"border-radius:8px;padding:10px 14px'>"
            f"<p style='font-size:0.65rem;text-transform:uppercase;letter-spacing:0.07em;color:{C_LIGHT};margin:0 0 4px'>Current Price</p>"
            f"<p style='font-size:1.35rem;font-weight:700;margin:0;font-variant-numeric:tabular-nums'>${current_price:,.0f}</p>"
            f"<p style='font-size:0.8rem;color:{chg_color};margin:2px 0 0'>{price_chg:+.2f}% (24h)</p>"
            f"</div>",
            unsafe_allow_html=True
        )

        # 2. Highest-probability scenario (up or down, whichever has highest prob)
        hp_p     = outlook['hp_price']
        hp_pct   = outlook['hp_pct_str']
        hp_prob  = outlook['hp_prob']
        hp_color = outlook['hp_color']
        hp_lbl   = outlook['hp_label']
        m2.markdown(
            f"<div style='background:rgba(255,255,255,0.03);border:1px solid rgba(255,255,255,0.08);"
            f"border-radius:8px;padding:10px 14px'>"
            f"<p style='font-size:0.65rem;text-transform:uppercase;letter-spacing:0.07em;color:{C_LIGHT};margin:0 0 4px'>Highest Probability Move</p>"
            f"<p style='font-size:1.35rem;font-weight:700;margin:0;color:{hp_color};font-variant-numeric:tabular-nums'>${hp_p:,}</p>"
            f"<p style='font-size:0.8rem;color:{hp_color};margin:2px 0 0'>{hp_pct} · {hp_prob}% probability</p>"
            f"<p style='font-size:0.72rem;color:{C_LIGHT};margin:2px 0 0'>{hp_lbl}</p>"
            f"</div>",
            unsafe_allow_html=True
        )

        # 3. Overall outlook / synthesised view
        m3.markdown(
            f"<div style='background:rgba(255,255,255,0.03);border:1px solid rgba(255,255,255,0.08);"
            f"border-radius:8px;padding:10px 14px'>"
            f"<p style='font-size:0.65rem;text-transform:uppercase;letter-spacing:0.07em;color:{C_LIGHT};margin:0 0 4px'>Synthesised Outlook</p>"
            f"<p style='font-size:1.05rem;font-weight:700;margin:0;color:{outlook['color']}'>{outlook['label']}</p>"
            f"<p style='font-size:0.75rem;color:{C_LIGHT};margin:3px 0 0;line-height:1.35'>{outlook['key_note'][:80]}…</p>"
            f"</div>",
            unsafe_allow_html=True
        )

    st.markdown("<hr>", unsafe_allow_html=True)

    # ── Tabs ──────────────────────────────────────────────────────────────
    tab_ov, tab_cy, tab_tech, tab_macro, tab_gloss = st.tabs([
        "Overview", "Cycle Analysis", "Technical Charts", "Macro & Sentiment", "Glossary"
    ])

    # ══════════════════════════════════════════════════════════════════════
    with tab_ov:
        chart_col, right_col = st.columns([1.7, 1])

        with chart_col:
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
                fill='tozeroy', fillcolor='rgba(74,144,217,0.06)'
            ))

            for h in HALVINGS:
                if h['date'] >= df_daily.index[0]:
                    fig.add_vline(x=h['date'], line_dash='dot',
                                  line_color='rgba(255,255,255,0.15)', line_width=1,
                                  annotation_text=f"Halving #{h['cycle']}",
                                  annotation_font_size=9, annotation_font_color=C_LIGHT)

            # Show target lines based on regime
            if is_bull:
                for s in upside_scen_top[:3]:
                    fig.add_hline(y=s['price'], line_dash='dot',
                                  line_color='rgba(74,144,217,0.4)', line_width=1,
                                  annotation_text=f"  ↑ ${s['price']:,}",
                                  annotation_font_size=9, annotation_font_color=C_BLUE,
                                  annotation_position="right")
            else:
                for s in downside_scen_top[:3]:
                    fig.add_hline(y=s['price'], line_dash='dot',
                                  line_color='rgba(192,57,43,0.4)', line_width=1,
                                  annotation_text=f"  ↓ ${s['price']:,}",
                                  annotation_font_size=9, annotation_font_color=C_RED,
                                  annotation_position="right")

            fig.update_layout(
                height=320, template="plotly_dark",
                margin=dict(l=10, r=90, t=10, b=20),
                legend=dict(font_size=10, orientation="h", x=0, y=1.12, bgcolor='rgba(0,0,0,0)'),
                xaxis=dict(showgrid=False),
                yaxis=dict(gridcolor='rgba(255,255,255,0.05)', tickprefix='$'),
                plot_bgcolor='rgba(0,0,0,0)', paper_bgcolor='rgba(0,0,0,0)',
            )
            st.plotly_chart(fig, use_container_width=True)

            # Drawdown chart
            rolling_max = df_daily['close'].cummax()
            dd_series   = (df_daily['close'] - rolling_max) / rolling_max * 100
            fig_dd = go.Figure()
            fig_dd.add_trace(go.Scatter(
                x=df_daily.index, y=dd_series,
                fill='tozeroy', fillcolor='rgba(192,57,43,0.1)',
                line=dict(color=C_RED, width=1), name='DD from ATH'
            ))
            fig_dd.update_layout(
                height=110, template="plotly_dark",
                margin=dict(l=10, r=90, t=4, b=15), showlegend=False,
                xaxis=dict(showgrid=False),
                yaxis=dict(showgrid=False, ticksuffix='%', side='right'),
                plot_bgcolor='rgba(0,0,0,0)', paper_bgcolor='rgba(0,0,0,0)',
            )
            st.plotly_chart(fig_dd, use_container_width=True)
            updated = datetime.now().strftime("%H:%M UTC")
            st.caption(f"Drawdown from ATH ({dd_from_ath:.1f}%) · 365-day daily candles · updated {updated}")

        with right_col:
            # Signal card
            if recs:
                sig      = recs['signal']
                conf     = recs['confidence']
                sig_color = C_BLUE if sig == 'BUY' else C_RED if sig == 'SELL' else C_SLATE
                card(
                    f"<div style='display:flex;justify-content:space-between;align-items:center;margin-bottom:8px'>"
                    f"<span style='font-size:0.65rem;text-transform:uppercase;letter-spacing:0.07em;color:{C_LIGHT}'>Short-term Signal</span>"
                    f"{pill(sig, sig_color)}</div>"
                    f"<div style='font-size:0.78rem;color:{C_LIGHT};margin-bottom:2px'>Confidence</div>"
                    f"<div style='font-size:1.3rem;font-weight:700;margin-bottom:2px'>{conf}%</div>"
                    f"{prob_bar(conf, sig_color, 4)}"
                    f"<div style='font-size:0.78rem;color:{C_LIGHT};margin-top:8px'>"
                    f"Trend: {trend.get('trend','—')} · {trend.get('strength','—')}</div>"
                )

                reasons_html = "".join([
                    f"<div style='padding:4px 0;border-bottom:1px solid rgba(255,255,255,0.05)'>"
                    f"<span style='color:{_reason_dot(r)};font-size:0.9rem'>›</span>"
                    f"&nbsp;<span style='font-size:0.8rem;color:rgba(255,255,255,0.82)'>{r}</span></div>"
                    for r in recs['reasoning'][:5]
                ])
                card(
                    f"<div style='font-size:0.65rem;text-transform:uppercase;letter-spacing:0.07em;"
                    f"color:{C_LIGHT};margin-bottom:6px'>Signal Drivers</div>{reasons_html}"
                )

            # Cycle summary card
            phase_color = C_RED if cycle['past_avg_peak'] else C_BLUE
            phase_text  = "Past avg peak" if cycle['past_avg_peak'] else "Pre-peak window"
            avg_peak    = cycle['avg_peak_days_post_halving']
            days_ph     = cycle['days_since_halving']
            card(
                f"<div style='font-size:0.65rem;text-transform:uppercase;letter-spacing:0.07em;"
                f"color:{C_LIGHT};margin-bottom:8px'>Halving Cycle</div>"
                + "".join([
                    f"<div style='display:flex;justify-content:space-between;padding:4px 0;"
                    f"border-bottom:1px solid rgba(255,255,255,0.05)'>"
                    f"<span style='color:{C_LIGHT};font-size:0.8rem'>{lbl}</span>"
                    f"<span style='font-size:0.8rem;font-weight:600;color:{vc}'>{val}</span></div>"
                    for lbl, val, vc in [
                        ("Phase", phase_text, phase_color),
                        ("Days post-halving", str(days_ph), "#fff"),
                        ("Avg hist. peak at", f"~{avg_peak} days", "#fff"),
                        ("Next halving", "~Mar 2028", "#fff"),
                    ]
                ])
            )

        # ── Price scenarios ───────────────────────────────────────────────
        st.markdown("<hr>", unsafe_allow_html=True)
        section_label("Price Scenarios")
        st.caption(
            "Auto-derived from Fibonacci levels, moving averages and historical BTC cycle data. "
            "Probabilities are cycle-adjusted historical frequencies — not forecasts."
        )

        # Upside table — always shown
        if is_bull:
            up_header = f"↑ Upside Targets &nbsp;<span style='color:{C_SLATE};font-weight:400;font-size:0.75rem'>— {outlook['label']} regime: primary direction</span>"
        else:
            up_header = f"↑ Upside Potential &nbsp;<span style='color:{C_SLATE};font-weight:400;font-size:0.75rem'>— secondary in current regime</span>"
        st.markdown(
            f"<p style='font-size:0.85rem;font-weight:700;color:{C_BLUE};margin:0.5rem 0 6px'>{up_header}</p>",
            unsafe_allow_html=True
        )
        scenario_table(upside_scen_top, 'up')

        # Clear visual spacing between the two tables
        st.markdown("<div style='height:24px'></div>", unsafe_allow_html=True)

        # Downside table — always shown
        if not is_bull:
            dn_header = f"↓ Downside Risks &nbsp;<span style='color:{C_SLATE};font-weight:400;font-size:0.75rem'>— {outlook['label']} regime: primary direction</span>"
        else:
            dn_header = f"↓ Downside Risks &nbsp;<span style='color:{C_SLATE};font-weight:400;font-size:0.75rem'>— risks even in bullish conditions</span>"
        st.markdown(
            f"<p style='font-size:0.85rem;font-weight:700;color:{C_RED};margin:0.5rem 0 6px'>{dn_header}</p>",
            unsafe_allow_html=True
        )
        scenario_table(downside_scen_top, 'down')

        st.caption("Not financial advice.")

    # ══════════════════════════════════════════════════════════════════════
    with tab_cy:
        section_label("The Bitcoin Halving Cycle — Why It Matters")

        # Explanation box
        card(
            f"<div style='font-size:0.85rem;line-height:1.6;color:rgba(255,255,255,0.82)'>"
            f"<b style='color:#fff'>What is a Bitcoin halving?</b><br>"
            f"Every ~4 years (~210,000 blocks), the reward miners receive for validating transactions is cut in half. "
            f"This reduces the rate of new Bitcoin entering circulation. The most recent halving was on <b>April 19, 2024</b> — "
            f"the reward dropped from 6.25 BTC to 3.125 BTC per block.<br><br>"
            f"<b style='color:#fff'>Why does the day count matter?</b><br>"
            f"Historically, Bitcoin has followed a consistent pattern: price tends to accelerate after each halving "
            f"as supply tightens, reaching a peak roughly <b>12–18 months later</b>, then entering a prolonged bear market. "
            f"Tracking where we are in this cycle helps assess whether we are likely approaching a market peak "
            f"(caution zone) or still in the expansion phase (opportunity zone).<br><br>"
            f"<b style='color:#fff'>Current position:</b> We are <b>{cycle['days_since_halving']} days</b> post-halving. "
            f"The historical average peak has occurred at ~{cycle['avg_peak_days_post_halving']} days. "
            f"{'⚠️ We have passed this window — elevated risk.' if cycle['past_avg_peak'] else '📈 Still within the typical pre-peak expansion window.'}"
            f"</div>"
        )

        fig_cy = go.Figure()
        if len(df_daily) >= 200:
            ma200 = df_daily['close'].rolling(200).mean()
            fig_cy.add_trace(go.Scatter(x=df_daily.index, y=ma200,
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
            height=350, template="plotly_dark",
            margin=dict(l=10, r=20, t=10, b=20),
            yaxis_type="log", yaxis_title="Price — log scale",
            xaxis=dict(showgrid=False),
            yaxis=dict(gridcolor='rgba(255,255,255,0.05)', tickprefix='$'),
            plot_bgcolor='rgba(0,0,0,0)', paper_bgcolor='rgba(0,0,0,0)',
            legend=dict(font_size=10, orientation="h", x=0, y=1.1, bgcolor='rgba(0,0,0,0)')
        )
        st.plotly_chart(fig_cy, use_container_width=True)
        st.caption("Log scale normalises the very different price magnitudes across cycles, making percentage moves comparable.")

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

        with cy2:
            section_label("Key Price Levels")
            lvl_items = [
                ('200-Day MA',   support_levels.get('200d_ma')),
                ('50-Day MA',    support_levels.get('50w_ma')),
                ('ATH in data',  support_levels.get('ath_in_data')),
            ]
            lvl_html = ""
            for lbl, val in lvl_items:
                if val:
                    dist = (val - current_price) / current_price * 100
                    dc   = C_BLUE if dist > 0 else C_RED
                    lvl_html += (
                        f"<div style='display:flex;justify-content:space-between;padding:6px 0;"
                        f"border-bottom:1px solid rgba(255,255,255,0.05)'>"
                        f"<span style='color:{C_LIGHT};font-size:0.82rem'>{lbl}</span>"
                        f"<span style='font-size:0.82rem;font-weight:600'>${val:,.0f}"
                        f"&nbsp;<span style='color:{dc};font-size:0.75rem'>{dist:+.1f}%</span></span>"
                        f"</div>"
                    )
            card(lvl_html or f"<span style='color:{C_SLATE}'>Insufficient data</span>")

    # ══════════════════════════════════════════════════════════════════════
    with tab_tech:
        if df_recent is None:
            st.warning("Recent hourly data unavailable.")
        else:
            tc = st.columns(6)
            for i, (lbl, val) in enumerate([
                ("RSI (14)",    f"{trend.get('rsi','—')}"),
                ("Stoch %K",    f"{trend.get('stoch_k','—')}"),
                ("MACD Cross",  trend.get('macd_cross','—')),
                ("BB Position", f"{trend.get('bb_pct','—')}%"),
                ("Vol Surge",   "Yes" if trend.get('vol_surge') else "No"),
                ("ADX",         f"{df_recent['ADX'].iloc[-1]:.0f}"),
            ]):
                tc[i].metric(lbl, val)

            fib = df_recent.attrs.get('fib_levels', {})
            fig2 = make_subplots(rows=3, cols=1, shared_xaxes=True,
                                 vertical_spacing=0.03, row_heights=[0.55, 0.25, 0.2],
                                 subplot_titles=("Price · Bollinger Bands · SMAs", "MACD", "RSI · Stochastic"))

            fig2.add_trace(go.Candlestick(x=df_recent.index, open=df_recent['open'],
                high=df_recent['high'], low=df_recent['low'], close=df_recent['close'],
                name='Price', increasing_line_color=C_BLUE, decreasing_line_color=C_RED), row=1, col=1)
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
                    fig2.add_hline(y=val, line_dash='dot', line_color='rgba(255,255,255,0.12)',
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
        # Fear & Greed — compact value card only, then news underneath
        fg_col, poly_col = st.columns([1, 1.8])

        with fg_col:
            section_label("Fear & Greed Index")
            if fear_greed:
                val = fear_greed['value']
                lbl = fear_greed['label']
                fc  = (C_RED if val < 25 else '#D97706' if val < 45
                       else C_SLATE if val < 55 else C_BLUE if val < 75 else '#1A78C2')
                card(
                    f"<div style='display:flex;align-items:center;gap:16px;padding:6px 0'>"
                    f"<div style='text-align:center;min-width:60px'>"
                    f"<div style='font-size:2rem;font-weight:700;color:{fc};font-variant-numeric:tabular-nums'>{val}</div>"
                    f"<div style='color:{C_LIGHT};font-size:0.75rem;margin-top:2px'>{lbl}</div>"
                    f"</div>"
                    f"<div style='flex:1'>"
                    f"{prob_bar(val, fc, 5)}"
                    f"<div style='display:flex;justify-content:space-between;margin-top:4px'>"
                    f"<span style='font-size:0.65rem;color:{C_RED}'>Fear</span>"
                    f"<span style='font-size:0.65rem;color:{C_BLUE}'>Greed</span></div>"
                    f"<div style='font-size:0.75rem;color:{C_LIGHT};margin-top:8px;line-height:1.4'>"
                    f"Extreme Fear historically marks long-term buy zones. "
                    f"Extreme Greed often precedes corrections.</div>"
                    f"</div></div>"
                )

            section_label("News Sentiment")
            if macro_sentiment:
                articles   = macro_sentiment.get('news_articles', [])
                news_score = macro_sentiment.get('news_score', 0)
                if articles:
                    sc = C_BLUE if news_score > 0.1 else (C_RED if news_score < -0.1 else C_SLATE)
                    sl = 'Positive' if news_score > 0.1 else ('Negative' if news_score < -0.1 else 'Neutral')
                    st.markdown(
                        f"{pill(sl, sc)}&nbsp;"
                        f"<span style='font-size:0.78rem;color:{C_LIGHT}'>{news_score:+.3f} · {len(articles)} articles</span>",
                        unsafe_allow_html=True
                    )
                    news_html = "".join([
                        f"<div style='padding:5px 0;border-bottom:1px solid rgba(255,255,255,0.05)'>"
                        f"<span style='display:inline-block;width:6px;height:6px;border-radius:50%;"
                        f"background:{C_BLUE if a['sentiment'] > 0.1 else C_RED if a['sentiment'] < -0.1 else C_SLATE};"
                        f"margin-right:7px;vertical-align:middle'></span>"
                        f"<a href='{a['url']}' target='_blank' "
                        f"style='color:rgba(255,255,255,0.82);font-size:0.82rem;text-decoration:none'>{a['title']}</a>"
                        f"<div style='margin-left:13px;font-size:0.7rem;color:{C_LIGHT}'>{a['source']} · {a['published']}</div>"
                        f"</div>"
                        for a in articles[:7]
                    ])
                    card(news_html)
                else:
                    st.info("No articles found.")

        with poly_col:
            section_label("Polymarket — Prediction Markets")
            if macro_sentiment:
                poly_markets = macro_sentiment.get('poly_markets', [])
                poly_score   = macro_sentiment.get('polymarket_score')
                if poly_markets:
                    if poly_score is not None:
                        psc = C_BLUE if poly_score > 55 else (C_RED if poly_score < 45 else C_SLATE)
                        st.markdown(
                            f"{pill(f'{poly_score:.0f}% avg YES', psc)}&nbsp;"
                            f"<span style='font-size:0.78rem;color:{C_LIGHT}'>{len(poly_markets)} markets</span>",
                            unsafe_allow_html=True
                        )
                    for mkt in poly_markets:
                        prob     = mkt.get('prob_yes')
                        prob_str = f"{prob:.0f}%" if prob is not None else "—"
                        p_color  = C_BLUE if (prob or 0) > 55 else (C_RED if (prob or 0) < 45 else C_SLATE)
                        card(
                            f"<div style='display:flex;justify-content:space-between;align-items:flex-start'>"
                            f"<a href='{mkt['url']}' target='_blank' "
                            f"style='color:rgba(255,255,255,0.85);font-size:0.82rem;text-decoration:none;"
                            f"flex:1;margin-right:10px'>{mkt['question']}</a>"
                            f"<span style='font-size:1rem;font-weight:700;color:{p_color};white-space:nowrap'>{prob_str}</span>"
                            f"</div>"
                            f"<div style='font-size:0.7rem;color:{C_LIGHT};margin-top:4px'>Expires {mkt['end_date']}</div>"
                            f"{prob_bar(prob or 0, p_color, 3)}"
                        )
                else:
                    st.info(f"No active Polymarket markets for {coin}.")

    # ══════════════════════════════════════════════════════════════════════
    with tab_gloss:
        section_label("Indicator Glossary")
        glossary = [
            ("RSI — Relative Strength Index",
             "Momentum oscillator (0–100) measuring speed of price changes over 14 periods. "
             "**<30** = oversold (potential bounce); **>70** = overbought (potential pullback). "
             "Formula: RSI = 100 − 100/(1 + avg_gain/avg_loss)."),
            ("MACD — Moving Average Convergence/Divergence",
             "12-period EMA minus 26-period EMA. A 9-period EMA (signal line) is overlaid. "
             "**Bullish cross** = MACD crosses above signal. **Bearish cross** = crosses below. "
             "Histogram shows the gap between MACD and signal — widening = strengthening momentum."),
            ("ADX — Average Directional Index",
             "Trend strength indicator (0–100). **<20** = ranging/weak; **20–40** = moderate trend; **>40** = strong trend. "
             "Tells you HOW STRONGLY price is trending, not in which direction. Used with DI+ / DI− for direction."),
            ("Bollinger Bands (BB)",
             "Volatility envelope: 2 standard deviations above/below a 20-period SMA. "
             "Price at lower band → possible oversold. At upper band → possible overbought. "
             "**BB Position (%)**: 0% = lower band, 100% = upper band, 50% = midline."),
            ("SMA / EMA — Moving Averages",
             "SMA = simple average of closing prices over N periods (equal weight). "
             "EMA = exponential average weighting recent prices more heavily. "
             "Used to identify trend direction. SMA 20 > SMA 50 = short-term uptrend."),
            ("Stochastic Oscillator (%K)",
             "Compares close to the N-period high-low range. **<20** = oversold; **>80** = overbought. "
             "%D is a 3-period SMA of %K. Crossover of %K above %D in the oversold zone is a buy signal."),
            ("ATR — Average True Range",
             "Average of True Range (max of high−low, |high−prev close|, |low−prev close|) over 14 periods. "
             "Higher ATR = more daily volatility. Useful for sizing stop-losses proportionally."),
            ("OBV — On Balance Volume",
             "Cumulative volume indicator. Adds volume on up-days, subtracts on down-days. "
             "Rising OBV = accumulation. Falling OBV = distribution. "
             "Divergence between OBV trend and price trend often precedes reversals."),
            ("Fear & Greed Index",
             "Composite index (0–100) from alternative.me combining volatility, volume, social media, "
             "dominance and search trends. **0–24** Extreme Fear · **25–44** Fear · **45–55** Neutral · "
             "**56–74** Greed · **75–100** Extreme Greed. Extreme Fear historically = good long-term entry zones."),
            ("Fibonacci Retracements",
             "Horizontal support levels at 23.6%, 38.2%, 50%, 61.8% of a recent price swing (high to low). "
             "Based on mathematical ratios found throughout nature. Price often pauses or reverses near these levels."),
            ("Fibonacci Extensions",
             "Upside projection targets beyond a swing high: 127.2%, 141.4%, 161.8%, 200% of the swing range. "
             "Used to estimate where a rally may find resistance in bull markets."),
            ("DD from ATH — Drawdown from All-Time High",
             "Percentage below the highest price in the dataset. −40% means you're 40% off the peak. "
             "Deep drawdowns in BTC have historically been strong multi-year buying opportunities."),
            ("Halving Cycle & Post-Halving Days",
             "Bitcoin's supply issuance halves every ~4 years. New supply shock historically drives price appreciation "
             "over the following 12–18 months. The day count tracks where we are in this cycle. "
             "Past average peak: ~530 days post-halving. We use this to assess whether we are in the "
             "bull expansion phase or approaching/past the typical cycle peak."),
            ("Probability Estimates",
             "Probabilities in scenario tables come from the historical frequency of similar moves "
             "across all Bitcoin bull/bear cycles (intra-bull corrections: −29% to −56%; "
             "bear markets: −77% to −93%; bull runs: +30% to +280%). "
             "They are adjusted up/down based on current cycle position. Statistical estimates only."),
            ("Synthesised Outlook",
             "A single directional view combining: technical signal + confidence, "
             "Fear & Greed reading, halving cycle position (pre/post peak), and macro news sentiment score. "
             "Scores range from Strongly Bearish to Strongly Bullish across a −5 to +5 scale."),
        ]
        for title, desc in glossary:
            with st.expander(title):
                st.markdown(desc)


if __name__ == "__main__":
    main()
