from datetime import datetime, timedelta
import numpy as np

# Bitcoin halving dates and approximate cycle peaks/troughs
HALVINGS = [
    {'date': datetime(2012, 11, 28), 'cycle': 1},
    {'date': datetime(2016, 7, 9),   'cycle': 2},
    {'date': datetime(2020, 5, 11),  'cycle': 3},
    {'date': datetime(2024, 4, 19),  'cycle': 4},
]

# Historical cycle peaks after each halving (approx)
CYCLE_PEAKS = [
    {'halving': 2012, 'peak_days_after': 371,  'peak_price': 1163,  'prev_bear_low': 2},
    {'halving': 2016, 'peak_days_after': 526,  'peak_price': 19891, 'prev_bear_low': 152},
    {'halving': 2020, 'peak_days_after': 546,  'peak_price': 68789, 'prev_bear_low': 3800},
    {'halving': 2024, 'peak_days_after': None, 'peak_price': None,  'prev_bear_low': 15476},
]

# Historical max bear-market drawdowns from cycle peak
HISTORICAL_DRAWDOWNS = [-0.934, -0.838, -0.773]  # 2013->2015, 2017->2018, 2021->2022


def get_cycle_position():
    """Return current position in the Bitcoin halving cycle."""
    now = datetime.now()
    last_halving = HALVINGS[-1]['date']
    next_halving = datetime(2028, 3, 15)  # approximate

    days_since_halving = (now - last_halving).days
    days_to_next_halving = (next_halving - now).days
    cycle_progress = days_since_halving / (days_since_halving + days_to_next_halving)

    # Historical average: peak at ~530 days post-halving
    avg_peak_days = int(np.mean([c['peak_days_after'] for c in CYCLE_PEAKS[:-1]]))
    days_to_avg_peak = avg_peak_days - days_since_halving

    return {
        'last_halving': last_halving,
        'next_halving': next_halving,
        'days_since_halving': days_since_halving,
        'days_to_next_halving': days_to_next_halving,
        'cycle_progress_pct': round(cycle_progress * 100, 1),
        'avg_peak_days_post_halving': avg_peak_days,
        'days_to_avg_historical_peak': days_to_avg_peak,
        'past_avg_peak': days_to_avg_peak < 0,
        'peak_phase': days_since_halving > 400 and days_since_halving < 700,
    }


def analyze_drawdown_probability(current_price, target_dip=50000):
    """
    Estimate probability of BTC hitting a target dip price based on
    historical cycle drawdown patterns.
    """
    pct_drop_needed = (target_dip - current_price) / current_price  # negative

    # Historical intra-bull corrections (peak-to-trough within bull markets)
    intra_bull_corrections = [-0.32, -0.54, -0.38, -0.49, -0.56, -0.29, -0.41]
    # Historical bear market drawdowns from ATH
    bear_drawdowns = HISTORICAL_DRAWDOWNS

    # Count how many historical corrections were >= this deep
    all_corrections = intra_bull_corrections + bear_drawdowns
    prob_from_history = sum(1 for c in all_corrections if c <= pct_drop_needed) / len(all_corrections)

    # Estimate if we're in bull continuation vs. topping phase
    cycle = get_cycle_position()
    phase_risk = 0.3 if cycle['past_avg_peak'] else 0.15

    combined_prob = min(0.9, (prob_from_history + phase_risk) / 2)

    return {
        'pct_drop_needed': pct_drop_needed * 100,
        'probability_estimate': round(combined_prob * 100),
        'historical_corrections_count': len(all_corrections),
        'corrections_this_deep': sum(1 for c in all_corrections if c <= pct_drop_needed),
    }


def analyze_risk_reward(current_price, target_buy, target_sell):
    """
    Compare buying now vs. waiting for a dip.
    """
    cycle = get_cycle_position()
    dip_analysis = analyze_drawdown_probability(current_price, target_buy)
    prob_dip = dip_analysis['probability_estimate'] / 100

    # Scenario 1: Buy now
    gain_if_buy_now = (target_sell - current_price) / current_price * 100

    # Scenario 2: Wait for dip
    gain_if_wait = (target_sell - target_buy) / target_buy * 100

    # Risk of waiting: BTC may not dip that far and you miss the run
    prob_no_dip = 1 - prob_dip
    # If BTC goes to target_sell without hitting target_buy, opportunity cost
    opp_cost_if_miss = gain_if_buy_now  # what you would have made buying now

    # Expected value comparison (simplified)
    ev_buy_now = gain_if_buy_now  # certain to get this if you buy now
    ev_wait = prob_dip * gain_if_wait + (1 - prob_dip) * 0  # 0 if you miss it

    return {
        'current_price': current_price,
        'target_buy': target_buy,
        'target_sell': target_sell,
        'gain_if_buy_now_pct': round(gain_if_buy_now, 1),
        'gain_if_dip_and_buy_pct': round(gain_if_wait, 1),
        'prob_dip_pct': dip_analysis['probability_estimate'],
        'prob_no_dip_pct': round(prob_no_dip * 100),
        'ev_buy_now': round(ev_buy_now, 1),
        'ev_wait': round(ev_wait, 1),
        'pct_drop_to_target': round(dip_analysis['pct_drop_needed'], 1),
    }


