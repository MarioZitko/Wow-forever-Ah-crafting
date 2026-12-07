"""Local Streamlit dashboard on top of craft_analyzer.py.
Data by Umbral Market - https://umbralmarket.com/forever
"""
import json, os, time
from statistics import median as st_median

import pandas as pd
import streamlit as st

import craft_analyzer as ca

HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS = os.environ.get("CRAFT_SETTINGS", os.path.join(HERE, "settings.json"))
LOCAL = os.environ.get("CRAFT_LOCAL") == "1"  # start.bat sets it; a public host keeps settings per session only
CACHE = os.path.join(HERE, "cache")
PROFESSIONS = ["alchemy", "blacksmithing", "cooking", "enchanting", "engineering", "first-aid", "leatherworking",
               "tailoring", "mining", "herbalism", "skinning", "fishing"]
G = 10000  # copper per gold
DEFAULT_CHAR = dict(region="eu", house=113, profession="blacksmithing", skill=155, target=225, budget=50.0,
                    preset="Balanced", min_roi=15, min_sales=2.0, min_profit_days=60, price_drop=10, deposit_rate=30,
                    failed_listings=1, capture_share=10, lookback=30, drops=True)

st.set_page_config(page_title="Craft Profit Dashboard", layout="wide")
PRESETS = {"Strict": (30, 5.0, 80, 20), "Balanced": (15, 2.0, 60, 10), "Relaxed": (5, 1.0, 50, 0)}
WHY = dict(hist_data="too little price history", current_price="no current price", sales="low sales",
           roi="low profit margin", freq="not profitable most days", drop="loses money if price drops",
           deposit_known="deposit unknown", conservative="loses money at a safe sell price",
           skill_req="skill requirement unknown")


def apply_preset():
    ss.min_roi, ss.min_sales, ss.min_profit_days, ss.price_drop = PRESETS[ss.preset]


def load_settings():
    if not LOCAL:
        return {"characters": {}, "last": None}
    try:
        return json.load(open(SETTINGS, encoding="utf8"))
    except (OSError, ValueError):
        return {"characters": {}, "last": None}


def save_settings(s):
    if not LOCAL:
        return
    json.dump(s, open(SETTINGS, "w", encoding="utf8"), indent=1)


S = st.session_state.setdefault("_S", load_settings())
if "init" not in st.session_state:
    st.session_state.update(DEFAULT_CHAR)
    st.session_state.update(S["characters"].get(S["last"] or "", {}))
    st.session_state.update(char_name=S["last"] or "My character", init=True, bust=0)


@st.cache_data(ttl=3600, show_spinner="Loading Umbral Market data...")
def get_houses(region):
    return ca.fetch("houses", {"region": region}, CACHE, 1, DEFAULT_CHAR_UA, False)


@st.cache_resource(ttl=3600, show_spinner="Loading prices, recipes and history (cached 1 h)...")
def get_data(region, house, profession, lookback, bust):
    return ca.load_data(ca.make_cfg(region=region, house=house, profession=profession, lookback=lookback,
                                    cache_dir=CACHE, refresh=bust > 0))


DEFAULT_CHAR_UA = ca.DEFAULTS["ua"]
ss = st.session_state

# ---------------------------------------------------------------- sidebar
@st.cache_data(ttl=3600, show_spinner=False)
def all_markets():
    m = {}
    for reg in ("eu", "us"):
        for s in get_houses(reg)["sets"]:
            if not s.get("empty"):
                for f, h in s["houses"].items():
                    m[f"{reg.upper()} {s['label'] or s['set']} {f.title()}"] = (reg, h)
    return m


