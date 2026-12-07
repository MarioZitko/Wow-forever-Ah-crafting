"""Local Streamlit dashboard on top of craft_analyzer.py.
Data by Umbral Market - https://umbralmarket.com/forever
"""
import json, os, time
from statistics import median as st_median
from urllib.parse import urlparse

import altair as alt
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
DEFAULT_CHAR = dict(region="eu", house=113, profession="blacksmithing", skill=155, budget=50.0,
                    preset="Balanced", min_roi=15, min_sales=2.0, min_profit_days=60, price_drop=10, deposit_rate=30,
                    failed_listings=1, capture_share=10, lookback=14, unlocked=[],
                    known=[])
MAX_SKILL = 999  # no skill cap: you keep levelling, so every recipe above your skill is a future option
NEW = "+ New character"

st.set_page_config(page_title="Craft Profit Dashboard", layout="wide")
PRESETS = {"Strict": (30, 5.0, 80, 20), "Balanced": (15, 2.0, 60, 10), "Relaxed": (5, 1.0, 50, 0)}
FILTERS = ("min_roi", "min_sales", "min_profit_days", "price_drop")
WHY = dict(hist_data="too little price history", current_price="no current price", sales="low sales",
           roi="low profit margin", freq="not profitable most days", drop="loses money if price drops",
           deposit_known="deposit unknown", conservative="loses money at a safe sell price",
           skill_req="skill requirement unknown", profit="below min profit margin", budget="over budget")
WARN = ("crowded", "volatile", "24h move", "loses money at avg", "price spike")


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
ss = st.session_state
if "init" not in ss:
    ss.update(DEFAULT_CHAR)
    ss.update(S["characters"].get(S["last"] or "", {}))
    ss.update(char_name=S["last"] or "My character", init=True, bust=0)


# character profile callbacks: run before the script, so they may set widget state
def pick_char():
    if ss.char_pick != NEW:
        ss.update(S["characters"][ss.char_pick], char_name=ss.char_pick)


def new_char():
    name = ss.new_char.strip()
    if name:
        ss.char_name = ss.char_pick = name
        ss.new_char = ""


def delete_char():
    S["characters"].pop(ss.char_name, None)
    name = next(iter(S["characters"]), "My character")
    ss.update(S["characters"].get(name, {}), char_name=name, char_pick=name)
    S["last"] = name
    save_settings(S)


@st.cache_data(ttl=3600, show_spinner="Loading Umbral Market data...")
def get_houses(region):
    return ca.fetch("houses", {"region": region}, CACHE, 1, ca.DEFAULTS["ua"], False)


@st.cache_resource(ttl=3600, show_spinner="Loading prices, recipes and history (cached 1 h)...")
def get_data(region, house, profession, lookback, bust):
    return ca.load_data(ca.make_cfg(region=region, house=house, profession=profession, lookback=lookback,
                                    cache_dir=CACHE, refresh=bust > 0))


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
    ss.skill = st.number_input("Skill", 0, 300, ss.skill)
    ss.budget = st.number_input("Budget (gold)", 0.0, 1e6, float(ss.budget), 10.0, help="0 = no limit")
    picky = st.container()  # filled after the Filters expander, so it reflects this run's slider values
    with st.expander("Assumptions"):
        ss.deposit_rate = st.slider("Deposit % of vendor price", 0, 100, ss.deposit_rate)
        ss.failed_listings = st.number_input("Lost listings per craft", 0, 10, ss.failed_listings)
        ss.capture_share = st.slider("Market capture %", 1, 100, ss.capture_share,
                                     help="Share of the regional sales estimate you expect to make")
        ss.lookback = st.select_slider("History window (days)", [7, 14, 30, 60, 90], ss.lookback,
                                     help="Days of history for the charts and risk warnings. Profit uses current prices.")
    with st.expander("Filters"):
        ss.min_roi = st.slider("Min profit margin (%)", 0, 300, ss.min_roi,
                               help="Hard filter, with budget, skill and access. Profit at the current safe sell price "
                                    "after the AH cut, before deposits.")
        st.caption("Risk warnings only (never hide a recipe):")
        ss.min_sales = st.number_input("Min est. sales/day", 0.0, 1000.0, float(ss.min_sales))
        ss.min_profit_days = st.slider("Profitable on at least (% of days)", 0, 100, ss.min_profit_days)
        ss.price_drop = st.slider("Still profit if price drops (%)", 0, 60, ss.price_drop)
    # the preset shown is derived from the filter values, so editing a filter shows "Custom"
    ss.preset = next((k for k, v in PRESETS.items() if v == tuple(ss[f] for f in FILTERS)), "Custom")
    opts = list(PRESETS) + ["Custom"]
    pick = picky.radio("How picky?", opts, opts.index(ss.preset), horizontal=True,
                       help="Strict = proven and safe. Balanced = default. Relaxed = more options, riskier.")
    if pick != ss.preset and pick in PRESETS:
        ss.update(zip(FILTERS, PRESETS[pick]), preset=pick)
        st.rerun()

