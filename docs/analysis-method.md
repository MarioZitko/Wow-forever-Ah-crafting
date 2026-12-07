# Analysis method

## Prices used

| Name | Source field | Meaning |
|---|---|---|
| Current executable price | `minp` (lowest buyout) | What you could actually buy or undercut right now. |
| Historical market value | `mkt` per day | Average of the cheapest 15% of listed units. Used for history because it is less noisy than a single lowest listing. |

Current and historical prices are never mixed up in one number. The report shows both and says which was used.

## Per-recipe calculation

For each day in the history window (default 30 days) where the product **and every reagent** have a price:

- `net sale = product market value x quantity made x (1 - AH cut)` (cut = 5%)
- `cost = sum(reagent market value x quantity)`, using that same day's prices
- `profit = net sale - cost`, `margin (ROI) = profit / cost`

Days where any price is missing are skipped, never counted as zero. A recipe needs at least 10 such days to be judged.

Tooltips (vendor price and recipe access) are fetched only for recipes that pass the history, current price, sales, margin and frequency checks, at most `max_tooltips` (80) per analysis. Past the cap the vendor price stays unknown, so the recipe fails "deposit known", and its access shows "not checked (tooltip cap)".

## Checks (all must pass for a recommendation)

| Check | Default (Balanced) | Reason |
|---|---|---|
| Enough history | 10 days | One or two days of data is not evidence. |
| Current price present | product and all reagents have a current listing | Never recommend a craft whose price cannot be checked now. |
| Sales per day | at least 2 (estimate) | A profitable item nobody buys is not profitable. |
| Median margin | at least 15%, and the last 7 days also | Must hold over the month and recently. |
| Profitable days | at least 60% of days | Consistency, not a lucky average. |
| Price-drop test | still profitable after a 10% lower sale price, on history and at the current conservative price | Competitors undercut; margins must survive it. |
| Deposit known | vendor price found | Without it the lost-deposit cost cannot be estimated, so the recipe is not recommended. |
| Conservative profit | greater than 0 after deposits | The final safety check. |
| Skill requirement known | upper bound is within your skill (the CLI: `--max-skill`) | See below. |

Strict and Relaxed presets only change four numbers: margin, sales/day, profitable days and the price drop.

## Conservative sell price

`conservative sell price = min(current lowest buyout, historical market value)`

A temporary spike in the product's current price cannot justify a craft, because the planning price can never exceed the usual level. Example regression case: Green Iron Boots cost 50.94 silver to make and usually sell for 35.96 silver; even if the lowest buyout spikes to 90 silver, the recipe is rejected.

## Deposits

Listing an item costs a deposit that is lost if the item does not sell. The API does not publish deposit rates, so:

`lost deposit = vendor sell price x deposit rate (assumed 30%) x listings lost per craft (assumed 1, plus 1 if supply is above 3 days) x quantity made`

The vendor price comes from the tooltip endpoint. The rate and the number of lost listings are assumptions, adjustable under Assumptions and always labelled as assumed.

## Demand

`sold_per_day` is a TradeSkillMaster value that the API describes as the average of one auction house, regionally. It is therefore **not specific to the selected realm or house** and not a confirmed transaction count. Every place it appears says so.

## Competition and risk flags

Supply days = units listed / estimated sales per day. Flags are raised for supply above 3 days, price volatility (coefficient of variation above 0.5), a 24-hour price move above 25%, unknown recipe price, and any failed check.

## Skill requirements

- Recipes taught by a recipe item have an exact requirement.
- Trainer recipes have none in the API, only the "yellow" level. The requirement can never be higher than that, so it is treated as an **upper bound**, never as zero. If the upper bound is above your skill the recipe cannot be recommended.

## Access

How a recipe is learned is read from the **recipe item's tooltip** (`item/{id}/tooltip`), only the lines before the first
separator (`{"k": "hr"}`); after it comes the product's own tooltip, whose "Classes" and "Requires Level" lines are
about using the item, not learning the recipe.

| `access` | Rule |
|---|---|
| `trainer` | The recipe has no recipe item (`taught_by` empty). |
| `rep` | A line `Requires <Faction> - <Rank>`. `rep_faction` and `rep_rank` are stored. |
| `bop` | Binding `ON_ACQUIRE`, no reputation line. Vendor, drop or quest: unknown. |
| `tradable` | Binding `null`. Bought on the AH if listed. |
| `unknown` | No tooltip (404, fetch failed, or not fetched). |

