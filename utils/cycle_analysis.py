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