with st.sidebar:
    st.title("Craft Profit")
    mk = all_markets()
    labels = list(mk)
    now = next((k for k, v in mk.items() if v == (ss.region, ss.house)), labels[0])
    ss.region, ss.house = mk[st.selectbox("Market", labels, index=labels.index(now))]
    ss.profession = st.selectbox("Profession", PROFESSIONS, index=PROFESSIONS.index(ss.profession))
    c1, c2 = st.columns(2)
    ss.skill = c1.number_input("My skill", 0, 300, ss.skill)
    ss.target = c2.number_input("Goal skill", 0, 300, ss.target)
    ss.budget = st.number_input("Budget (gold)", 0.0, 1e6, float(ss.budget), 10.0, help="0 = no limit")
    ss.drops = st.toggle("Include recipes from drops / vendors", ss.drops,
                         help="Recipes that need a recipe item (the API cannot tell drop from vendor). Off = trainer recipes only.")
    st.radio("How picky?", list(PRESETS), horizontal=True, key="preset", on_change=apply_preset,
             help="Strict = proven and safe. Balanced = default. Relaxed = more options, riskier.")
    with st.expander("Advanced"):
        ss.min_roi = st.slider("Min profit margin (%)", 0, 300, ss.min_roi)
        ss.min_sales = st.number_input("Min est. sales/day", 0.0, 1000.0, float(ss.min_sales))
        ss.min_profit_days = st.slider("Profitable on at least (% of days)", 0, 100, ss.min_profit_days)
        ss.price_drop = st.slider("Still profit if price drops (%)", 0, 60, ss.price_drop)
        ss.deposit_rate = st.slider("Deposit % of vendor price (assumed)", 0, 100, ss.deposit_rate)
        ss.failed_listings = st.number_input("Lost listings per craft (assumed)", 0, 10, ss.failed_listings)
        ss.capture_share = st.slider("Market capture % (assumed)", 1, 100, ss.capture_share)
        ss.lookback = st.select_slider("History window (days)", [14, 30, 60, 90], ss.lookback)

cfg = ca.make_cfg(region=ss.region, house=ss.house, profession=ss.profession, skill=ss.skill, max_skill=ss.target,
                  budget=ss.budget * G if ss.budget else None, lookback=ss.lookback,
                  min_roi=ss.min_roi / 100, min_sales=ss.min_sales, min_profit_days=ss.min_profit_days / 100,
                  price_drop=ss.price_drop / 100, deposit_rate=ss.deposit_rate / 100,
                  failed_listings=ss.failed_listings, capture_share=ss.capture_share / 100, cache_dir=CACHE)
data = get_data(ss.region, ss.house, ss.profession, ss.lookback, ss.bust)

with st.sidebar:
    with st.expander("Characters"):
        ss.char_name = st.text_input("Name", ss.char_name)
        if len(S["characters"]) > 1:
            pick = st.selectbox("Switch to", list(S["characters"]))
            if st.button("Load"):
                ss.update(S["characters"][pick], char_name=pick)
                st.rerun()
    if not LOCAL:
        st.caption("Settings and alerts live in this browser session only. Export to keep them.")
        st.download_button("Export my settings", json.dumps(S), "craft-settings.json", "application/json")
        up = st.file_uploader("Import settings", type="json")
        if up is not None and ss.get("_imp") != (up.name, up.size):
            try:
                new = json.load(up)
                S.clear()
                S.update(new)
                ss.update(S["characters"].get(S.get("last") or "", {}))
                ss["_imp"] = (up.name, up.size)
                st.rerun()
            except (ValueError, AttributeError, KeyError):
                st.error("Not a valid settings file.")
    age = time.time() - data["fetched_ts"]
    st.caption(f"Prices fetched {time.strftime('%H:%M', time.localtime(data['fetched_ts']))} ({age / 60:.0f} min ago)")
    if LOCAL and st.button("Refresh prices", disabled=age < 600, help="Available 10 min after a fetch; source updates hourly"):
        ss.bust += 1
        st.rerun()
    st.markdown("[Data by Umbral Market](https://umbralmarket.com/forever)")

