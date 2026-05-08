# Property Finder

UK real estate search aggregator with bespoke filters not available on standard portals.

## Features

- **Multi-source search** — Rightmove + Zoopla run concurrently, deduplicated by address
- **Floor area filter** — uses official EPC Open Data (not agent estimates)
- **Ground floor width analysis** — OpenAI Vision reads floorplan images to flag narrow corridor layouts
- **School proximity** — walking distance to nearest Ofsted Good or Outstanding school (DfE data)
- **Land Registry price/sqm** — for any property, fetch comparable sales and calculate median £/sqm for the road

## Setup

```bash
pip install -e .
# or with uv:
uv sync
```

## Environment Variables

```
EPC_API_KEY=...       # Free from epc.opendatacommunities.org (register for API access)
OPENAI_API_KEY=...    # Required for floorplan width analysis only
```

Get your free EPC API key at: https://epc.opendatacommunities.org/

## Run

```bash
streamlit run app.py
```

App runs on http://localhost:5001

## Notes

- Rightmove/Zoopla scraping is for personal use only
- EPC covers ~85% of UK homes; newer builds may be missing
- Land Registry data lags ~2-3 months behind actual sales
- Floorplan width analysis requires `OPENAI_API_KEY` and uses `gpt-4o`
