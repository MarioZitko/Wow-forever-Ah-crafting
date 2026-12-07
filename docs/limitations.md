# Limitations and later ideas

## Known limitations

- **Demand is an estimate.** Forever AH counts bought or cancelled auctions in this house (can overstate); the TSM fallback is regional (understates). Treat sales per day as a rough guide.
- **Forever AH is slow and sometimes busy** (~20 s a call, HTTP 503). The page never waits for it: cached figures (any age) are shown at once and a background thread refreshes them when older than 6 h (about 2 minutes). With no cache yet, or when the site fails, items use the TSM figure until the next try.
- **Assumed numbers:** deposit rate (30%), lost listings per craft, and market capture (10%). They are adjustable and labelled, but they are guesses.
- **Shopping list depth:** prices assume the cheapest listing; buying large quantities may cost more. A "short supply" note appears when fewer units are listed than needed.
- **Recipe sources:** the tooltip gives binding and reputation, not vendor, drop, zone, price, faction side or paid-pack gates. These are known only through `recipe_sources.json` (hand-edited, with links, may go stale). Unknown stays unknown.
- **Reputations are self-reported:** the app cannot see a character's standing; the user ticks what is unlocked.
- **Listing price vs sale price:** prices are listings. TSM `avg_sale` (regional) is shown for comparison but does not change the checks.
- **No sales history:** the Price & supply chart shows listed units, not sales.
- **Trainer recipe requirements** are upper bounds; trainer costs are unknown. Trainer recipes count as learned.
- **Learned plans are self-reported** (ticked in the app); the API cannot see a character's recipes.
- **Skill-up thresholds:** the API gives the plan requirement, yellow and grey only. Green is estimated as their midpoint; yellow/green skill-up chances use the Classic formula. Both are labelled assumed.
- **Thin markets:** with the default settings on EU PvP Horde (Blacksmithing 155 to 225) only a handful of recipes pass and their profit per craft is small (silver to a couple of gold).
- **Alerts** only show while the page is open; nothing is sent when the app is closed.
- **Hosted mode** keeps settings per browser session only; the free host sleeps when idle.
- **First load** of a new market/profession fetches data and, for near-passing recipes, vendor prices, so it is slower.
- Reagent names for items nobody currently lists show as `#id`.

## Ideas not built (to keep the tool small)

- Push notifications or email for price alerts (needs a background service and accounts).
- Cross-realm or cross-faction flipping (the API supports it; not requested).
- Reading a character's known recipes from Blizzard's API (needs OAuth sign-in).
- Per-visitor persistent storage on a public host (needs a database and accounts).
- Market depth analysis for large buys.