# settings are saved automatically
snap = {k: ss[k] for k in DEFAULT_CHAR}
if S["characters"].get(ss.char_name) != snap or S["last"] != ss.char_name:
    S["characters"][ss.char_name], S["last"] = snap, ss.char_name
    save_settings(S)


@st.cache_data(ttl=3600, max_entries=100, show_spinner="Analysing recipes (first time also fetches vendor prices)...")
def run_analysis(cfg_json, bust):
    c = ca.make_cfg(**json.loads(cfg_json))
    return ca.analyze(get_data(c.region, c.house, c.profession, c.lookback, bust), c)


def usual(item):
    v = [x for x in ca.series(data, cfg, item)[1] if x]
    return st_median(v) if v else None


def watch_add(item, name, target):
    S.setdefault("watch", {}).setdefault(str(ss.house), {})[str(item)] = dict(name=name, target=int(target))
    save_settings(S)


out, skipped = run_analysis(json.dumps(vars(cfg), sort_keys=True), ss.bust)
if not ss.drops:
    out = [x for x in out if not x["taught_by"]]
st.title(f"{data['label']} - {cfg.profession.title()}")
wl = S.get("watch", {}).get(str(ss.house), {})
hits = [(w["name"], data["cur"].get(int(k), {}).get("minp"), w["target"]) for k, w in wl.items()
        if (data["cur"].get(int(k), {}).get("minp") or 10**12) <= w["target"]]
if hits:
    st.success("Price alert - buy now: " + ", ".join(f"{n} at {ca.gold(p)} (target {ca.gold(t)})" for n, p, t in hits))
good = sorted([x for x in out if x["tab"] in ("Craft Now", "Learn Recipes", "Level Profession")],
              key=lambda x: -(x["sust_day"] or 0))
if good:
    st.success(f"{len(good)} recipes pass your filters. Best picks:")
    for col, x in zip(st.columns(min(3, len(good))), good):
        col.metric(x["recipe"], f"{ca.gold(x['cons_after'])} / craft", f"{x['tab']} · {ca.pct(x['med_roi'])} margin")
else:
    st.warning("Nothing passes these filters. Try 'Relaxed' in the sidebar, or look at the Risky tab.")
    fails = {}
    for x in out:
        for k, v in x["passes"].items():
            if not v and x["listed"]:
                fails[WHY[k]] = fails.get(WHY[k], 0) + 1
    st.caption("Recipes held back by: " + ", ".join(f"{k} ({v})" for k, v in sorted(fails.items(), key=lambda t: -t[1])))
st.caption(f"Sales/day = {ca.DEMAND_SCOPE}. Prices: 'now' = lowest buyout; history = daily market value. "
           f"Income uses an ASSUMED capture share, not a prediction. Skipped: {skipped}.")

COLS = {"Recipe": "recipe", "Source": "source", "Profit / craft (g)": "cons", "Margin %": "roi", "Est. sales/day": "demand_day",
        "Supply (days)": "supply_days", "Start with": "batch", "Recipe cost (g)": "rcost", "Notes": "flags",
        "Skill req": "req_bound", "Type": "category", "Status": "status", "ROI after drop %": "droi",
        "Verdict": "verdict", "Profit now (g)": "now", "Lost deposit (g)": "dep", "Assumed income/day (g)": "inc"}


def frame(rows):
    g = lambda v: None if v is None else v / G
    d = [dict(recipe=x["recipe"], category=x["category"], status=x["status"], req_bound=x["req_bound"],
              roi=None if x["med_roi"] is None else x["med_roi"] * 100,
              droi=None if x["drop_med_roi"] is None else x["drop_med_roi"] * 100, now=g(x["cur_profit"]),
              cons=g(x["cons_after"]), dep=g(x["lost_deposit"]), demand_day=x["demand_day"],
              supply_days=x["supply_days"], batch=x["batch"], inc=g(x["sust_day"]), rcost=g(x["recipe_price"]),
              source=("Trainer" if not x["taught_by"] else "Recipe item (buy on AH)" if x["recipe_price"]
                    else "DROP/VENDOR recipe (not on AH)"), verdict=x["tab"] or "Rejected", flags="; ".join(WHY.get(f, f) for f in x["flags"]) or "OK") for x in rows]
    return pd.DataFrame(d, columns=list(COLS.values())).rename(columns={v: k for k, v in COLS.items()})