cfg = ca.make_cfg(region=ss.region, house=ss.house, profession=ss.profession, skill=ss.skill, max_skill=MAX_SKILL,
                  budget=ss.budget * G if ss.budget else None, lookback=ss.lookback,
                  min_roi=ss.min_roi / 100, min_sales=ss.min_sales, min_profit_days=ss.min_profit_days / 100,
                  price_drop=ss.price_drop / 100, deposit_rate=ss.deposit_rate / 100,
                  failed_listings=ss.failed_listings, capture_share=ss.capture_share / 100, cache_dir=CACHE)
data = dict(get_data(ss.region, ss.house, ss.profession, ss.lookback, ss.bust))
data["fah_sold"] = ca.fah_sales(cfg, ca.products(data))  # from disk at once; refreshes in the background when old

with st.sidebar:
    with st.expander("Profile & data"):
        names = list(dict.fromkeys(list(S["characters"]) + [ss.char_name]))
        if ss.get("char_pick") != NEW:
            ss.char_pick = ss.char_name
        st.selectbox("Character", names + [NEW], key="char_pick", on_change=pick_char)
        if ss.char_pick == NEW:
            st.text_input("Name", key="new_char", placeholder="e.g. alt name")
            st.button("Save current settings as new character", on_click=new_char)
        st.button("Delete this character", on_click=delete_char, disabled=len(S["characters"]) < 2)
        if not LOCAL:
            st.caption("Settings and alerts live in this browser session only. Export to keep them.")
            st.download_button("Export my settings", json.dumps(S), "craft-settings.json", "application/json")
            up = st.file_uploader("Import settings", type="json")
            if up is not None and ss.get("_imp") != (up.name, up.size):
                try:
                    new = json.load(up)
                    S.clear()
                    S.update(new)
                    ss.update(S["characters"].get(S.get("last") or "", {}), char_name=S.get("last") or "My character")
                    ss["_imp"] = (up.name, up.size)
                    st.rerun()
                except (ValueError, AttributeError, KeyError):
                    st.error("Not a valid settings file.")
        age = time.time() - data["fetched_ts"]
        st.caption(f"Prices fetched {time.strftime('%H:%M', time.localtime(data['fetched_ts']))} ({age / 60:.0f} min ago)")
        if LOCAL and st.button("Refresh prices", disabled=age < 600, help="Available 10 min after a fetch; source updates hourly"):
            ss.bust += 1
            st.rerun()
    st.markdown("[Data by Umbral Market](https://umbralmarket.com/forever)" + (
        " · [Sales/day by Forever AH](https://forever-ah.com) (Blizzard Battle.net API)" if data["fah_sold"] else ""))


@st.cache_data(ttl=3600, max_entries=100, show_spinner="Analysing recipes (first time also fetches tooltips)...")
def run_analysis(cfg_json, bust, fah_json):
    c = ca.make_cfg(**json.loads(cfg_json))
    fah = {int(k): v for k, v in json.loads(fah_json).items()}
    return ca.analyze(dict(get_data(c.region, c.house, c.profession, c.lookback, bust), fah_sold=fah), c)


def usual(item):
    v = [x for x in ca.series(data, cfg, item)[1] if x]
    return st_median(v) if v else None


