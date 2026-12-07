# Limitations and later ideas

## Known limitations

- **Demand is an estimate and regional.** Treat sales per day as a rough guide.
- **Assumed numbers:** deposit rate (30%), lost listings per craft, and market capture (10%). They are adjustable and labelled, but they are guesses.
- **Shopping list depth:** prices assume the cheapest listing; buying large quantities may cost more. A "short supply" note appears when fewer units are listed than needed.
- **Recipe sources:** the API cannot tell a drop from a vendor item. "DROP/VENDOR recipe (not on AH)" only means a recipe item that is not currently on the auction house.
- **Trainer recipe requirements** are upper bounds; trainer costs are unknown.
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