def explain(r):
    """Plain-English reasons a recipe is not recommended."""
    why = []
    if not r["listed"]:
        why.append("Nobody is selling this item right now, so there is no price to verify.")
    if r["days"] and r["days"] < cfg.min_days:
        why.append(f"Only {r['days']} days of price history.")
    if r["passes"]["current_price"] is False and r["listed"]:
        why.append("A material has no current listing.")
    if r["med_cost"] and r["cost"] and r["cost"] > r["med_cost"] * 1.25:
        why.append(f"Materials cost {ca.gold(r['cost'])} now vs {ca.gold(r['med_cost'])} usually "
                   f"(+{(r['cost'] / r['med_cost'] - 1) * 100:.0f}%). Waiting for material prices to fall may fix this.")
    if r["max_cost"] and r["cost"] and r["cost"] > r["max_cost"]:
        why.append(f"Needs materials at or below {ca.gold(r['max_cost'])} to pass the margin and price-drop tests.")
    if r["cur_sell"] and r["hist_price"] and r["cur_sell"] > r["hist_price"] * 1.3:
        why.append(f"Lowest buyout {ca.gold(r['cur_sell'])} is far above the usual {ca.gold(r['hist_price'])}; "
                   "I only count the usual price.")
    if not r["passes"]["sales"] and r["listed"]:
        why.append(f"Low demand: ~{r['demand_day']:.1f} sales/day (regional estimate, below your {cfg.min_sales:g} minimum).")
    if r["supply_days"] and r["supply_days"] > 3:
        why.append(f"Crowded: {r['supply_days']:.0f} days of supply already listed.")
    if not r["passes"]["deposit_known"] and r["listed"]:
        why.append("Vendor price unknown, so deposit loss could not be estimated.")
    if r["recipe_price"] is None and r["taught_by"]:
        why.append("Recipe price/source is unknown (not on the AH).")
    return why


