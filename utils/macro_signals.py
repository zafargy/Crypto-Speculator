import requests
import os
import logging
import re
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

# Simple keyword-based sentiment weights
BULLISH_WORDS = [
    'surge', 'rally', 'bullish', 'breakout', 'adoption', 'buy', 'gains',
    'rise', 'soar', 'moon', 'all-time high', 'ath', 'institutional', 'etf',
    'approval', 'positive', 'strong', 'growth', 'record', 'upgrade', 'accumulate',
    'partnership', 'launch', 'milestone', 'optimistic', 'recover', 'rebound'
]
BEARISH_WORDS = [
    'crash', 'drop', 'bearish', 'dump', 'sell', 'decline', 'fear', 'hack',
    'ban', 'regulation', 'lawsuit', 'loss', 'scam', 'fraud', 'concern',
    'warning', 'plunge', 'collapse', 'liquidation', 'risk', 'negative',
    'correction', 'overvalued', 'bubble', 'panic', 'uncertainty', 'crackdown'
]

COIN_TAGS = {
    'BTC': ['BTC', 'Bitcoin'],
    'ETH': ['ETH', 'Ethereum'],
    'BNB': ['BNB', 'Binance'],
    'ADA': ['ADA', 'Cardano'],
    'DOT': ['DOT', 'Polkadot'],
    'XRP': ['XRP', 'Ripple'],
    'DOGE': ['DOGE', 'Dogecoin'],
    'SOL': ['SOL', 'Solana'],
    'MATIC': ['MATIC', 'Polygon'],
    'USDT': ['USDT', 'Tether'],
}

POLYMARKET_KEYWORDS = {
    'BTC': ['bitcoin', 'btc'],
    'ETH': ['ethereum', 'eth'],
    'SOL': ['solana', 'sol'],
    'XRP': ['xrp', 'ripple'],
    'DOGE': ['dogecoin', 'doge'],
    'BNB': ['bnb', 'binance'],
    'ADA': ['cardano', 'ada'],
    'DOT': ['polkadot', 'dot'],
    'MATIC': ['polygon', 'matic'],
    'USDT': ['tether', 'usdt'],
}


def _sentiment_score(text):
    """Simple keyword-based sentiment: returns value between -1 and 1"""
    text_lower = text.lower()
    bull = sum(1 for w in BULLISH_WORDS if w in text_lower)
    bear = sum(1 for w in BEARISH_WORDS if w in text_lower)
    total = bull + bear
    if total == 0:
        return 0.0
    return (bull - bear) / total


def get_crypto_news(symbol, max_articles=15):
    """
    Fetch recent crypto news from CryptoCompare News API.
    Returns list of articles with sentiment scores.
    """
    api_key = os.getenv('CRYPTOCOMPARE_API_KEY')
    articles = []
    try:
        tags = COIN_TAGS.get(symbol, [symbol])
        categories = ','.join(tags)

        url = 'https://min-api.cryptocompare.com/data/v2/news/'
        headers = {'authorization': f'Apikey {api_key}'}
        params = {
            'lang': 'EN',
            'categories': categories,
            'sortOrder': 'latest',
        }

        resp = requests.get(url, headers=headers, params=params, timeout=10)
        if resp.status_code != 200:
            logger.warning(f"News API returned {resp.status_code}")
            return articles, 0.0

        data = resp.json()
        items = data.get('Data', [])[:max_articles]

        total_score = 0.0
        for item in items:
            title = item.get('title', '')
            body = item.get('body', '')
            combined = f"{title} {body}"
            score = _sentiment_score(combined)
            total_score += score
            articles.append({
                'title': title,
                'url': item.get('url', ''),
                'source': item.get('source_info', {}).get('name', 'Unknown'),
                'published': datetime.fromtimestamp(item.get('published_on', 0)).strftime('%Y-%m-%d %H:%M'),
                'sentiment': score,
                'sentiment_label': 'Bullish' if score > 0.1 else ('Bearish' if score < -0.1 else 'Neutral'),
            })

        avg_score = total_score / len(items) if items else 0.0
        return articles, avg_score

    except Exception as e:
        logger.warning(f"News fetch error: {e}")
        return articles, 0.0


def get_polymarket_signals(symbol):
    """
    Fetch Polymarket prediction markets related to the coin.
    Returns relevant markets and an aggregated bullish probability score.
    """
    markets = []
    agg_prob = None
    try:
        keywords = POLYMARKET_KEYWORDS.get(symbol, [symbol.lower()])

        url = 'https://gamma-api.polymarket.com/markets'
        params = {
            'closed': 'false',
            'limit': 100,
        }
        resp = requests.get(url, params=params, timeout=10)
        if resp.status_code != 200:
            logger.warning(f"Polymarket API returned {resp.status_code}")
            return markets, agg_prob

        data = resp.json()
        if not isinstance(data, list):
            data = data.get('markets', [])

        probs = []
        for market in data:
            question = market.get('question', '').lower()
            if not any(kw in question for kw in keywords):
                continue

            # Try to get the YES probability
            outcomes_prices = market.get('outcomePrices', '')
            outcomes = market.get('outcomes', '')
            prob = None

            if outcomes_prices and outcomes:
                try:
                    if isinstance(outcomes_prices, str):
                        prices = [float(p) for p in outcomes_prices.strip('[]').replace('"', '').split(',')]
                    else:
                        prices = [float(p) for p in outcomes_prices]

                    if isinstance(outcomes, str):
                        out_list = [o.strip().strip('"') for o in outcomes.strip('[]').split(',')]
                    else:
                        out_list = outcomes

                    for i, out in enumerate(out_list):
                        if 'yes' in out.lower() and i < len(prices):
                            prob = round(prices[i] * 100, 1)
                            probs.append(prices[i])
                except Exception:
                    pass

            end_date = market.get('endDateIso', '') or market.get('endDate', '')
            volume = market.get('volume', 0)

            markets.append({
                'question': market.get('question', ''),
                'prob_yes': prob,
                'end_date': end_date[:10] if end_date else 'N/A',
                'volume': volume,
                'url': f"https://polymarket.com/event/{market.get('slug', '')}",
            })

        if probs:
            agg_prob = round(sum(probs) / len(probs) * 100, 1)

    except Exception as e:
        logger.warning(f"Polymarket fetch error: {e}")

    markets.sort(key=lambda m: m.get('volume', 0) or 0, reverse=True)
    return markets[:8], agg_prob


def get_macro_sentiment(symbol):
    """
    Aggregate macro sentiment from news and Polymarket.
    Returns a dict with combined sentiment info.
    """
    news_articles, news_score = get_crypto_news(symbol)
    poly_markets, poly_score = get_polymarket_signals(symbol)

    return {
        'news_articles': news_articles,
        'news_score': news_score,
        'poly_markets': poly_markets,
        'polymarket_score': poly_score,
    }