`access_extra` lists further gates: specialisation (`Armorsmith`, `Weaponsmith`, `Master Swordsmith/Axesmith/Hammersmith`),
a `Classes:` line, `BoP`, and "not checked (tooltip cap)" when a near-passing recipe hit the `max_tooltips` limit (80).

`recipe_sources.json` (hand-edited, optional) adds what the API lacks: per faction a `side` and a `gate` note, per faction a
vendor NPC, zone and coordinates. Every entry needs a `ref` link and is shown as "reported by <site>, not from the API".
Rep recipes of a faction whose `side` is the other faction of the selected house are hidden. Nothing in this file changes the
economics.

`obtainable` is derived from both:

| `obtainable` | Rule |
|---|---|
| `yes` | Trainer; tradable with a current AH price; or rep of a faction the user ticked as unlocked. |
| `if unlocked` | Rep, not yet unlocked. |
| `unknown` | BoP without a known source, a specialisation or class gate, a tradable recipe nobody lists, or no tooltip. |

Being missing from the AH never sets a source.

## Tabs

| Tab | Rule |
|---|---|
| Craft now | Passes all checks at the current skill. Rows with `obtainable != yes` (reputation, unknown source, specialisation, class) show a 🔒 and are listed only while the "🔒 Locked" switch is on (default on). |
| Risky | Fails at least one check but was historically profitable, or the product has no listings (experimental). Not recommended. |
| All / Search | Every recipe, including rejected ones, so any item can be looked up and explained. |

The skill in the sidebar is also the upper limit: recipes above it are skipped (there is no goal skill; the app ranks profit, it does not plan levelling).

Icons in the Recipe column: ✅ ok; ⚠️ a warning (more than 3 days of supply, volatile price, a 24h move over 25%, or a loss at the TSM average sale price; Risky rows also get it); 🔒 locked.

Labels carry counts; the page opens on the first non-empty tab. The "Best picks" cards use the Craft now rows.
`place()` assigns the tab, so the app re-runs it (not the analysis) when the unlocked list changes.

## First batch size

0 means do not craft. Otherwise start at 3 for weapons and armor (10 for consumables and materials), reduced to 1 when supply is above 3 days or volatility is high, to 2 when supply is above 1.5 days, limited by a few days of assumed market capture and by the budget.

## Ranking

Default sort is **Profit/day (est.)** = conservative profit per craft after deposit x estimated sales per day x capture share
(assumed 10%). Crafts/day (est.) = sales/day x capture share. This is a ranking aid built on an assumption, **not a
prediction of income**. Because sales/day is regional, crowded rows (more than 3 days of supply) keep their "crowded" note
and a warning icon. A selector switches the sort to Profit/craft or Margin; column headers sort numerically too.

## Profit at average sale (information only)

`avg_sale profit = TSM avg_sale x quantity x (1 - AH cut) - current cost - lost deposit`. `avg_sale` is TSM's regional
average of prices items actually sold at. It is shown in the detail panel and "More columns", with a warning when it is 0
or less (also the note "loses money at avg sale price"). It does not change any check or the conservative price.

## Price & supply charts

There is no sales history in the API: `/history` holds lowest, market and median price and units listed per day. The
detail panel shows three charts (Altair, ships with Streamlit), each with a hover tooltip per day:

- **Profit per craft**: sale value (market price x quantity, after the AH cut) and material cost per day, the gap between
  them shaded. The y-axis starts at 0 so the gap reads as size.
- **Product price**: market and lowest price, plus a dashed line at the TSM average sale price. The y-axis does not start
  at 0, so price moves are visible.
- **Units listed per day** as bars, labelled "not sales".

Sales are only the TSM regional figures (sold/day, sale rate), given in the caption. Drops in listed units are not read
as sales (cancels, expiries and relists look the same).

## Crafting cooldowns

The API has no crafting cooldowns. `recipe_sources.json` → `cooldowns` gives hours per recipe name, each with a `ref`.
A cooldown caps crafts/day at `24 / hours`, Profit/day becomes profit/craft x that cap, the first batch is 1, and the
note "cooldown N h" appears. Mooncloth is set to 96 h (4 days), the figure reported for WoW: Forever.
