# Decision log

Each entry: what was decided, why, and what was rejected. Roughly in the order things happened.

## Data and scope

**1. Use the Umbral Market REST API, not only the MCP server.**
Why: the MCP `crafting_profit` tool returns only the top 25 of 248 recipes, and the low-skill recipes that matter at skill 155 sit further down. The REST API gives every recipe, a full current snapshot and bulk history in four requests. It also states clear usage rules we can follow.
Rejected: looping the MCP tool per item (many requests, no bulk history, breaks the "one bulk request" rule).

**2. Target house 113 = EU PvP Horde.**
Why: confirmed from the `houses` endpoint (set A = PvP, Horde faction). An early web search showed Forever has no realms, so we could not guess the house; the user supplied it, and the API confirmed it.
The pooled `eu-all` house was rejected because it mixes factions and rule sets.

**3. Judge on history, not one snapshot.**
Why: early MCP results used current prices, which are noisy and easy to fool (Phantom Blade looked good at one price and bad at another). Daily history with the same day's reagent prices shows whether a margin is repeatable.

**4. Historical = market value (`mkt`); current = lowest buyout (`minp`).**
Why: the lowest listing can be a single outlier, so history uses the cheapest-15% average. But the price you can actually buy or sell at today is the lowest buyout, so current checks use that. The two were deliberately kept separate and labelled.

**5. Sell price = min(current, 1.25 x last-3-day median); materials at current.**
Why: the Green Iron Boots regression (cost 50.94 silver, usual price 35.96 silver, temporary spike): a spike must never justify crafting. Changed from min(current, 30-day median) because that priced materials today but the product a month ago, rejecting crafts in a rising market (checked against WoWFAH and AHledger for EU PvP Horde). Both rules are covered by unit tests.

**6. Price-drop test.**
Why: other crafters undercut. A margin that vanishes after a 10 to 20% lower price is not a margin. The user asked for 20% (Strict preset); Balanced uses 10%.

**7. Lost deposits are subtracted; unknown deposits block a recommendation.**
Why: unsold listings cost real gold, and the user asked for it. The API has no deposit rate, so the rate is an adjustable, labelled assumption. Vendor price (needed for it) is fetched only for near-passing recipes to limit requests. If it cannot be found, the recipe is not recommended rather than assumed free.

**8. Demand statistics are labelled "regional estimate".**
Why: the API says `sold_per_day` is TSM's average of one auction house. Presenting it as realm-specific or as confirmed sales would be wrong. The earlier MCP figure (13.6 sales/day for Shining Mithril Pauldrons) differed from the REST figure (about 3) for exactly this reason: different estimates.

**9. Missing data is never zero.**
Why: a missing price treated as 0 would create fake profits or fake costs. Days with any missing price are skipped, recipes without a current price are never recommended, unknown recipe prices show as unknown, and trainer recipe requirements are only an upper bound.

**10. Keep zero-listing items as "experimental".**
Why: an unsold-looking item may be an opportunity or just nonexistent; the user asked to keep them. They sit in Risky (hidden by default) and are never recommended because no price can be verified.

**11. Include consumables and materials, not only equipment.**
Why: the first script filtered to weapons and armor, which silently dropped stones, bags and other crafts. Item class is now shown as a column instead of used as a filter.

## Recommendations

**12. Small first batches from budget, competition and demand.**
Why: the user wanted 1 to 3 items first. Supply days and volatility reduce the batch, the budget caps it, and 0 means do not craft.

**13. Market capture is an assumption, income is a ranking aid.**
Why: nobody can predict how much of a market one crafter gets. The column is named "assumed", and documented as not a prediction.

**14. Four result tabs plus All / Search.**
Why: the user asked for Craft Now, Learn Recipes, Level Profession and Risky Crafts. A fifth tab was added after a real question ("why not Sterling Silver Shoulders?") showed rejected recipes need to be findable and explained.

**15. "Why not recommended?" explanations.**
Why: the Sterling Silver Shoulders case: excellent history but materials 155% above usual. A table row cannot explain that. The panel now states the cause and the maximum material cost that would make it pass.

## Interface

**16. Streamlit, single user, no backend.**
Why: the user excluded React, a backend server, database, auth, MCP and runtime AI. Streamlit gives sortable tables, charts and widgets in plain Python with one dependency.

**17. Presets (Strict / Balanced / Relaxed) and a short sidebar.**
Why: with the user's original strict filters (30% margin, 5 sales/day, 80% profitable days, 20% drop) the dashboard showed almost nothing, and the user found the many controls annoying. Balanced is the default; the detailed sliders and assumptions are folded into Advanced. Settings save automatically.

**18. Removed the "recipes I have learned" picker; added a drops/vendors switch and a Source column.** *Superseded by 27 and 28.*
Why: with hundreds of recipes the picker was unusable. What the user actually wanted was to separate recipes that need a recipe item from trainer recipes. The grid now tags each recipe as Trainer, Recipe item (buy on AH) or "not on AH" recipe, and a switch hides the latter two. The API cannot distinguish drops from vendors, so the tag is a heuristic and documented as such.