def watch_add(item, name, target):
    S.setdefault("watch", {}).setdefault(str(ss.house), {})[str(item)] = dict(name=name, target=int(target))
    save_settings(S)


out, skipped = run_analysis(json.dumps(vars(cfg), sort_keys=True), ss.bust, json.dumps(data["fah_sold"], sort_keys=True))


@st.fragment(run_every=15)
def fah_watch():
    """While Forever AH loads in the background, check every 15 s and redraw the page once it is done."""
    if not ca.fah_loading(cfg):
        st.rerun(scope="app")
    st.caption("⏳ Loading sales/day for this auction house from Forever AH in the background (the site is slow, "
               "about 2 min). Until then rows use the TSM regional estimate; the page updates by itself.")


if ca.fah_loading(cfg):
    fah_watch()
st.title(f"{data['label']} - {cfg.profession.title()} - {ss.char_name}")

fc1, fc2 = st.columns([3, 2], vertical_alignment="bottom")
q = fc1.text_input("Search recipe, item or material", placeholder="e.g. sterling, mithril, bar").strip().lower()
reps = sorted({x["rep_faction"] for x in out if x["rep_faction"] and not x["hidden"]})
ss.unlocked = fc2.multiselect("Reputations I have unlocked", reps, [u for u in ss.unlocked if u in reps],
                              help="Recipes that need one of these count as unlocked (no 🔒)")
for x in out:  # cheap re-placement, so unlocking or learning does not rerun the analysis
    ca.place(x, cfg.skill, ss.unlocked, data["faction"], ss.known)
out = [x for x in out if not x["hidden"]]

# settings are saved automatically
snap = {k: ss[k] for k in DEFAULT_CHAR}
if S["characters"].get(ss.char_name) != snap or S["last"] != ss.char_name:
    S["characters"][ss.char_name], S["last"] = snap, ss.char_name
    save_settings(S)

wl = S.get("watch", {}).get(str(ss.house), {})
hits = [(w["name"], data["cur"].get(int(k), {}).get("minp"), w["target"]) for k, w in wl.items()
        if (data["cur"].get(int(k), {}).get("minp") or 10**12) <= w["target"]]
if hits:
    st.success("Price alert - buy now: " + ", ".join(f"{n} at {ca.gold(p)} (target {ca.gold(t)})" for n, p, t in hits))
good = sorted([x for x in out if x["tab"] == "Craft now"], key=lambda x: -(x["sust_day"] or 0))
gated = sum(x["tab"] == "Learn recipes" for x in out)
if good:
    st.success(f"{len(good)} recipes pass your filters. Best picks:")
    for col, x in zip(st.columns(min(3, len(good))), good):
        col.metric(x["recipe"], f"{ca.gold(x['sust_day'])} / day (est.)",
                   f"{ca.gold(x['cons_after'])} / craft · {ca.pct(x['cur_margin'])} margin")
elif gated:
    st.info(f"{gated} recipes pass your filters but you have not learned them yet. See the Learn recipes tab, "
            "or click a recipe there and switch on 'I have learned this plan'.")
else:
    st.warning("Nothing passes these filters. Try 'Relaxed' in the sidebar, or look at the Risky tab.")
    fails = {}
    for x in out:
        for k in ca.HARD:
            if not x["passes"].get(k, True) and x["listed"]:
                fails[WHY[k]] = fails.get(WHY[k], 0) + 1
    st.caption("Recipes held back by: " + ", ".join(f"{k} ({v})" for k, v in sorted(fails.items(), key=lambda t: -t[1])))
