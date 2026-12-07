# Data sources

## Umbral Market API

Base URL `https://umbralmarket.com/api/forever/v1`. Free, no key, GET only. Documentation: https://umbralmarket.com/forever/developers

| Endpoint | Used for |
|---|---|
| `houses?region=` | Market list; maps a house id to rule set (PvE, PvP, RP, RP-PvP) and faction. |
| `items?region&set&faction` | Current snapshot of one auction house: lowest buyout, market value, median, quantity, item level, required level, and TSM regional `sold_per_day` (fallback only), `sale_rate` and `avg_sale`. |
| Forever AH `GET https://forever-ah.com/v1/houses` and `/v1/houses/{key}/market?ids=...` | Per-house `stats.sold_per_day` for every recipe product (at most 100 ids a call, ~1 request/s, free, no key; credit "Forever AH" and Blizzard's Battle.net API). Cached under `cache/fah/`, served at any age and refreshed in the background after 6 h. Counts bought or cancelled auctions, so an upper estimate. |
| `recipes?profession=` | Every recipe of a profession: product, reagents, recipe item, skill levels. |
| `history?region&house` | Daily prices of every item in one house for up to 90 days, in a single call. |
| `item/{id}/tooltip` | Product: vendor sell price, used for deposits. Recipe item: binding, reputation, specialisation and class requirements (see analysis-method, Access). Some recipe items answer 404; they show as unknown. |

## Rules of use (followed)

1. Show a visible "Data by Umbral Market" link to umbralmarket.com/forever wherever prices appear (sidebar link, README, CLI output, JSON output).
2. Link item names to their item page (detail panel).
3. Ask for a whole house at once instead of one request per item, at most once an hour per house, and send a User-Agent that names the tool.
4. Do not resell or republish the data as another price feed. The app only computes with it.
5. Limit: 200 requests per minute per IP and endpoint. The app makes about four bulk requests per market and profession per hour, plus cached tooltip requests with a small delay.

## Which house is "EU PvP Horde"

WoW Forever is realmless: players choose a rule set, not a realm. The auction house is shared per rule set, region and faction. The `houses` endpoint shows EU set A = PvP, so EU PvP Horde is house **113** (Alliance 110, Blackwater/neutral 116).

## What the API does not provide

- Confirmed sales or transaction counts (only a TradeSkillMaster estimate).
- Realm-specific demand.
- Auction deposit rates.
- Whether a recipe item drops, is sold or comes from a quest; the vendor, zone and price; Horde/Alliance restrictions of a reputation; paid packs needed for a faction. The tooltip only gives binding (`ON_ACQUIRE` or null) and `Requires <Faction> - <Rank>` lines. Known sources are added by hand in `recipe_sources.json`, each with a link.
- The exact skill requirement of trainer recipes.
- Per-listing depth beyond the cheapest listing (so buying many units may cost more than the shopping list says).

## The Forever AH MCP server

An MCP server (`forever-ah`) was installed first and used for a quick top-25 look. It was dropped as the main source because its crafting tool returns only the 25 most profitable recipes, mixes auction houses unless one is chosen, and exposes no bulk history.