def detail(r):
    st.subheader(r["recipe"])
    st.markdown(f"Makes [{r['pname']}]({ca.ITEM_URL.format(r['product'])}) x{r['qty_made']} · {r['category']} · "
                f"{r['status']} · skill req {r['req'] if r['req'] is not None else '<= ' + str(r['req_bound']) + ' (trainer; exact req unknown)'}")
    m = st.columns(5)
    m[0].metric("Profit now (exec.)", ca.gold(r["cur_profit"]))
    m[1].metric("Conservative after deposit", ca.gold(r["cons_after"]))
    m[2].metric("Hist. ROI / after drop", f"{ca.pct(r['med_roi'])} / {ca.pct(r['drop_med_roi'])}")
    m[3].metric("Supply (days)", "n/a" if r["supply_days"] is None else f"{r['supply_days']:.1f}")
    m[4].metric("Suggested first batch", r["batch"])
    if r["tab"] in (None, "Risky Crafts"):
        st.info("**Why not recommended?**\n\n" + "\n".join("- " + w for w in explain(r)))
    elif r["flags"]:
        st.warning("Notes: " + "; ".join(WHY.get(f, f) for f in r["flags"]))
    win = st.radio("History window", [7, 30], horizontal=True, key=f"win{r['product']}{r['recipe_id']}")
    days, mkt = ca.series(data, cfg, r["product"], "mkt", win)
    _, minp = ca.series(data, cfg, r["product"], "minp", win)
    _, med = ca.series(data, cfg, r["product"], "med", win)
    _, cost = ca.cost_series(data, cfg, r)
    idx = pd.to_datetime(days, unit="s")
    c1, c2 = st.columns(2)
    with c1:
        st.caption("Product price (gold): lowest / market value / median")
        st.line_chart(pd.DataFrame({"lowest": [v and v / G for v in minp], "market": [v and v / G for v in mkt],
                                    "median": [v and v / G for v in med]}, index=idx))
    with c2:
        st.caption("Material cost vs net sale value per craft (gold, after AH fee)")
        net = [None if v is None else v * r["qty_made"] * (1 - cfg.ah_cut) / G for v in mkt]
        cc = [None if v is None else v / G for v in cost[-win:]]
        st.line_chart(pd.DataFrame({"materials": cc, "net sale": net,
                                    "profit": [None if a is None or b is None else a - b for a, b in zip(net, cc)]}, index=idx))
    st.markdown("**Competition & demand**")
    st.write(f"{r['qty_listed']} units in {r['auctions']} auctions listed; est. sales/day {r['demand_day']:.1f} "
             f"(*{ca.DEMAND_SCOPE}*). Lowest buyout now {ca.gold(r['cur_sell'])} vs historical market value "
             f"{ca.gold(r['hist_price'])} (conservative sell price used: {ca.gold(r['cons_sell'])}).")
    n = max(r["batch"], 1)
    st.markdown(f"**Shopping list** for {n} craft(s) at current lowest buyouts (depth beyond the cheapest listing is unknown)")
    med = usual
    sl = pd.DataFrame([dict(Material=nm, Need=q * n, Listed=have, **{"Unit (g)": None if p is None else p / G},
                            **{"Usual (g)": None if not med(rid) else med(rid) / G},
                            **{"Now vs usual %": None if p is None or not med(rid) else (p / med(rid) - 1) * 100},
                            **{"Line (g)": None if p is None else p * q * n / G},
                            Note="NO LISTING" if p is None else "short supply" if (have or 0) < q * n else "")
                       for rid, nm, q, p, have in r["reagents"]])
    st.dataframe(sl, hide_index=True, width="stretch")
    tot = sum(p * q * n for _, _, q, p, _ in r["reagents"] if p)
    unpriced = any(p is None for *_, p, _ in r["reagents"])
    st.write(f"Total {ca.gold(tot)}{' + unpriced items' if unpriced else ''}" +
             (f" vs budget {ca.gold(cfg.budget)}" if cfg.budget else ""))
    if st.button("Watch these materials", key=f"w{r['recipe_id']}{r['product']}",
                 help="Alerts when each material is 10% below its usual price"):
        for rid, nm, *_ in r["reagents"]:
            if med(rid):
                watch_add(rid, nm, med(rid) * 0.9)
        st.toast("Added to Price Alerts")
    st.markdown("**Recipe acquisition**")
    if r["taught_by"]:
        st.write(f"Taught by item(s) {', '.join(f'[{i}]({ca.ITEM_URL.format(i)})' for i in r['taught_by'])} · price on AH: "
                 f"{ca.gold(r['recipe_price']) if r['recipe_price'] else 'unknown'} · source: {r['recipe_source']}"
                 + (f" · payback ≈ {r['recipe_price'] / r['cons_after']:.0f} crafts"
                    if r["recipe_price"] and (r["cons_after"] or 0) > 0 else ""))
    else:
        st.write("Learned from a trainer; trainer cost and exact skill requirement are not in the API (unknown).")


q = st.text_input("Search recipe, item or material", placeholder="e.g. sterling, mithril, bar").strip().lower()
hit = lambda x: not q or q in x["recipe"].lower() or q in x["pname"].lower() or any(q in rg[1].lower() for rg in x["reagents"])