def compute_downside_scenarios(current_price, df_daily, df_recent=None):
    """
    Auto-derive downside price targets and assign historical probabilities.
    Returns a list of scenario dicts sorted by price (desc).
    """
    scenarios = []
    cycle = get_cycle_position()

    # Base probability adjustments from cycle position
    cycle_adj = 0.10 if cycle['past_avg_peak'] else -0.05

    # Historical intra-bull corrections (peak-to-trough)
    intra_bull = [-0.29, -0.32, -0.38, -0.41, -0.49, -0.54, -0.56]
    bear_market = [-0.773, -0.838, -0.934]
    all_corrections = intra_bull + bear_market

    # 200-day MA from daily data
    if len(df_daily) >= 200:
        ma200 = df_daily['close'].rolling(200).mean().iloc[-1]
        drop_pct = (ma200 - current_price) / current_price * 100
        if drop_pct < -2:
            hist_prob = len([c for c in all_corrections if c <= drop_pct / 100]) / len(all_corrections)
            prob = min(90, max(10, round((hist_prob + cycle_adj) * 100)))
            scenarios.append({'label': '200-Day MA', 'price': round(ma200), 'drop_pct': round(drop_pct, 1),
                               'prob': prob, 'type': 'support'})

    # 50-day MA
    if len(df_daily) >= 50:
        ma50 = df_daily['close'].rolling(50).mean().iloc[-1]
        drop_pct = (ma50 - current_price) / current_price * 100
        if drop_pct < -2:
            hist_prob = len([c for c in all_corrections if c <= drop_pct / 100]) / len(all_corrections)
            prob = min(90, max(10, round((hist_prob + 0.10 + cycle_adj) * 100)))
            scenarios.append({'label': '50-Day MA', 'price': round(ma50), 'drop_pct': round(drop_pct, 1),
                               'prob': prob, 'type': 'support'})

    # Fibonacci levels from recent data or daily
    source_df = df_recent if df_recent is not None and len(df_recent) >= 60 else df_daily
    window = min(60, len(source_df))
    recent_high = source_df['high'].iloc[-window:].max()
    recent_low = source_df['low'].iloc[-window:].min()
    diff = recent_high - recent_low

    for label, frac in [('Fib 23.6%', 0.236), ('Fib 38.2%', 0.382),
                         ('Fib 50.0%', 0.500), ('Fib 61.8%', 0.618)]:
        fib_price = recent_high - frac * diff
        drop_pct = (fib_price - current_price) / current_price * 100
        if drop_pct < -3:
            hist_prob = len([c for c in all_corrections if c <= drop_pct / 100]) / len(all_corrections)
            prob = min(90, max(5, round((hist_prob + cycle_adj) * 100)))
            scenarios.append({'label': label, 'price': round(fib_price), 'drop_pct': round(drop_pct, 1),
                               'prob': prob, 'type': 'fibonacci'})

    # Fixed historical drawdown benchmarks
    for label, frac in [('−29% (avg bull correction)', -0.29),
                         ('−40% (deep bull correction)', -0.40),
                         ('−60% (cycle top correction)', -0.60)]:
        target = current_price * (1 + frac)
        drop_pct = frac * 100
        hist_prob = len([c for c in all_corrections if c <= frac]) / len(all_corrections)
        prob = min(90, max(5, round((hist_prob + cycle_adj) * 100)))
        scenarios.append({'label': label, 'price': round(target), 'drop_pct': round(drop_pct, 1),
                           'prob': prob, 'type': 'historical'})

    # De-duplicate by price proximity (within 3%)
    seen = []
    unique = []
    for s in sorted(scenarios, key=lambda x: x['price'], reverse=True):
        if not any(abs(s['price'] - p) / current_price < 0.03 for p in seen):
            seen.append(s['price'])
            unique.append(s)

    return sorted(unique, key=lambda x: x['price'], reverse=True)


