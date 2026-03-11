import requests
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


def get_fear_greed(limit=30):
    """
    Fetch Fear & Greed Index from alternative.me (free, no auth).
    Returns current value, label, and recent history.
    """
    try:
        url = f"https://api.alternative.me/fng/?limit={limit}"
        resp = requests.get(url, timeout=10)
        if resp.status_code != 200:
            return None
        data = resp.json().get('data', [])
        if not data:
            return None

        current = data[0]
        history = []
        for item in data:
            history.append({
                'date': datetime.fromtimestamp(int(item['timestamp'])).strftime('%Y-%m-%d'),
                'value': int(item['value']),
                'label': item['value_classification'],
            })

        return {
            'value': int(current['value']),
            'label': current['value_classification'],
            'history': history,
        }
    except Exception as e:
        logger.warning(f"Fear & Greed fetch error: {e}")
        return None
