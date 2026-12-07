# WoW Forever AH Crafting Profit Dashboard

A local [Streamlit](https://streamlit.io) dashboard that finds profitable profession crafts on the
**World of Warcraft: Forever** auction house, using real prices and 30-day history.

Data by [Umbral Market](https://umbralmarket.com/forever) (free API, no key). Not affiliated with Blizzard.

## What it does

- Pick market (EU/US, any realm type and faction), profession and current skill. Recipes above your skill show under Future opportunities; learned recipes that still give skill-ups under Level profession.
- Hard filters: budget, skill, recipe access and a minimum profit margin. Sales volume, price history, supply, price-drop resistance and lost deposits are risk warnings (Risks column, ⚠️), never exclusions.
- Conservative by design:
  - sells at the *lower* of the current lowest buyout and the historical level, so price spikes don't fool it;
  - subtracts estimated lost deposits when the vendor price is known;
  - never recommends a craft when a current price is missing (unknown is never treated as zero).
- Tabs: **Craft now**, **Learn recipes**, **Level profession**, **Future opportunities**, **Risky**, **All / Search**, **Price Alerts**. The page opens on the first non-empty tab.
- Ranked by **Profit/day (est.)**; the grid shows 8 columns in gold (`0.27 g` = 27 silver), with a "More columns" switch.
- Recipe access (trainer, AH, reputation, bind-on-pickup, specialisation) is read from the recipe item's tooltip. Plans count as craftable only once marked learned (click the recipe row, switch on "I have learned this plan"); until then they are in Learn recipes (🔒 when they need a reputation or come from an unknown source).
- Click a recipe for a Price & supply chart, profit at the TSM average sale price, material costs vs. usual price, a shopping list, how to get the recipe and a plain-English "why not recommended".
- **Price alerts**: watch materials and get a banner when they drop to your target.
- Presets (Strict / Balanced / Relaxed; "Custom" once you edit a filter), character profiles, automatic local settings save.

## Run it (Windows)

Needs Python 3.10+. Double-click `start.bat`. It creates a `.venv`, installs `requirements.txt` and opens the dashboard at http://localhost:8501.

Manual:

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m streamlit run app.py
```

## Command line

```powershell
python craft_analyzer.py --house 113 --skill 155 --max-skill 225 --budget 50 --unlocked "Nightclaw Druids"
```

The CLI defaults are the **Strict** preset (30% margin, 5 sales/day, 80% of days, 20% drop) and it says so in its output. For the app's Balanced results add `--min-roi 0.15 --min-sales 2 --min-profit-days 0.6 --price-drop 0.1`.

`craft_analyzer.py` holds all API and profit logic; `app.py` is only the UI.

## Tests

```powershell
python -m unittest test_craft_analyzer      # profit maths and recipe access (tooltip fixtures, no network)
python test_app.py                          # headless UI smoke test (uses a temp settings file)
```

## Caveats

- **Sales/day per auction house come from [Forever AH](https://forever-ah.com)** (bought or cancelled auctions, so an upper estimate), falling back to TSM regional averages when it has no figure or is unreachable.
- Deposit rate and market capture are **assumptions** (adjustable under Assumptions); income figures are not predictions.
- The API gives a recipe item's binding and reputation requirement, but not whether it drops or is sold, by whom, or for how much. Those show as unknown unless `recipe_sources.json` names a source (with a link); AH absence is never taken as a source.
- Trainer recipes have no exact skill requirement in the API, only an upper bound.
- Alerts only appear while the page is open.

## API etiquette

Prices come from the Umbral Market API. The tool makes one request per endpoint per run, caches for an hour (the data updates hourly), sends a descriptive User-Agent, and shows the required "Data by Umbral Market" credit.

## Public hosting (Streamlit Community Cloud, free)

1. Go to https://share.streamlit.io, sign in with GitHub and choose **Create app**.
2. Repository `MarioZitko/Wow-forever-Ah-crafting`, branch `main`, main file `app.py`.
3. Under *Advanced settings* pick Python 3.12 or newer and deploy. You get a public `*.streamlit.app` link.

Hosted mode is automatic: without `CRAFT_LOCAL=1` (set only by `start.bat`) the app never writes settings to disk, so visitors cannot see each other's data. Visitors keep settings and alerts for their browser session and can use **Export / Import** in the sidebar. The Refresh button is hidden; data refreshes itself hourly. Keep the visible "Data by Umbral Market" and "Sales/day by Forever AH" credits.

Updating: commit and push to `main`; Streamlit Community Cloud redeploys the app by itself within a minute or two. Its disk is wiped on each restart, so the first visit after a restart fetches prices again and loads Forever AH sales in the background.

## Documentation

See the [docs](docs/README.md) folder: architecture, analysis method, data sources, decision log and limitations.
