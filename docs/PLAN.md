# Plan: recipe access, daily-profit ranking, readable grid, slimmer sidebar

Status: implemented 2026-12-07 (see decisions 27 to 33). Written after reading all docs and code, running the analysis on the
cached EU PvP Horde data, opening the dashboard in a browser, and a research pass over comparable sites
(forever-ah.com, Umbral Market, timesaver.gg, Saddlebag, Wowhead, Warcraft Tavern, Streamlit docs).

## 1. Audit result

### Profit numbers: keep as they are

Cross-check with WoWFAH (profit per craft, after 5% AH cut) agrees. App figure for Cloudy Skyforged Chainmail is
5282 copper = 52s 83c, WoWFAH says 64s. Wristguards match (29s / 29s). The one large gap, Cloudy Skyforged Chain
(28s vs 73s), is the intended effect of `cons_sell = min(current, historical)` and is already flagged volatile.
No concrete pricing bug found. `evaluate()` stays untouched.

### Listing price vs actual sale price: a second risk

The `items` payload carries TSM `avg_sale` (average price items actually sold at, regional) and `sale_rate`
(share of listings that sell). The app reads neither. All 12 recipes passing Balanced on 2026-12-07, re-priced at
`avg_sale` with the same cost and deposit:

| Recipe | Profit at conservative price | Profit at TSM avg sale | sale_rate |
|---|---|---|---|
| Shining Mithril Pauldrons | 1g 67s | 0g 97s | 0.38 |
| Cloudy Skyforged Wristguards | 0g 27s | 0g 25s | 0.40 |
| Azure Skyforged Wristguards | 0g 28s | 0g 16s | 0.51 |
| Mithril Stiletto | 1g 06s | -0g 10s | 0.25 |
| Golden Scale Gauntlets | 0g 13s | -0g 17s | 0.44 |
| Cloudy Skyforged Chainmail | 0g 52s | 0g 02s | 0.23 |
| Shining Mithril Boots | 0g 70s | 0g 22s | 0.41 |
| Azure Skyforged Chain | 0g 30s | 0g 08s | 0.25 |
| Cloudy Skyforged Gauntlets | 0g 20s | 0g 07s | 0.25 |
| Azure Skyforged Greaves | 0g 26s | 0g 00s | 0.27 |
| Azure Skyforged Gauntlets | 0g 20s | -0g 01s | 0.30 |

`avg_sale` is a regional figure across all houses, so it is not the price on EU PvP Horde. But it says listing
prices (`mkt`, which WoWFAH also uses) overstate what sells. Also `sale_rate` 0.25 means about 3 failed listings per
sale, while the deposit model assumes 1. Deposits are tiny at this level, so the money effect is small.

Proposal, no change to `evaluate()` defaults: show "Profit at avg sale" in the detail panel and the "More columns"
view, and add a warning icon when it is <= 0. Decide
after a week of use whether to make it part of the conservative price (`min(current, historical, avg_sale)`).

### Recipe access: the real defect

The app calls every recipe item that is not on the AH "DROP/VENDOR recipe (not on AH)". Evidence from the payloads:

- `recipes` payload has only `taught_by`, `skill`, `yellow`, `grey`. Nothing about source. Correct, as documented.
- The `item/{id}/tooltip` payload of the recipe item, which the app already knows how to fetch, has more than the docs
  claim. Checked on all 417 reachable Blacksmithing recipe items:
  - `meta.binding`: `ON_ACQUIRE` (bind on pickup) on 288, `null` (tradable) on 129.
  - A line `Requires <Faction> - <Rank>` on 52 items, 9 factions (Nightclaw Druids, Thorium Brotherhood, Cenarion
    Circle, Argent Dawn, Zandalar Tribe, Timbermaw Hold, Earthen Ring, Kirin Tor, Hydraxian Waterlords).
  - Specialisation lines (`Requires Armorsmith`, `Master Swordsmith`, ...) and `Classes: Paladin` lines.
  - 7 items answer 404 (no tooltip), which must show as unknown.
- Not in any payload: vendor name, vendor price, zone/coordinates, drop vs vendor, Horde/Alliance restriction, and
  anything about paid Skyborne packs. These cannot be inferred from AH absence and must not be.

Checked on outside sites (research pass, 2026-12-07):