with st.popover("How these numbers are made"):
    st.markdown(f"- **Sales/day** = {ca.DEMAND_HOUSE} ({len(data['fah_sold'])} items). Items it lacks, or when "
                f"Forever AH is unreachable, use the {ca.DEMAND_SCOPE}.\n"
                f"- **Profit/craft** = current lowest buyout of the product minus materials at their current lowest "
                f"buyouts (same basis on both sides), after the 5% AH cut and an assumed lost deposit (when the vendor price is known). "
                f"Spike guard: the sell price counts at most {ca.SPIKE:g}x its median of the last {ca.RECENT} days.\n"
                "- **Hard filters:** budget (material cost per craft), skill, recipe access and the minimum profit "
                "margin. Sales, price history, supply, price-drop resistance and lost deposits are **risk warnings** "
                "(Risks column, ⚠️), never a reason to hide a recipe.\n"
                f"- **Profit/day (est.)** = profit/craft x sales/day x your assumed capture share ({ss.capture_share}%). "
                "A ranking aid, not a prediction; the capture share never decides which recipes are shown.\n"
                "- **Access** comes from the recipe item's tooltip (binding, reputation, specialisation). "
                "Vendor and zone notes come from `recipe_sources.json`, not from the API.\n"
                f"- Skipped: {skipped}.")


def skill_text(x):
    """Requirement (<= for trainer upper bounds) plus the skill-up colour at your actual skill."""
    req = "?" if x["req_bound"] is None else f"{'' if x['req'] is not None else '<='}{x['req_bound']}"
    if x["req_bound"] is not None and x["req_bound"] > cfg.skill:
        return f"{req} (+{x['req_bound'] - cfg.skill})"  # skill points still to level
    return f"{req} {x['difficulty']}"


def skillup_text(x):
    return "unknown" if x["skillup"] is None else f"{x['skillup'] * 100:.0f}% ({x['skillup_basis']})"


def risks(x):
    """Risk indicators of a row: failed informational checks plus market warnings."""
    return [WHY[f] for f in x["flags"] if f in ca.RISKS] + [f for f in x["flags"] if f.startswith(WARN)]


def icon(x):
    if x["pass_all"] and not x["learned"] and x["obtainable"] != "yes":
        return "🔒"
    if x["tab"] in (None, "Risky") or risks(x):
        return "⚠️"
    return "✅"


GOLD = ("Cost/skill point", "Profit/day (est.)", "Profit/craft", "Profit at avg sale", "Profit now", "Lost deposit", "Recipe cost")
FMT = {**{c: "%.2f g" for c in GOLD}, "Margin": "%.0f%%", "ROI after drop": "%.0f%%", "Sales/day": "%.1f",
       "Supply (days)": "%.1f", "Crafts/day": "%.2f", "Sale rate": "%.2f"}


def frame(rows, wide):
    g = lambda v: None if v is None else v / G
    pc = lambda v: None if v is None else v * 100
    d = []
    for x in rows:
        r = {"Recipe": f"{icon(x)} {x['recipe']}", "Access": ca.access_text(x), "Skill": skill_text(x),
             "Profit/day (est.)": g(x["sust_day"]), "Profit/craft": g(x["cons_after"]), "Margin": pc(x["cur_margin"]),
             "Sales/day": x["demand_day"], "Supply (days)": x["supply_days"], "Risks": "; ".join(risks(x)),
             "Skill-up chance": skillup_text(x), "Cost/skill point": g(x["cost_per_point"])}
        if wide:
            r.update({"Start with": x["batch"], "Crafts/day": x["crafts_day"], "Sale rate": x["sale_rate"],
                      "Profit at avg sale": g(x["avg_sale_profit"]), "Type": x["category"], "Item level": x["ilvl"],
                      "Req. level": x["req_level"], "ROI after drop": pc(x["drop_med_roi"]),
                      "Profit now": g(x["cur_profit"]), "Lost deposit": g(x["lost_deposit"]),
                      "Recipe cost": g(x["recipe_price"]), "Verdict": x["tab"] or "Rejected",
                      "Levelling basis": x["level_basis"],
                      "Notes": "; ".join(WHY.get(f, f) for f in x["flags"])})
        d.append(r)
    df = pd.DataFrame(d)
    for c in df.columns:
        if c in FMT or c in ("Start with", "Item level", "Req. level"):
            df[c] = pd.to_numeric(df[c], errors="coerce")  # NaN shows as an empty cell, never "None"
    return df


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
    if r["spike"]:
        why.append(f"Lowest buyout {ca.gold(r['cur_sell'])} is a spike over the last {ca.RECENT} days "
                   f"({ca.gold(r['recent_price'])}); I count at most {ca.gold(r['cons_sell'])}.")
    if not r["passes"]["sales"] and r["listed"]:
        why.append(f"Low demand: ~{r['demand_day']:.1f} sales/day (regional estimate, below your {cfg.min_sales:g} minimum).")
    if r["supply_days"] and r["supply_days"] > 3:
        why.append(f"Crowded: {r['supply_days']:.0f} days of supply already listed.")
    if not r["passes"]["deposit_known"] and r["listed"]:
        why.append("Vendor price unknown, so deposit loss could not be estimated.")
    return why


