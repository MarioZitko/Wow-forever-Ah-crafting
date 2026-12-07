# Architecture

## Files

| File | Role |
|---|---|
| `craft_analyzer.py` | All API access, caching, profit maths and a command-line report. No UI code. |
| `app.py` | Streamlit dashboard. Only presentation and settings; calls `craft_analyzer`. |
| `test_craft_analyzer.py` | Unit tests for the profit maths (`unittest`, no extra dependency). |
| `test_app.py` | Headless UI smoke test using Streamlit's `AppTest`. |
| `start.bat` | Windows launcher: creates `.venv`, installs requirements, runs the app. |
| `requirements.txt` | One dependency: `streamlit`. |

The split matters: the same analysis runs from the command line, the dashboard and the tests, so a calculation is fixed in one place.

## Data flow

1. `load_data(cfg)` makes four requests (cached on disk for one hour): `houses`, `items` (current snapshot of one auction house), `recipes` (one profession) and `history` (daily prices of every item in the house, up to 90 days).
2. `analyze(data, cfg)` walks every recipe. For each one it builds a per-day series of product price and reagent cost, then calls `evaluate()` (a pure function) to compute margins and pass/fail checks.
3. Candidates that nearly pass get one extra `tooltip` request to read the vendor sell price, needed for the deposit estimate (cached for 7 days per item).
4. Each recipe gets a tab (Craft Now, Learn Recipes, Level Profession, Risky Crafts or none), a list of flags and a suggested first batch.
5. `app.py` renders the results; clicking a row opens a detail panel built from the same data.

## Caching layers

| Layer | Lifetime | Why |
|---|---|---|
| Disk cache in `cache/` | 1 hour (tooltips 7 days) | Blizzard publishes about once an hour; asking more often returns the same numbers and breaks the API's request etiquette. |
| `st.cache_resource` for loaded data | 1 hour | Avoids re-parsing about 7 MB of JSON on every click. Has a time limit so a long-running server cannot serve stale prices. |
| `st.cache_data` for the analysis | 1 hour, 100 entries | Makes filter changes and row clicks instant. Keyed on the full configuration. |
| `st.fragment` on each table | per interaction | Selecting a row reruns only that tab, not the whole page. |

## Local vs. hosted mode

`CRAFT_LOCAL=1` (set by `start.bat`) enables saving settings and the price-alert watchlist to `settings.json` next to the app. Without it (a public host) nothing is written to disk. Settings then live in the visitor's browser session and can be exported or imported as a JSON file. The Refresh button only exists in local mode, so public visitors cannot trigger extra API requests.

## Tests

- `python -m unittest test_craft_analyzer` covers the profit maths, including the Green Iron Boots regression (a price spike must not make an unprofitable craft look good), missing current prices, unknown deposits and the price-drop test.
- `python test_app.py` runs the real app headlessly: all tabs, the detail panel for several recipes, search, adding a price alert and the hosted mode no-disk-write guarantee. It points `CRAFT_SETTINGS` at a temporary file so it can never touch real settings.
