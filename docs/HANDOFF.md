# Handoff: implement docs/PLAN.md

Paste into a new chat: "Implement docs/PLAN.md. Read docs/HANDOFF.md first, then the plan."

## Goal

Implement docs/PLAN.md section 2, in order 2.1 to 2.7. The game is **WoW: Forever**. Data comes from the Umbral
Market API (https://umbralmarket.com/forever/developers). The user plays Horde on EU PvP (house 113), Blacksmithing,
skill 155 with a goal of 225.

## User decisions (do not re-ask)

- Money in **gold** in grids: `NumberColumn(format="%.2f g")` on gold floats. No silver. Text "1g 67s" only in
  cards and the detail panel (`ca.gold`).
- Keep pricing logic: `evaluate()` and the conservative sell price stay unchanged. "Profit at avg sale" is
  information plus a warning icon only.
- Keep it simple: no new dependencies (only `streamlit`), no architecture change. Logic goes in
  `craft_analyzer.py`, UI in `app.py`.
- Never infer a recipe source from AH absence. Unknown stays unknown.
- Tabs: Craft now, Needs access, Risky, All / Search, Price Alerts.

## Facts already established (no need to rediscover)

- Recipe-item tooltip: `ca.fetch(f"item/{id}/tooltip", {"region": r, "house": h}, cache_dir, 24*7, ua, False)`.
  - `meta.binding` is `"ON_ACQUIRE"` (BoP) or `null` (tradable).
  - Lines (`lines[].t`) to parse: `Requires <Faction> - <Rank>`, `Requires <Profession> (N)`, specialisation
    lines (`Requires Armorsmith`, `Weaponsmith`, `Master Swordsmith`, `Master Axesmith`, `Master Hammersmith`) and
    `Classes: X`.
  - Parse only lines **before** the first `{"k": "hr"}`. After it comes the embedded product tooltip, with its own
    "Requires Level N" lines and the `money` line.
  - 7 Blacksmithing recipe items return HTTP 404 (e.g. 227891-227893, 250390-250393). These map to `unknown`.
- Each `/items` row has `sale_rate` and `avg_sale` (TSM regional values). The app does not read them yet;
  `load_data` already keeps the whole row in `cur[id]`.
- `/history` fields are `minp, mkt, med, qty` per day. There is no sales history.
- Skyforged recipes: all of them need Nightclaw Druids (Friendly or Honored), are BoP, and need skill 50 to 60
  (grey at 155). Faction refs and URLs are in PLAN 1 and 2.1 (`recipe_sources.json` example).
- `cache/` is git-ignored and already holds the EU 113 data and about 420 recipe tooltips. Use it for development.

## Environment

- System Python has no streamlit. Use `start.bat` (creates `.venv`), or
  `python -m venv .venv && .venv\Scripts\pip install -r requirements.txt`.
- Tests: `python -m unittest test_craft_analyzer` and `.venv\Scripts\python test_app.py`.
  `test_app.py` uses a temp `CRAFT_SETTINGS`. Never touch the real `settings.json`.
- Manual check: `CRAFT_LOCAL=1`, `streamlit run app.py --server.headless true --server.port 8599`, then open it in
  the browser.

## Done when

- `recipe_access()` has unit tests that use captured tooltip JSON fixtures (Nightclaw Friendly BoP, null binding,
  specialisation, class, 404). They need no network.
- The Craft now tab, with default settings, shows no `rep`, `bop` or `unknown` recipe. Unlocking "Nightclaw Druids"
  moves the Skyforged rows into Craft now.
- The grid has 8 columns in gold `%.2f g`, the header sort is checked as numeric, and the default sort is
  Profit/day.
- The detail panel has the "Price & supply" charts (price lines + avg-sale line, listed-unit bars) and the TSM
  caption.
- The sidebar matches PLAN 2.5. The preset switches to "Custom" when a filter is edited.
- Both test suites pass. Docs are updated per PLAN 2.7, including deleting "Findings so far" and the "DROP/VENDOR"
  wording.
- Commit in logical steps directly on `main`. Do not create branches.