def access_lines(r):
    """What it takes to learn the recipe, each fact with its source."""
    out = [f"**Access:** {ca.access_text(r)} · obtainable: **{r['obtainable']}**"]
    if r["access"] == "trainer":
        out.append("Learned from a trainer; trainer cost and exact skill requirement are not in the API.")
    else:
        items = ", ".join(f"[{i}]({ca.ITEM_URL.format(i)})" for i in r["taught_by"])
        out.append(f"Taught by item {items} (binding and requirements from its tooltip). AH price: "
                   f"{ca.gold(r['recipe_price']) if r['recipe_price'] else 'not listed'}"
                   + (f" · payback ≈ {r['recipe_price'] / r['cons_after']:.0f} crafts"
                      if r["recipe_price"] and (r["cons_after"] or 0) > 0 else ""))
        if r["access"] in ("bop", "unknown") or r["access_extra"]:
            out.append("Where the recipe drops or is sold is not in the API: unknown unless noted below.")
    if r["source_note"]:
        refs = [u for u in (r["source_ref"], r.get("vendor_ref")) if u]
        out.append(f"{r['source_note']} (reported by " + ", ".join(
            f"[{urlparse(u).netloc}]({u})" for u in dict.fromkeys(refs)) + ", not from the API)")
    if r["difficulty"] == "grey":
        out.append("Grey at your skill: gives no skill-ups, profit only.")
    elif r["difficulty"] == "unknown":
        out.append("Skill-up thresholds missing in the API: difficulty unknown.")
    elif r["difficulty"] in ("yellow", "green"):
        out.append(f"Skill-up chance {skillup_text(r)}: the yellow/green formula is the Classic rule, not verified "
                   "for Forever; the green threshold is estimated (API gives only yellow and grey).")
    return out


# chart colours: series slots 1-2 of the validated dataviz palette (dark steps, pass CVD and contrast checks)
BLUE, ORANGE, MUTED = "#338ced", "#e76624", "#8a8a8a"
X = alt.X("day:N", sort=None, title=None, axis=alt.Axis(labelAngle=0, labelOverlap="greedy", ticks=False))


def lines(df, cols, colors, zero=True):
    """Two gold lines with a hover rule that shows every value of that day."""
    hover = alt.selection_point(nearest=True, on="pointerover", fields=["day"], empty=False)
    base = alt.Chart(df).encode(x=X)
    ln = base.transform_fold(cols, as_=["series", "gold"]).mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=36)).encode(
        y=alt.Y("gold:Q", title="gold", scale=alt.Scale(zero=zero), axis=alt.Axis(format=",.2~f", tickCount=5)),
        color=alt.Color("series:N", scale=alt.Scale(domain=cols, range=colors),
                        legend=alt.Legend(orient="top", title=None, symbolType="stroke")))
    tips = [alt.Tooltip("day:N", title="Day")] + [alt.Tooltip(f"{c}:Q", format=".2f", title=f"{c} (g)")
                                                  for c in df.columns if c not in ("day", "Listed")]
    rule = base.mark_rule(color=MUTED, strokeWidth=1).encode(
        opacity=alt.condition(hover, alt.value(0.6), alt.value(0)), tooltip=tips).add_params(hover)
    return ln, rule


TITLE = lambda t: alt.Title(t, anchor="start", fontSize=14)


def profit_chart(df):
    ln, rule = lines(df, ["Sale value", "Material cost"], [BLUE, ORANGE])
    gap = alt.Chart(df).mark_area(opacity=0.15, color=BLUE).encode(x=X, y="Material cost:Q", y2="Sale value:Q")
    return alt.layer(gap, ln, rule).properties(title=TITLE("Profit per craft: sale value vs material cost"), height=290)