**19. Speed: fragments, cached data and cached analysis.**
Why: every row click reran the whole script, reloading data. Fragments limit reruns to one tab, in-memory caching avoids re-parsing the JSON, and analysis is cached by configuration.

**20. Price alert watchlist.**
Why: material prices swing (Silver Bar was about 155% above usual). A target price per material, with a banner when it is reached, turns "wait for cheaper materials" into something usable. A recipe's materials can be watched with one button at 10% below the usual price.

## Engineering and hosting

**21. Logic in `craft_analyzer.py`, UI in `app.py`.**
Why: the first deliverable was a script. The dashboard reuses its fetching, cache and maths (the user asked not to rewrite working code). `evaluate()` is a pure function so it is easy to test.

**22. `unittest` instead of pytest; Streamlit `AppTest` for UI.**
Why: keeps dependencies minimal (only Streamlit).

**23. Tests never touch real settings.**
Why: an early test run deleted the real `settings.json`. Settings and the local-mode switch are now controlled by `CRAFT_SETTINGS` and `CRAFT_LOCAL`, and the tests use a temporary file.

**24. `start.bat` answers Streamlit's first-run email prompt.**
Why: on a fresh machine Streamlit waits for an email on stdin and never starts the server. The launcher pipes a blank line. This was found by actually launching it and checking the health endpoint.

**25. Public hosting on Streamlit Community Cloud with per-session settings.**
Why: the user wanted a public link. A shared `settings.json` on a public host would mix every visitor's data, so disk saving is only enabled by `CRAFT_LOCAL=1` (set by `start.bat`). Hosted visitors can export and import their settings. The Refresh button is hidden publicly so visitors cannot generate extra API traffic, and caches expire hourly (the data updates hourly, and without an expiry a long-running server would show stale prices).
Rejected: a database and accounts (out of scope), localStorage components (extra third-party dependency).

**26. Repository.**
The code lives at https://github.com/MarioZitko/Wow-forever-Ah-crafting. Caches, the virtual environment and settings are git-ignored.

## Redesign (2026-12-07, docs/PLAN.md)

**27. Recipe access from the recipe item's tooltip.**
Why: the "not on AH" source label asserted a source nobody knew, and the first tab was empty while the top picks were BoP
Nightclaw Druids plans. The tooltip, already fetched for vendor prices, has binding and `Requires <Faction> - <Rank>`
lines. Only lines before the first separator count; after it comes the product. AH absence never sets a source.
Rejected: scraping Wowhead at runtime (no API, unknown terms, fragile).

**28. Override file `recipe_sources.json`, every entry with a link.**
Why: vendor, zone, faction side and paid-pack gates are not in the API. A small hand-edited file adds them, shown as
"reported by <site>". No vendor prices: the sources disagree, and 10 to 13 silver changes no decision.

**29. Tabs reshaped: Craft now, Needs access, Risky, All / Search, Price Alerts.**
Why: what matters is "can I make this now", not "trainer vs recipe item". Level Profession and Learn Recipes fold into
Needs access; ticking an unlocked reputation moves its recipes to Craft now. The economic checks are unchanged.

**30. Money in gold with two decimals in grids, `1g 67s` text elsewhere.**
Why: the user chose gold. A `%.2f g` number column keeps header sorting numeric (checked in the browser); a text
"1g 67s" column would sort alphabetically.

**31. Profit/day ranking, 8-column grid, Price & supply chart.**
Why: 17 columns needed horizontal scroll and the useful number was last. Profit/day leads, the rest moves to the detail
panel or "More columns". The chart shows listings and the TSM average sale price; there is no sales history to chart.
"Profit at avg sale" is information only: pricing logic is unchanged.

**32. Sidebar folding and preset as a derived value.**
Why: preset and the Advanced sliders disagreed. The preset is now computed from the four filter values, so editing one
shows "Custom". Assumptions, Filters and Profile & data are expanders. Characters are a selectbox with new and delete,
and the active name is in the page title.

**33. CLI keeps its Strict defaults and says so.**
Why: changing `DEFAULTS` would change the unit-tested `evaluate()` behaviour. The CLI prints which preset it is using
and the flags for Balanced.

**34. Needs access tab and goal skill removed (user feedback, same day).**
Why: Craft now was empty for every profession, because almost every passing recipe needs a reputation or a BoP recipe
of unknown source, or more skill. The user wants a profit tool, not a levelling planner. The skill is now also the upper
limit; locked recipes stay in Craft now with a 🔒 and a switch hides them. `place()` still returns "Needs access" (CLI);
the app folds it into Craft now.

**35. Crafting cooldowns from the override file; charts redrawn.**
Why: Mooncloth showed 637g/day because demand times capture allowed about 10 crafts a day, while it has a 4-day
cooldown. The API has no cooldown data, so `recipe_sources.json` lists it with a source and it caps crafts/day.
The default Streamlit line charts mixed four series on one zero-based axis; they are now three Altair charts (profit
gap, price without a zero baseline, listed-unit bars) with hover tooltips and two colours from a validated palette.
