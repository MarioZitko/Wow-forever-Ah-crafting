# Analysis method

## Prices used

| Name | Source field | Meaning |
|---|---|---|
| Current executable price | `minp` (lowest buyout) | What you could actually buy or undercut right now. |
| Historical market value | `mkt` per day | Average of the cheapest 15% of listed units. Used for history because it is less noisy than a single lowest listing. |

Current and historical prices are never mixed up in one number. The report shows both and says which was used.

## Per-recipe calculation

For each day in the history window (default 14 days; used for the charts and risk warnings, not for profit) where the product **and every reagent** have a price:

- `net sale = product market value x quantity made x (1 - AH cut)` (cut = 5%)
- `cost = sum(reagent market value x quantity)`, using that same day's prices
- `profit = net sale - cost`, `margin (ROI) = profit / cost`

Days where any price is missing are skipped, never counted as zero. A recipe needs at least 10 such days to be judged.

Tooltips (vendor price and recipe access) are fetched only for recipes that pass the current-price and minimum-margin filters, at most `max_tooltips` (80) per analysis. Past the cap the vendor price stays unknown (lost deposit not subtracted, "deposit unknown" warning) and access shows "not checked (tooltip cap)".

## Hard filters (decide whether a recipe is recommended)

| Filter | Default (Balanced) | Reason |
|---|---|---|
| Current price present | product and all reagents have a current listing | Profit cannot be computed without it. |
| Minimum profit | margin at least 15% at the sell price below, after the 5% AH cut, before deposits | The one profit gate. |
| Budget | material cost of one craft at most the budget (0 = no limit) | You must afford a craft. |
| Skill | requirement (upper bound for trainer recipes) within your skill; else Future opportunities | |
| Access | learned (Craft now) or not yet (Learn recipes) | See Tabs. |

## Risk indicators (shown, never exclude)

Failed indicators appear in the **Risks** column and as ⚠️; they never hide a recipe or change its tab.

| Indicator | Default (Balanced) |
|---|---|
| Thin history | fewer than 10 days |
| Low sales | under 2/day (regional estimate) |
| Low historical margin | median margin, or last 7 days, under the minimum |
| Not profitable most days | under 60% of days |
| Fails the price-drop test | loses money after a 10% lower sale price |
| Deposit unknown | no vendor price |
| Loses money after deposits | conservative profit after the assumed lost deposit <= 0 |
| Crowded / volatile / 24h move / loses at avg sale | over 3 days of supply / price CV over 0.5 / move over 25% / TSM average sale price |

Market capture share only scales Profit/day (est.), crafts/day and the first batch size; it never decides eligibility. Strict and Relaxed presets change the minimum margin (hard) and three indicator thresholds.

## Sell price (same basis as the materials)

`sell price = min(current lowest buyout, 1.25 x median of the product's market value over the last 3 days)`

Materials are priced at their current lowest buyout, so the product is too: both sides are what you pay or undercut today (the basis AHledger uses). The old rule capped the sale at the 30-day median while materials stayed at today's price, which rejected profitable crafts in a rising market (Dense Grinding Stone: materials +80% and product +69% in 7 days). The 3-day cap still stops a one-day spike ("price spike: sell capped" warning). With no price history the current lowest buyout is used (and "thin history" is flagged). Example regression case: Green Iron Boots cost 50.94 silver to make and usually sell for 35.96 silver; even if the lowest buyout spikes to 90 silver, the recipe is rejected.

## Deposits

Listing an item costs a deposit that is lost if the item does not sell. The API does not publish deposit rates, so:

`lost deposit = vendor sell price x deposit rate (assumed 30%) x listings lost per craft (assumed 1, plus 1 if supply is above 3 days) x quantity made`

The vendor price comes from the tooltip endpoint. The rate and the number of lost listings are assumptions, adjustable under Assumptions and always labelled as assumed.

## Demand

Sales/day comes from **Forever AH** (forever-ah.com, `/v1/houses/{key}/market`, 100 ids a call, cached 6 h) for the selected auction house: auctions that disappeared between hourly snapshots while they still had at least 2 hours left. Those were bought **or cancelled**, so it can overstate real sales; capture share stays the main brake. Where Forever AH has no figure for an item, or the site is down or busy, the item falls back to Umbral's TSM `sold_per_day`, the regional average of one auction house (not specific to this house, usually far lower: Arcanite Rod 4/day vs 73 on Forever AH and about 22 on AHledger on 2026-12-07). The detail panel shows which source a row used, and both numbers.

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
| Craft now | Passes the hard filters, recipe within the current skill, and learned: trainer recipes, or plans the user marked learned (click the row, "I have learned this plan" switch in the detail panel). A reputation or unknown-source plan is never craftable until marked learned. |
| Learn recipes | Passes the hard filters within the current skill, but the plan is not marked learned. 🔒 when `obtainable != yes`. |
| Level profession | Learned, within skill and still giving skill-ups (not a tab value: a recipe can also be in Craft now). Sorted by net cost per skill point. |
| Future opportunities | Passes the hard filters but needs more than the current skill (no upper cap: you keep levelling). Sorted by required skill, closest first; the Skill column shows the points still needed (+N). |
| Risky | Within your skill but fails a hard filter (margin, budget or no current price), yet was historically profitable, or the product has no listings. Not recommended right now. |
| All / Search | Every recipe, including rejected ones, so any item can be looked up and explained. |

The app analyses every recipe (no target skill). The CLI keeps `--max-skill` (default 225) to skip recipes above it.

## Skill-up difficulty

The `recipes` payload gives `skill` (the plan's requirement, = orange start; null for trainer recipes), `yellow` and `grey`. The colour is computed at the character's **actual** skill: below `skill` = "too low", then orange < `yellow` <= yellow < green < `grey` <= grey. The API has no green threshold: green starts at the midpoint of yellow and grey (assumed, Classic rule). Missing `yellow`/`grey` shows "unknown", never grey.

Skill-up chance per craft: orange 100% and grey 0% (game rule, labelled `rule`); yellow/green `(grey - skill) / (grey - yellow)` (Classic formula, labelled `assumed`, not verified for Forever).

Net cost per skill point = net cost of one craft / chance. The product is counted as sold on the AH (conservative price, after cut and lost deposit) only when it passes the sales filter and has at most 3 days of supply; then at most ~crafts/day (sales/day x capture share) is sellable. Otherwise it is counted as vendored (vendor price, when known) or unsold. Materials are always valued at their current lowest AH buyout, also when you gather them yourself (opportunity cost); a material with no listing makes the cost unknown, never zero.

Icons in the Recipe column: ✅ ok; ⚠️ a warning (a 24h move over 25% or a loss at the TSM average sale price; Risky rows also get it); 🔒 locked and not learned.

Labels carry counts; the page opens on the first non-empty tab. The "Best picks" cards use the Craft now rows.
`place()` assigns the tab, difficulty and levelling cost, so the app re-runs it (not the analysis) when the unlocked or learned lists change.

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

Sales/day (Forever AH or TSM fallback, with the TSM figure and sale rate) is given in the caption. Drops in listed units are not read
as sales (cancels, expiries and relists look the same).

## Crafting cooldowns

The API has no crafting cooldowns. `recipe_sources.json` → `cooldowns` gives hours per recipe name, each with a `ref`.
A cooldown caps crafts/day at `24 / hours`, Profit/day becomes profit/craft x that cap, the first batch is 1, and the
note "cooldown N h" appears. Mooncloth is set to 96 h (4 days), the figure reported for WoW: Forever.