def price_chart(df, avg):
    ln, rule = lines(df, ["Market", "Lowest"], [BLUE, ORANGE], zero=False)  # price moves matter here, not size
    layers = [ln, rule]
    if avg:
        ref = alt.Chart(pd.DataFrame({"y": [avg], "t": [f"TSM avg sale {avg:.2f} g"]}))
        layers += [ref.mark_rule(color=MUTED, strokeDash=[4, 4]).encode(y="y:Q"),
                   ref.mark_text(align="left", dx=4, dy=-7, color=MUTED, fontSize=11).encode(x=alt.value(0), y="y:Q", text="t:N")]
    top = alt.layer(*layers).properties(height=200, title=TITLE("Product price"))
    bars = alt.Chart(df).mark_bar(color=MUTED, cornerRadiusTopLeft=3, cornerRadiusTopRight=3).encode(
        x=X, y=alt.Y("Listed:Q", title="listed", axis=alt.Axis(tickCount=3)),
        tooltip=[alt.Tooltip("day:N", title="Day"), alt.Tooltip("Listed:Q", title="Units listed")]).properties(height=90, title=TITLE("Units listed per day (not sales)"))
    return top, bars  # two charts, so each one fills the column width



def detail(r):
    st.subheader(r["recipe"])
    if r["access"] != "trainer":  # trainer recipes always count as learned
        k = str(r["recipe_id"])
        if st.toggle("I have learned this plan", r["learned"], key=f"learn{k}",
                     help="Learned plans move to Craft now and Level profession. Saved with your character.") != r["learned"]:
            ss.known = [x for x in ss.known if x not in (k, r["recipe"])] if r["learned"] else ss.known + [k]
            st.rerun(scope="app")  # whole page, so every tab re-sorts the recipe
    st.markdown(f"Makes [{r['pname']}]({ca.ITEM_URL.format(r['product'])}) x{r['qty_made']} · {r['category']}"
                + (f" · item level {r['ilvl']}" if r["ilvl"] else "") + (f" · requires level {r['req_level']}" if r["req_level"] else "")
                + f" · skill {r['req'] if r['req'] is not None else '<= ' + str(r['req_bound']) + ' (trainer; exact req unknown)'}"
                + f" · verdict: {r['tab'] or 'Rejected'}")
    m = st.columns(6)
    m[0].metric("Profit/day (est.)", ca.gold(r["sust_day"]))
    m[1].metric("Profit/craft", ca.gold(r["cons_after"]), help="Conservative sell price, after AH cut and lost deposit")
    m[2].metric("Crafts/day (est.)", f"{r['crafts_day']:.2f}", help="Sales/day x your capture share")
    warn = r["avg_sale_profit"] is not None and r["avg_sale_profit"] <= 0
    m[3].metric("Profit at avg sale" + (" ⚠️" if warn else ""), ca.gold(r["avg_sale_profit"]),
                help="At TSM's regional average sale price. Information only; not used by any check.")
    m[4].metric("Supply (days)", "n/a" if r["supply_days"] is None else f"{r['supply_days']:.1f}")
    m[5].metric("Start with", r["batch"])
    st.caption(f"Profit now {ca.gold(r['cur_profit'])} · margin {ca.pct(r['cur_margin'])} (usual {ca.pct(r['med_roi'])}), after a price drop "
               f"{ca.pct(r['drop_med_roi'])} · lost deposit {ca.gold(r['lost_deposit'])} · recipe cost "
               f"{ca.gold(r['recipe_price'])}")
    if r["tab"] in (None, "Risky"):
        st.info("**Why not recommended?**\n\n" + "\n".join("- " + w for w in explain(r)))
    elif r["flags"]:
        st.warning("Notes: " + "; ".join(WHY.get(f, f) for f in r["flags"]))
    st.markdown("\n\n".join(access_lines(r)))

    st.markdown("**Price & supply**")
    win = st.radio("History window", [7, 30], horizontal=True, key=f"win{r['product']}{r['recipe_id']}")
    days, mkt = ca.series(data, cfg, r["product"], "mkt", win)
    _, minp = ca.series(data, cfg, r["product"], "minp", win)
    _, qty = ca.series(data, cfg, r["product"], "qty", win)
    _, cost = ca.cost_series(data, cfg, r)
    g = lambda v: None if v is None else v / G
    day = pd.to_datetime(days, unit="s").strftime("%b %d").tolist()
    net = [g(v and v * r["qty_made"] * (1 - cfg.ah_cut)) for v in mkt]
    mat = [g(v) for v in cost[-win:]]
    prof = pd.DataFrame({"day": day, "Sale value": net, "Material cost": mat,
                         "Profit": [None if a is None or b is None else a - b for a, b in zip(net, mat)]})
    price = pd.DataFrame({"day": day, "Market": [g(v) for v in mkt], "Lowest": [g(v) for v in minp], "Listed": qty})
    c1, c2 = st.columns(2)
    with c1:
        st.altair_chart(profit_chart(prof), width="stretch")
    with c2:
        top, bars = price_chart(price, g(r["avg_sale"]))
        st.altair_chart(top, width="stretch", height=250)
        st.altair_chart(bars, width="stretch", height=150)
    st.caption(f"Sale value = market price x {r['qty_made']} after the 5% AH cut, before deposits. "
               f"Sales/day used: ~{r['demand_day']:.1f} ({r['demand_scope'].split(':')[0].split(';')[0]}); "
               f"TSM regional ~{r['tsm_sold'] or 0:.1f}/day per house, sale rate {ca.pct(r['sale_rate'])}. "
               f"Bars are units listed, not sales (there is no sales history). Now {r['qty_listed']} units in "
               f"{r['auctions']} auctions; lowest buyout {ca.gold(r['cur_sell'])}, usual {ca.gold(r['hist_price'])}, "
               f"last 3 days {ca.gold(r['recent_price'])}, sell price used {ca.gold(r['cons_sell'])}.")

    n = max(r["batch"], 1)
    st.markdown(f"**Shopping list** for {n} craft(s) at current lowest buyouts (depth beyond the cheapest listing is unknown)")
    sl = pd.DataFrame([dict(Material=nm, Need=q * n, Listed=have, **{"Unit": None if p is None else p / G},
                            **{"Usual": None if not usual(rid) else usual(rid) / G},
                            **{"Now vs usual": None if p is None or not usual(rid) else (p / usual(rid) - 1) * 100},
                            **{"Line": None if p is None else p * q * n / G},
                            Note="NO LISTING" if p is None else "short supply" if (have or 0) < q * n else "")
                       for rid, nm, q, p, have in r["reagents"]])
    st.dataframe(sl, hide_index=True, width="stretch", column_config={
        **{c: st.column_config.NumberColumn(format="%.2f g") for c in ("Unit", "Usual", "Line")},
        "Now vs usual": st.column_config.NumberColumn(format="%+.0f%%")})
    tot = sum(p * q * n for _, _, q, p, _ in r["reagents"] if p)
    unpriced = any(p is None for *_, p, _ in r["reagents"])
    st.write(f"Total {ca.gold(tot)}{' + unpriced items' if unpriced else ''}" +
             (f" vs budget {ca.gold(cfg.budget)}" if cfg.budget else ""))
    if st.button("Watch these materials", key=f"w{r['recipe_id']}{r['product']}",
                 help="Alerts when each material is 10% below its usual price"):
        for rid, nm, *_ in r["reagents"]:
            if usual(rid):
                watch_add(rid, nm, usual(rid) * 0.9)
        st.toast("Added to Price Alerts")