def compute_upside_scenarios(current_price, df_daily, df_recent=None):
    """
    Auto-derive upside price targets with historical probability estimates.
    Returns list of scenario dicts sorted by price (asc).
    """
    scenarios = []
    cycle = get_cycle_position()

    # Cycle adjustment: higher upside probability if pre-peak, lower if past
    cycle_adj = -0.10 if cycle['past_avg_peak'] else 0.10

    # Historical bull run gains within cycles (from mid-cycle, not halving)
    # Estimated from historical data of intra-cycle continuations
    bull_runs = [0.30, 0.45, 0.60, 0.80, 1.10, 1.50, 2.00, 2.80]

    # Fibonacci extensions from recent swing
    source_df = df_recent if df_recent is not None and len(df_recent) >= 60 else df_daily
    window = min(60, len(source_df))
    recent_high = source_df['high'].iloc[-window:].max()
    recent_low = source_df['low'].iloc[-window:].min()
    diff = recent_high - recent_low

    for label, frac in [('Fib Ext. 127.2%', 1.272), ('Fib Ext. 141.4%', 1.414),
                         ('Fib Ext. 161.8%', 1.618), ('Fib Ext. 200%', 2.000)]:
        fib_price = recent_low + frac * diff
        gain_pct = (fib_price - current_price) / current_price * 100
        if gain_pct > 3:
            hist_prob = len([r for r in bull_runs if r >= gain_pct / 100]) / len(bull_runs)
            prob = min(85, max(5, round((hist_prob + cycle_adj) * 100)))
            scenarios.append({'label': label, 'price': round(fib_price), 'gain_pct': round(gain_pct, 1),
                               'prob': prob, 'type': 'fibonacci'})

    # 200-day MA resistance (if above current price)
    if len(df_daily) >= 200:
        ma200 = df_daily['close'].rolling(200).mean().iloc[-1]
        gain_pct = (ma200 - current_price) / current_price * 100
        if gain_pct > 2:
            prob = min(85, max(10, round((0.65 + cycle_adj) * 100)))
            scenarios.append({'label': '200-Day MA', 'price': round(ma200), 'gain_pct': round(gain_pct, 1),
                               'prob': prob, 'type': 'resistance'})

    # Previous ATH level
    prev_ath = df_daily['close'].max()
    if prev_ath > current_price:
        gain_pct = (prev_ath - current_price) / current_price * 100
        if gain_pct > 3:
            prob = min(80, max(10, round((0.55 + cycle_adj) * 100)))
            scenarios.append({'label': 'Previous ATH', 'price': round(prev_ath), 'gain_pct': round(gain_pct, 1),
                               'prob': prob, 'type': 'resistance'})

    # Historical bull run percentage targets
    for label, frac in [('+30% (moderate rally)', 0.30),
                         ('+50% (strong continuation)', 0.50),
                         ('+100% (cycle extension)', 1.00),
                         ('+150% (parabolic phase)', 1.50)]:
        target = current_price * (1 + frac)
        hist_prob = len([r for r in bull_runs if r >= frac]) / len(bull_runs)
        prob = min(85, max(5, round((hist_prob + cycle_adj) * 100)))
        scenarios.append({'label': label, 'price': round(target), 'gain_pct': round(frac * 100, 1),
                           'prob': prob, 'type': 'historical'})

    # De-duplicate by price proximity (within 3%)
    seen = []
    unique = []
    for s in sorted(scenarios, key=lambda x: x['price']):
        if not any(abs(s['price'] - p) / current_price < 0.03 for p in seen):
            seen.append(s['price'])
            unique.append(s)

    return sorted(unique, key=lambda x: x['price'])


def get_long_term_support_levels(df_daily):
    """
    Compute key long-term support levels from daily price data.
    """
    close = df_daily['close']
    levels = {}

    # 200-week MA (if we have enough data; else use what we have)
    if len(close) >= 200 * 7:
        levels['200w_ma'] = close.rolling(200 * 7).mean().iloc[-1]
    elif len(close) >= 200:
        levels['200d_ma'] = close.rolling(200).mean().iloc[-1]

    if len(close) >= 50:
        levels['50w_ma'] = close.rolling(50).mean().iloc[-1] if len(close) >= 50 else None
    if len(close) >= 20:
        levels['20w_ma'] = close.rolling(20).mean().iloc[-1]

    # All-time high from available data
    levels['ath_in_data'] = close.max()
    levels['drawdown_from_ath'] = round((close.iloc[-1] - levels['ath_in_data']) / levels['ath_in_data'] * 100, 1)

    # Historical cycle bear market floor (rough estimate: ~0.8 x last cycle ATH)
    # For cycle 4 starting from ~$69k ATH, bear floor ~$15k-$20k
    levels['prev_cycle_ath'] = 68789
    levels['typical_bear_floor'] = round(levels['prev_cycle_ath'] * 0.25, 0)  # ~80% drawdown from prev ATH

    return levels