@st.fragment
def show(tab, key, note):
    rows = [x for x in out if (x["tab"] == key or key == "All") and hit(x)]
    st.caption(note)
    if key == "Risky Crafts" and not q and not st.checkbox("Also show items nobody is selling (no price data)", False, key="exp"):
        rows = [x for x in rows if x["listed"]]
    rows.sort(key=lambda x: (x["sust_day"] is None, -(x["sust_day"] or 0), -(x["med_roi"] or -9)))
    if not rows:
        st.info("Nothing passes the current filters. Loosen them in the sidebar.")
        return
    df = frame(rows)
    ev = st.dataframe(df, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
                      key=f"df{key}", column_config={c: st.column_config.NumberColumn(format="%.2f")
                                                      for c in df.columns if "(g)" in c or "%" in c})
    if ev.selection.rows:
        detail(rows[ev.selection.rows[0]])
    else:
        st.caption("Click a row for price history, materials, shopping list and recipe info.")


t1, t2, t3, t4, t5, t6 = st.tabs(["Craft Now", "Learn Recipes", "Level Profession", "Risky Crafts", "All / Search", f"Price Alerts ({len(hits)} ready)" if hits else "Price Alerts"])
with t1:
    show(t1, "Craft Now", "Learned or trainer-accessible, skill requirement verified <= current skill, all filters pass.")
with t2:
    show(t2, "Learn Recipes", "Pass all filters; need a recipe item you have not learned (req <= current skill).")
with t3:
    show(t3, "Level Profession", "Pass all filters but need more skill (<= target skill). Trainer recipes show an upper bound only.")
with t4:
    show(t4, "Risky Crafts", "Fail at least one filter (see Flags) but are historically profitable, or have no listings (experimental). Not recommended.")
with t5:
    show(t5, "All", "Every recipe, including rejected ones. Use the search box above to find a specific item.")
with t6:
    st.caption("Alerts show here and at the top while this page is open. Prices refresh hourly.")
    q2 = st.text_input("Add a material", placeholder="e.g. silver bar", key="wsearch").strip().lower()
    if q2:
        found = {f"{d['name']} (now {ca.gold(d['minp'])})": (i, d["name"]) for i, d in data["cur"].items()
                 if q2 in d["name"].lower() and d.get("minp")}
        if found:
            lab = st.selectbox("Pick item", list(found)[:30])
            iid, nm = found[lab]
            u = usual(iid)
            tg = st.number_input("Alert when price is at or below (gold)", 0.0, 1e6, round((u or 0) * 0.9 / G, 2), 0.01)
            st.caption(f"Usual price: {ca.gold(u)}")
            if st.button("Add alert"):
                watch_add(iid, nm, tg * G)
                st.rerun()
        else:
            st.info("No listed item matches.")
    if wl:
        rows = []
        for k, w in wl.items():
            c = data["cur"].get(int(k), {})
            u = usual(int(k))
            now_p = c.get("minp")
            rows.append({"Material": w["name"], "Now (g)": now_p and now_p / G, "Usual (g)": u and u / G,
                         "Target (g)": w["target"] / G, "Status": "BUY NOW" if now_p and now_p <= w["target"]
                         else "no listing" if not now_p else "waiting", "Remove": False, "_id": k})
        df = pd.DataFrame(rows)
        ed = st.data_editor(df.drop(columns="_id"), hide_index=True, width="stretch", key="wl",
                            disabled=["Material", "Now (g)", "Usual (g)", "Status"],
                            column_config={c: st.column_config.NumberColumn(format="%.2f") for c in ("Now (g)", "Usual (g)", "Target (g)")})
        changed = False
        for (_, row), k in zip(ed.iterrows(), df["_id"]):
            if row["Remove"]:
                wl.pop(k)
                changed = True
            elif abs(row["Target (g)"] * G - wl[k]["target"]) > 0.5:
                wl[k]["target"] = int(row["Target (g)"] * G)
                changed = True
        if changed:
            save_settings(S)
            st.rerun()
    else:
        st.info("No alerts yet. Search a material above, or open a recipe and press 'Watch these materials'.")