hit = lambda x: not q or q in x["recipe"].lower() or q in x["pname"].lower() or any(q in rg[1].lower() for rg in x["reagents"])
SORTS = {"Profit/day": "sust_day", "Profit/craft": "cons_after", "Margin": "cur_margin"}


@st.fragment
def show(key, note):
    lv = key == "Level profession"
    rows = [x for x in out if (x["level"] if lv else x["tab"] == key or key == "All") and hit(x)]
    st.caption(note)
    c1, c2, c3 = st.columns([3, 2, 2])
    fut = key == "Future opportunities"
    by = "cost_per_point" if lv else "req_bound" if fut else SORTS[c1.segmented_control("Sort by", list(SORTS), default="Profit/day",
                                                                    key=f"sort{key}") or "Profit/day"]
    wide = c2.checkbox("More columns", key=f"wide{key}")
    if key == "Risky" and not q and not c3.checkbox("Also show items nobody is selling", False, key="exp"):
        rows = [x for x in rows if x["listed"]]
    sign = 1 if lv or fut else -1  # levelling: cheapest point first; future: closest skill first
    rows.sort(key=lambda x: (x[by] is None, sign * (x[by] or 0), -(x["med_roi"] or -9)))
    if not rows:
        st.info("Nothing here with the current filters.")
        return
    df = frame(rows, wide)
    cc = {c: st.column_config.NumberColumn(format=f) for c, f in FMT.items() if c in df.columns}
    cc["Recipe"] = st.column_config.TextColumn(pinned=True)
    ev = st.dataframe(df, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
                      key=f"df{key}", column_config=cc)
    if ev.selection.rows and ev.selection.rows[0] < len(rows):  # a learned plan may just have left this tab
        detail(rows[ev.selection.rows[0]])
    else:
        st.caption("Click a row for price & supply, access, materials and a shopping list.")