- Confirmed: vendor Vayn Moongaze, Zephras Isle, about 63.8, 36.0
  ([Wowhead NPC](https://www.wowhead.com/forever/npc=254151/vayn-moongaze)). He sells 12 Skyforged plans, all BoP.
  Chain, Wristguards, Gauntlets and Greaves need Friendly. Chainmail and Legguards need Honored.
- Confirmed: the Nightclaw Druids faction is neutral. Its quests need a Skyborne Heroic or Epic pack, or the Warcraft
  Forever Collection, on the account. That is an account gate, not a race or faction gate
  ([Wowhead guide](https://www.wowhead.com/forever/guide/reputation/nightclaw-druids-quests-quartermaster-rewards)).
- Contradicted: plan prices. Sources give 9s50c to 10s68c, 11s to 12s37c, and 12s50c to 13s15c. Store no price.
- Unverified: two sites say whether players without the pack can even reach Zephras Isle, and they disagree.
- Important: these plans need skill 50 to 60, so they give no skill-ups at 155+. They are profit-only.
- The Skyforged Helm and Pauldrons (skill 175) come from Earthen Ring (Horde only, Cloudy) and Kirin Tor (Alliance
  only, Azure).

Effect today: the whole **Learn Recipes** tab (7 rows) is the Azure/Cloudy Skyforged set, all
`Requires Nightclaw Druids - Friendly/Honored`, all BoP. They are also the headline "Best picks". The first tab a user
sees (Craft Now) is empty while the banner says "12 recipes pass".

### Docs that are wrong or stale

| Where | Problem |
|---|---|
| README Caveats, data-sources "does not provide", limitations, decision 18 | Say the API cannot tell source. Binding and reputation are available. Only vendor/drop/pack/price are not. |
| Everywhere | "DROP/VENDOR" label asserts a source that is not known. |
| decisions.md "Findings so far" | Snapshot of one old day (Sterling Silver Shoulders, 1g 67s). Stale. Delete or date it. |
| README CLI example | CLI defaults are the Strict numbers (30% margin, 5 sales, 80% days, 20% drop), the app defaults to Balanced. Same name "default", different results. |
| analysis-method "Tabs" | Craft Now described as "trainer", README says "learned". `known`/`--known` is unreachable from the UI since decision 18. |
| analysis-method | Does not mention the 80-tooltip cap (`max_tooltips`). Current data: 35 pre-pass recipes, only 1 lacks a vendor price, so no harm today, but it is a silent rejection path. |
| Correct as written | Per-day maths, conservative sell price, deposit formula, demand caveat, ranking formula, caching. Verified against code. |

### UI problems (seen in the running app)

- Grid has 17 columns, horizontal scroll, "Recipe cost" shows `None`, margin shows `497.61`, supply shows `3.1486`.
- Money is in gold with 2 decimals: a 27 silver profit reads `0.28`. Hard to read at this skill level.
- The column that answers "what do I make per day" is last and named "Assumed income/day". Only the default sort uses it.
- Notes column mixes real warnings with internal check names.
- Sidebar: 6 always-visible controls, a toggle whose help text explains an API limitation, a preset radio, Advanced
  with 8 controls, Characters, export/import, refresh, credit. Two different ways to loosen filters (preset and
  Advanced) fight each other. Three-line assumption caption above the grid repeats on every tab.

## 2. Plan

Order matters: 2.1 and 2.2 are the data change, 2.3 to 2.5 are presentation. Each step keeps tests green.

### 2.1 Recipe access (craft_analyzer.py)

Add one pure function `recipe_access(tooltip_or_none, recipe, overrides)` and call it from `analyze()` for recipes
that pass economics (same gate as the vendor-price lookup, same 7-day tooltip cache, same request budget).

Fields added to each result row, nothing existing removed or renamed:

- `access`: one of `trainer`, `tradable`, `rep`, `bop`, `unknown`.
  - `trainer`: `taught_by` empty.
  - `rep`: tooltip has `Requires <Faction> - <Rank>`. Also store `rep_faction`, `rep_rank`.
  - `bop`: binding `ON_ACQUIRE`, no rep line. Source (vendor, drop, quest) unknown.
  - `tradable`: binding null. Price from AH listing if any, else "tradable, none listed".
  - `unknown`: tooltip missing (404) or fetch failed.
- `access_extra`: list of extra gates found in the tooltip: specialisation, class, BoP.
- `source_note` and `source_ref`: only from the override file below, otherwise empty.

Confirmed vs unknown is explicit: every field comes from a payload line or from the override file. Absence on the AH
never sets anything.

Override file `recipe_sources.json` (committed, hand-edited, optional):

```json
{
  "factions": {
    "Nightclaw Druids": {"side": "both", "gate": "needs a Skyborne pack on the account",
                         "ref": "https://www.wowhead.com/forever/guide/reputation/nightclaw-druids-quests-quartermaster-rewards"},
    "Kirin Tor": {"side": "alliance", "ref": "https://www.warcrafttavern.com/forever/guides/blacksmithing-plans"},
    "Earthen Ring": {"side": "horde", "ref": "https://www.warcrafttavern.com/forever/guides/blacksmithing-plans"}
  },
  "vendors": {"Nightclaw Druids": {"npc": "Vayn Moongaze", "zone": "Zephras Isle", "coords": "63.8, 36.0",
                                   "ref": "https://www.wowhead.com/forever/npc=254151/vayn-moongaze"}}
}
```

Rules: loaded once, missing file is fine, every entry needs a `ref`, shown in the UI as "from <site>, not from the
API". No vendor prices: the sources disagree, and 10 to 13 silver does not change any decision. The side of the
house is already known from the market ("EU PvP Horde"), so rep recipes of the other side are hidden.

### 2.2 Economics vs obtainable

Keep `pass_all` and the economic tab logic. Add one derived field `obtainable`:

- `yes`: trainer, or tradable with a known AH price.
- `if unlocked`: rep, or bop with a known gate.
- `unknown`: bop without a known source, specialisation or class gate, or tooltip missing.

Tabs (6 become 5; the page opens on the first non-empty tab):

| Tab | Rule |
|---|---|
| Craft now | passes economics, `obtainable == yes`, skill requirement within current skill |
| Needs access | passes economics but gated. Skill-gated rows first ("skill 195" is normal progress), then blockers: reputation, BoP/unknown source, specialisation, class. The Access column says exactly what ("Nightclaw Druids Friendly, BoP, Skyborne pack") |
| Risky | as today |
| All / Search | as today |
| Price Alerts | as today |

"Level Profession" folds into Needs access. "Learn Recipes" is replaced by Craft now (tradable
with price) and Needs access. Tab labels carry counts, e.g. `Craft now (5)`, and the page opens on the first non-empty tab.

Replace the sidebar toggle "Include recipes from drops / vendors" with an **unlock** multiselect in the main filter
bar, filled from the reputations actually present in the data. Picking "Nightclaw Druids" moves those recipes to Craft now.
Default empty. Headline "Best picks" cards use Craft now only.

### 2.3 Daily profit ranking

Do not change the formula. `sust_day = max(cons_after, 0) x sold x capture_share` already uses the conservative
price and deposit. Change presentation and sorting:

- Rename to **Profit/day (est.)**, move it before profit per craft; show **Crafts/day** (`sold x capture`) in the detail panel.
- Sort selector above the grid: Profit/day (default), Profit/craft, Margin. Streamlit header clicks keep working.
- Headline cards show profit/day first, per craft second.
- One caption near the column: "regional sales estimate x assumed capture share, not a prediction".
- Keep the known weakness visible instead of hiding it: `sold_per_day` is regional, so rows flagged crowded (> 3 days
  supply) get the existing "crowded" note.

Optional, only if asked: subtract recipe price over its payback period. Not needed while recipe prices are 1g or less.

### 2.4 Grid

Default view, 8 columns. It matches what Forever players know from forever-ah.com and Umbral Market:
profit per craft next to sold/day, plus forever-ah's "Per day".

1. Recipe (pinned). A status icon is part of the text: ok, warning (crowded, volatile, 24h move, loses money at the
   average sale price), locked (gated). Full warning text stays in the detail panel.
2. Access: `Trainer`, `AH 0.95 g`, `Rep: Nightclaw Druids Friendly`, `BoP`, `?`.
3. Skill: requirement plus skill-up colour from `yellow`/`grey` (`195 orange`, `50 grey`). This matters while
   levelling 155 to 225: the Skyforged plans show `grey` and give no skill-ups.
4. Profit/day (est.) 5. Profit/craft 6. Margin 7. Sales/day 8. Supply.

These move to the detail panel: Start with, crafts/day, TSM sale rate, profit at average sale price, type, item
level, required level, ROI after drop, profit now, lost deposit, recipe cost and verdict. A "More columns" checkbox
shows the wide table.

Formatting:

- **Money in gold everywhere in the grid**: gold floats with `st.column_config.NumberColumn(format="%.2f g")`.
  27 silver shows as `0.27 g`. Two decimals give silver resolution, and the format only changes the display, so
  header sorting stays numeric. Check this once with a 3-row test before relying on it.
- Do not use a text "1g 67s" column. Streamlit sorts text alphabetically, so "10g" would come before "2g".
  `ca.gold()` text stays only in the metric cards and the detail panel.
- Margin `%.0f%%`, supply `%.1f`, sales `%.1f`. Missing values show empty, never `None`.
- One short caption per tab. The long assumption paragraph moves into an info popover.

### 2.4b Price & supply chart (detail panel)

There is no sales history. `/history` holds only lowest, market and median price and units listed per day. Sales
exist only as one TSM regional number per item (`sold_per_day`, `sale_rate`, `avg_sale`). Inferring sales from drops
in listed units is unreliable (cancels, expiries, relists, hourly averaging), and no compared site does it.

- Chart 1: price lines in gold (lowest / market / median) plus a horizontal line at the TSM average sale price. That
  line shows the gap between listing price and what actually sells.
- Chart 2: listed units per day as bars, same x-axis. The data is already loaded, so this needs no request.
- Caption: "TSM regional: ~X sold/day per house, sale rate Y". Title "Price & supply", never "sales".
- Optional later: a 7-day hourly view via `history/{id}?period=7d`. That is one request per opened item, so cache it
  for 1 h.

### 2.5 Sidebar

Target: six visible controls, everything else folded.

```
Market            [EU PvP Horde]
Profession        [Blacksmithing]
Skill  [155] -> Goal [225]
Budget (gold)     [50]
How picky?        ( ) Strict (o) Balanced ( ) Relaxed
v Assumptions     deposit %, lost listings, capture %, history days
v Filters         min margin, min sales, profitable days, price drop (shown as "Custom" when edited)
v Profile & data  character name/switch, export/import (hosted), refresh (local), data age, credit link
```

Character profiles (kept for alts). Today you type a new name to create a profile. The "Switch to" box and its Load
button only appear once there are two or more profiles. Editing the name creates a copy instead of renaming.
Replace it with:

- one `Character` selectbox at the top of "Profile & data" listing the saved profiles plus "+ New character".
  Picking a profile loads it at once, without a Load button.
- "+ New character" shows a name field and saves the current settings under that name.
- a small "Delete" button for the current profile, disabled when it is the only one.
- The active profile's name goes in the page title ("EU PvP Horde - Blacksmithing - Mario"), so you always see
  which one is loaded.

Changes: remove the drops toggle (replaced by 2.2), merge Advanced into Assumptions + Filters, group Characters,
export/import, refresh and data age in one expander, editing any Filters value flips the preset to "Custom" so
preset and sliders no longer disagree. Credit link "Data by Umbral Market" stays visible at the sidebar bottom
(API rule 1).

### 2.6 Tests

- New unit tests for `recipe_access` with captured tooltip JSON as fixtures: Nightclaw Friendly + BoP, null binding,
  specialisation line, class line, 404 -> `unknown`. No network.
- Existing `evaluate` tests unchanged and must stay green (pricing logic untouched).
- `test_app.py`: update tab names, assert Craft now contains no `rep` recipe by default, assert unlocking a faction moves it.

### 2.7 Docs

README, analysis-method (new "Access" and "Ranking" sections), data-sources (what the tooltip gives, what it does
not), limitations (vendor/drop/pack/faction restriction known only through the override file), decisions (mark 18
superseded, add: access from tooltip, override file, tabs reshaped, silver display, sidebar folding). Remove or date
"Findings so far". Make CLI defaults match the app (Balanced) or print the preset name.

## 3. Out of scope

- Scraping Wowhead at runtime (no API, terms unknown, fragile).
- Detecting paid packs or account entitlements.
- Reading the character's known recipes (needs Blizzard OAuth).
- New pricing rules: conservative sell price, price-drop test, deposit and capture stay as they are.

## 4. Risks

- Override-file facts go stale or are wrong. Mitigation: mandatory `ref`, "reported" label, no effect on economics.
- Faction restriction (Horde/Alliance) is not in the tooltip. Only factions with a `side` in the override file are
  filtered; all rep recipes stay "if unlocked", never "yes".
- Header sort on `%.2f g` columns is not documented by Streamlit. Test it once; if it sorts as text, keep the raw
  float with a "(g)" header, as the app does today.
- Tooltip fetches grow with the number of passing recipes. Same 7-day cache and `max_tooltips` cap; the cap should
  show "access unknown" instead of silently dropping a recipe.
