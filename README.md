# Cryptospeculators

A long-term crypto investment analysis tool designed to answer one question:
**"Should I buy now, or wait for a dip?"**

It combines halving cycle analysis, technical indicators, macro news sentiment,
Polymarket prediction markets, and Fear & Greed data to produce regime-aware
price scenarios and a synthesised directional outlook.

---

## Architecture

```
crypto_analyzer.py          Main Streamlit app — layout, UI, data orchestration
utils/
  data_fetcher.py           CryptoCompare API — daily (histoday) & hourly (histohour) OHLCV
  technical_analysis.py     Indicator suite: RSI, MACD, BB, ADX, Stochastic, ATR, OBV, Fibonacci
  recommendations.py        Signal engine — aggregates indicators into BUY/HOLD/SELL + confidence
  cycle_analysis.py         Halving cycle position, upside/downside price scenarios, support levels
  macro_signals.py          News sentiment (CryptoCompare) + Polymarket prediction markets
  fear_greed.py             Fear & Greed index (alternative.me)
.streamlit/
  config.toml               Server config (port 5000, dark theme)
pyproject.toml              Python dependencies (managed by uv)
```

### Data flow

```
CryptoCompare API ──► data_fetcher ──► technical_analysis ──► recommendations
                                  └──► cycle_analysis ──────► price scenarios
alternative.me ───────────────────────────────────────────► fear_greed
CryptoCompare News + Polymarket ──► macro_signals
                                                     └──► compute_price_outlook
                                                               │
                                                      Top-bar summary cards
                                                      (Price · HP Move · Outlook)
```

### Key design decisions

- **No sidebar** — all controls live in the top strip: coin tile (LHS) + three summary cards
- **Regime-aware scenarios** — in a bullish regime, upside targets are shown first; downside risks are always visible below
- **5-minute cache** — all data is cached with `@st.cache_data(ttl=300)`; the Refresh button clears it on demand
- **Long-term investor framing** — short-term signals are contextual only; the primary view is cycle position and multi-month price scenarios
- **No RAG colours** — palette is blue / slate / muted-red only (`#4A90D9`, `#6B7280`, `#C0392B`)

---

## Dependencies

Managed via `pyproject.toml` using [uv](https://github.com/astral-sh/uv).

| Package | Purpose |
|---------|---------|
| `streamlit >= 1.42` | Web UI framework |
| `plotly >= 6.0` | Interactive charts (price, drawdown, technicals) |
| `pandas >= 2.2` | Data manipulation and time-series handling |
| `numpy >= 2.2` | Numerical calculations (indicators, Fibonacci levels) |
| `requests >= 2.32` | HTTP calls to CryptoCompare, alternative.me, Polymarket |
| `openai >= 1.61` | Available (integrated) — not used in current version |

All packages are pinned in `uv.lock`.

---

## Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `CRYPTOCOMPARE_API_KEY` | **Yes** | API key from [CryptoCompare](https://www.cryptocompare.com/). Used for OHLCV price data and news articles. Free tier is sufficient. |

No other secrets are required. The Fear & Greed index (alternative.me) and
Polymarket (gamma-api.polymarket.com) are accessed without authentication.

### Getting a CryptoCompare API key

1. Register at https://www.cryptocompare.com/
2. Go to **Account → API Keys → Create new key**
3. Set `CRYPTOCOMPARE_API_KEY` in your environment (see below)

---

## How to Run Locally

### Prerequisites

- Python 3.11+
- [uv](https://github.com/astral-sh/uv) (recommended) **or** pip

### 1. Clone the repository

```bash
git clone <repo-url>
cd cryptospeculators
```

### 2. Install dependencies

With **uv** (recommended — uses the pinned lockfile):

```bash
uv sync
```

With **pip**:

```bash
pip install streamlit plotly pandas numpy requests openai
```

### 3. Set your API key

```bash
export CRYPTOCOMPARE_API_KEY=your_key_here
```

Or create a `.env` file and load it before running — Streamlit does not
auto-load `.env` files, so either export the variable in your shell or use
a tool like `direnv`.

### 4. Run the app

```bash
streamlit run crypto_analyzer.py --server.port 5000
```

Then open http://localhost:5000 in your browser.

### Optional: change the port

```bash
streamlit run crypto_analyzer.py --server.port 8501
```

---

## API Rate Limits

| Endpoint | Limit applied |
|----------|--------------|
| `histoday` | Max 365 days per request |
| `histohour` | Max 2,000 points (~83 days at 1h resolution) |
| News API | 7 articles shown; sentiment scored on title + body |

Responses are cached for 5 minutes in memory. The **↻ Refresh** button forces
a fresh fetch.

---

## Supported Coins

BTC · ETH · BNB · ADA · DOT · XRP · DOGE · USDT · SOL · MATIC

Halving cycle analysis and historical drawdown benchmarks are calibrated for
**Bitcoin only**. The same technical indicators and scenario framework apply
to all coins, but cycle-position logic reflects BTC's 4-year halving schedule.

---

## Disclaimer

This tool is for informational and educational purposes only.
Nothing here constitutes financial advice. Probabilities shown in scenario
tables are historical frequencies, not forecasts.