share = f"Profit/day = profit/craft x estimated sales/day in this house x your assumed {ss.capture_share}% market share."
TABDEF = [("Craft now", "Learned recipes at your skill, within budget and above your minimum margin. ✅ no warnings · "
                        "⚠️ see the Risks column (low sales, thin history, crowded, volatile, fails the price-drop "
                        f"test...). {share}"),
          ("Learn recipes", "Pass the hard filters at your skill, but the plan is not marked learned (click the row, then switch on 'I have learned this plan'). 🔒 = needs a "
                            "reputation, a specialisation or a plan of unknown source."),
          ("Level profession", "Learned recipes that still give skill-ups, cheapest net cost per skill point first "
                               "(negative = earns gold). Sold on the AH only up to what the market absorbs; otherwise "
                               "vendored or assumed unsold. Orange/grey chances are game rules, yellow/green assumed."),
          ("Future opportunities", "Profitable recipes you unlock by levelling, closest first. Skill shows the points still needed (+N)."),
          ("Risky", "Within your skill but fail a hard filter (margin, budget or no current price), yet were "
                    "historically profitable or have no listings. Not recommended right now."),
          ("All", "Every recipe, including rejected ones. Use the search box to find a specific item.")]
cnt = {k: sum((x["level"] if k == "Level profession" else x["tab"] == k or k == "All") and hit(x) for x in out)
       for k, _ in TABDEF}
labels = [f"{'All / Search' if k == 'All' else k} ({cnt[k]})" for k, _ in TABDEF]
labels.append(f"Price Alerts ({len(hits)} ready)" if hits else "Price Alerts")
first = next((lab for lab, (k, _) in zip(labels, TABDEF) if cnt[k]), labels[0])
tabs = st.tabs(labels, default=first)
for t, (k, note) in zip(tabs, TABDEF):
    with t:
        show(k, note)
with tabs[-1]:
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
            rows.append({"Material": w["name"], "Now": now_p and now_p / G, "Usual": u and u / G,
                         "Target": w["target"] / G, "Status": "BUY NOW" if now_p and now_p <= w["target"]
                         else "no listing" if not now_p else "waiting", "Remove": False, "_id": k})
        df = pd.DataFrame(rows)
        ed = st.data_editor(df.drop(columns="_id"), hide_index=True, width="stretch", key="wl",
                            disabled=["Material", "Now", "Usual", "Status"],
                            column_config={c: st.column_config.NumberColumn(format="%.2f g") for c in ("Now", "Usual", "Target")})
        changed = False
        for (_, row), k in zip(ed.iterrows(), df["_id"]):
            if row["Remove"]:
                wl.pop(k)
                changed = True
            elif abs(row["Target"] * G - wl[k]["target"]) > 0.5:
                wl[k]["target"] = int(row["Target"] * G)
                changed = True
        if changed:
            save_settings(S)
            st.rerun()
    else:
        st.info("No alerts yet. Search a material above, or open a recipe and press 'Watch these materials'.")
