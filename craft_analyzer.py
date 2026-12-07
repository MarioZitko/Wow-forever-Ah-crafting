#!/usr/bin/env python3
"""Profession craft-profit screener for the WoW Forever auction house.

Data: Umbral Market API (https://umbralmarket.com/forever/developers).
Data by Umbral Market - https://umbralmarket.com/forever

Rate limits: one request per endpoint per run, cached on disk for --cache-hours
(default 1 h = one Blizzard scan). The User-Agent names this tool.

Example:
  python craft_analyzer.py --region eu --house 113 --profession blacksmithing \
      --skill 155 --max-skill 225
"""
import argparse, collections, gzip, hashlib, json, os, re, statistics as st, sys, threading, time, urllib.error, urllib.request, urllib.parse

BASE = "https://umbralmarket.com/api/forever/v1"
FAH = "https://forever-ah.com/v1"  # Forever AH: per-house sold/day (free, no key, ~1 request/s, credit required)
FAH_CREDIT = "Sales/day by Forever AH - https://forever-ah.com (Blizzard Battle.net API)"
CREDIT = "Data by Umbral Market - https://umbralmarket.com/forever"
ITEM_URL = "https://umbralmarket.com/forever/item/{}"


def cache_file(path, params, cache_dir):
    q = urllib.parse.urlencode(params)
    if len(q) > 100:  # long id lists would exceed Windows path limits
        q = hashlib.md5(q.encode()).hexdigest()
    return os.path.join(cache_dir, (path.strip("/").replace("/", "_") + "_" + q.replace("&", "_").replace("=", "-")) + ".json")


def fetch(path, params, cache_dir, hours, ua, refresh, base=BASE):
    q = urllib.parse.urlencode(params)
    fp = cache_file(path, params, cache_dir)
    if not refresh and os.path.exists(fp) and time.time() - os.path.getmtime(fp) < hours * 3600:
        return json.load(open(fp, encoding="utf8"))
    req = urllib.request.Request(f"{base}/{path}?{q}", headers={"User-Agent": ua, "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
        if r.headers.get("Content-Encoding") == "gzip":
            raw = gzip.decompress(raw)
    os.makedirs(cache_dir, exist_ok=True)
    open(fp, "wb").write(raw)
    return json.loads(raw)


def gold(c):
    if c is None:
        return "n/a"
    s = "-" if c < 0 else ""
    c = abs(int(round(c)))
    return f"{s}{c // 10000}g {c // 100 % 100:02d}s"


def pct(x):
    return "n/a" if x is None else f"{x * 100:.0f}%"



CLS = {0: "consumable", 1: "container", 2: "weapon", 3: "gem", 4: "armor", 5: "reagent", 7: "trade good",
       9: "recipe", 12: "quest", 15: "misc"}
DEMAND_HOUSE = ("Forever AH estimate for this auction house: auctions that disappeared while they still had time "
                "left (bought OR cancelled), so it can overstate sales")
DEMAND_SCOPE = ("TSM regional average per auction house (NOT specific to this realm/house); "
                "an estimate, not confirmed sales")
DEFAULTS = dict(region="eu", house=113, profession="blacksmithing", skill=0, max_skill=225, known=(),
                unlocked=(), budget=None, lookback=14, min_days=7, min_sales=5.0, min_roi=0.30, min_profit_days=0.80,
                price_drop=0.20, ah_cut=0.05, deposit_rate=0.30, failed_listings=1, capture_share=0.10,
                max_tooltips=80, cache_dir="cache", cache_hours=1.0, refresh=False,
                ua="craft-analyzer/1.0 (personal profit screener)")


def make_cfg(**kw):
    d = dict(DEFAULTS)
    d.update(kw)
    return argparse.Namespace(**d)


def load_data(cfg):
    """One request per endpoint (cached). Returns everything analyze() needs."""
    F = lambda p, q: fetch(p, q, cfg.cache_dir, cfg.cache_hours, cfg.ua, cfg.refresh)
    houses = F("houses", {"region": cfg.region})
    hit = [(s, f) for s in houses["sets"] for f, h in s["houses"].items() if h == cfg.house]
    if not hit:
        raise ValueError(f"house {cfg.house} not found in {cfg.region}")
    s, faction = hit[0]
    iq = {"region": cfg.region, "set": s["set"], "faction": faction}
    items = F("items", iq)
    rec = F("recipes", {"profession": cfg.profession})
    hist = F("history", {"region": cfg.region, "house": cfg.house})
    cols = items["fields"]
    cur = {}
    for r in items["rows"]:
        d = dict(zip(cols, r))
        if d["bkey"] == "":
            cur[d["id"]] = d
    f = cache_file("items", iq, cfg.cache_dir)
    return dict(houses=houses, faction=faction, label=f"{cfg.region.upper()} {s['label']} {faction.title()}", house=cfg.house,
                scan_ts=items["ts"], fetched_ts=os.path.getmtime(f) if os.path.exists(f) else time.time(),
                cur=cur, rec=rec, hist=hist)


def products(data):
    return sorted({r["product"] for r in data["rec"]["recipes"] if r["product"]})


FAH_HOURS = 6  # sold/day is a multi-day estimate and the API is slow (~20 s a call)
_FAH_JOBS = {}  # cache dir + house -> background refresh thread


def _cached(path, params, cache_dir):
    """A cache file of any age, or None. Never touches the network."""
    fp = cache_file(path, params, cache_dir)
    try:
        return json.load(open(fp, encoding="utf8")), time.time() - os.path.getmtime(fp)
    except (OSError, ValueError):
        return None, None


def _fah_refresh(cfg, ids, d):
    """Fetch every chunk from Forever AH into the cache. Stops at the first error (site busy): next try later."""
    F = lambda p, q: fetch(p, q, d, 0, cfg.ua, True, FAH)
    try:
        key = next(h["house_key"] for h in F("houses", {}) if h["region"] == cfg.region and h["house_id"] == cfg.house)
        for i in range(0, len(ids), 100):  # the API takes at most 100 ids per call
            F(f"houses/{key}/market", {"ids": ",".join(map(str, ids[i:i + 100]))})
            time.sleep(1)  # the API asks for about one request a second
    except (OSError, ValueError, KeyError, StopIteration, urllib.error.URLError):
        pass


def fah_sales(cfg, ids, wait=False, refresh=True):
    """{item id: sold/day in this house} from Forever AH, read from the cache at once (any age). When the cache is
    missing or older than FAH_HOURS a background thread refreshes it; until then items fall back to TSM.
    wait=True (CLI) blocks until that refresh is done."""
    d = os.path.join(cfg.cache_dir, "fah")
    chunks = [{"ids": ",".join(map(str, ids[i:i + 100]))} for i in range(0, len(ids), 100)]
    houses, _ = _cached("houses", {}, d)
    key = next((h["house_key"] for h in houses or [] if h["region"] == cfg.region and h["house_id"] == cfg.house), None)
    ages = [_cached(f"houses/{key}/market", q, d)[1] for q in chunks] if key else [None]
    if refresh and any(a is None or a > FAH_HOURS * 3600 for a in ages):
        job = (d, cfg.region, cfg.house)
        if not (_FAH_JOBS.get(job) and _FAH_JOBS[job].is_alive()):
            _FAH_JOBS[job] = threading.Thread(target=_fah_refresh, args=(cfg, ids, d), daemon=True)
            _FAH_JOBS[job].start()
        if wait:
            _FAH_JOBS[job].join()
            return fah_sales(cfg, ids, refresh=False)  # read what the refresh got, even if it failed
    out = {}
    if key is None:
        houses, _ = _cached("houses", {}, d)  # a refresh may have just written it
        key = next((h["house_key"] for h in houses or [] if h["region"] == cfg.region and h["house_id"] == cfg.house), None)
    for q in chunks if key else []:
        for r in (_cached(f"houses/{key}/market", q, d)[0] or {}).get("rows", []):
            sold = (r.get("stats") or {}).get("sold_per_day")
            if sold is not None:
                out[r["item"]["item_id"]] = sold
    return out


def fah_loading(cfg):
    """True while a background Forever AH refresh runs for this house."""
    t = _FAH_JOBS.get((os.path.join(cfg.cache_dir, "fah"), cfg.region, cfg.house))
    return bool(t and t.is_alive())


def hist_accessor(data, lookback):
    hist = data["hist"]
    days = hist["days"][-lookback:]
    off = len(hist["days"]) - len(days)
    hf = {k: i for i, k in enumerate(hist["fields"])}

    def hp(item, di, field="mkt"):
        e = hist["items"].get(str(item))
        row = e[off + di] if e else None
        return (row[hf[field]] or None) if row else None
    return days, hp


RECENT, SPIKE = 3, 1.25  # days in the "recent price"; cap on the sell price relative to it
HARD = ("current_price", "profit", "budget", "skill_req")  # skill_req is added by analyze()
RISKS = ("hist_data", "sales", "roi", "freq", "drop", "deposit_known", "conservative")  # informational only


def evaluate(rows, cur, cfg):
    """Pure profitability maths for one recipe.
    rows: [(rev_gross, cost)] per observed day, historical market values (rev_gross = product price x qty).
    cur : dict(cost=current executable reagent cost or None, sell=current lowest buyout x qty or None,
               sold=est. sales/day, qty_listed, vendor=vendor sell price or None, qty=units per craft)."""
    cut = 1 - cfg.ah_cut
    m = dict(days=len(rows))
    if rows:
        net = [rv * cut - c for rv, c in rows]
        roi = [p / c for p, (_, c) in zip(net, rows)]
        dn = [(rv * (1 - cfg.price_drop) * cut - c) for rv, c in rows]
        last = roi[-7:]
        prices = [rv for rv, _ in rows]
        m.update(med_roi=st.median(roi), roi7=st.median(last) if len(last) >= 3 else None,
                 prof_days=sum(p > 0 for p in net) / len(net),
                 drop_med_roi=st.median([d / c for d, (_, c) in zip(dn, rows)]),
                 drop_days=sum(d > 0 for d in dn) / len(dn),
                 hist_price=st.median(prices), med_cost=st.median([c for _, c in rows]),
                 med_profit=st.median(net), p25_profit=sorted(net)[len(net) // 4],
                 price_cv=st.pstdev(prices) / st.mean(prices) if len(prices) > 1 else None)
    else:
        m.update(med_roi=None, roi7=None, prof_days=None, drop_med_roi=None, drop_days=None, hist_price=None,
                 med_cost=None, med_profit=None, p25_profit=None, price_cv=None)
    cost, sell, sold = cur.get("cost"), cur.get("sell"), cur.get("sold") or 0
    have_cur = cost is not None and sell is not None
    m["cur_profit"] = sell * cut - cost if have_cur else None
    m["cur_sell"] = sell
    # both sides at current listings (what you pay now, what you undercut now). Spike guard: the sell price is
    # capped at SPIKE x the median of the last RECENT days, so a one-day spike cannot justify a craft
    # while a real trend (several days) still counts
    recent = st.median([rv for rv, _ in rows[-RECENT:]]) if rows else None
    m["recent_price"] = recent
    cons_sell = (min(sell, recent * SPIKE) if recent else sell) if have_cur else None
    m["spike"] = bool(have_cur and recent and sell > recent * SPIKE)
    m["cons_sell"] = cons_sell
    m["cons_profit"] = cons_sell * cut - cost if cons_sell is not None else None
    supply = cur.get("qty_listed", 0) / sold if sold else None
    m["supply_days"] = supply
    lost = None
    if cur.get("vendor") is not None:  # ASSUMPTION: deposit = rate x vendor price per failed listing
        lost = cur["vendor"] * cfg.deposit_rate * cur.get("qty", 1) * (cfg.failed_listings + (1 if (supply or 0) > 3 else 0))
    m["lost_deposit"] = lost
    # failed-auction cost is a risk estimate: subtracted when known, never a reason to drop the recipe
    m["cons_after"] = m["cons_profit"] - (lost or 0) if m["cons_profit"] is not None else None
    m["cons_roi"] = m["cons_after"] / cost if m["cons_after"] is not None else None
    m["cost"] = cost
    m["sust_day"] = max(m["cons_after"], 0) * sold * cfg.capture_share if m["cons_after"] is not None else None
    margin = m["cons_profit"] / cost if m["cons_profit"] is not None and cost else None
    m["cur_margin"] = margin
    # hard filters (HARD) decide eligibility; every other check is a risk indicator shown as a flag
    p = dict(
        current_price=have_cur,
        profit=margin is not None and m["cons_profit"] > 0 and margin >= cfg.min_roi,
        budget=cfg.budget is None or (cost is not None and cost <= cfg.budget),
        hist_data=len(rows) >= cfg.min_days,
        sales=sold >= cfg.min_sales,
        roi=m["med_roi"] is not None and m["med_roi"] >= cfg.min_roi and (m["roi7"] is None or m["roi7"] >= cfg.min_roi),
        freq=m["prof_days"] is not None and m["prof_days"] >= cfg.min_profit_days,
        drop=m["drop_med_roi"] is not None and m["drop_med_roi"] > 0 and m["drop_days"] >= cfg.min_profit_days
        and cons_sell is not None and cons_sell * (1 - cfg.price_drop) * cut - cost > 0)
    m["pre_pass"] = p["current_price"] and p["profit"]  # worth a vendor-price lookup
    # materials must cost <= this for the recipe to survive the price-drop test at the target margin
    m["max_cost"] = cons_sell * (1 - cfg.price_drop) * cut / (1 + cfg.min_roi) if cons_sell else None
    p["deposit_known"] = lost is not None
    p["conservative"] = m["cons_after"] is not None and m["cons_after"] > 0
    m["passes"], m["pass_all"] = p, all(p.get(k, True) for k in HARD)
    return m


def recommend_batch(m, cfg, equipment):
    """Small first batch from budget, competition and demand. 0 = do not craft."""
    if not m["pass_all"]:
        return 0
    n = 3 if equipment else 10
    sd = m["supply_days"]
    if sd is None or sd > 3 or (m["price_cv"] or 1) > 0.5:
        n = min(n, 1)
    elif sd > 1.5:
        n = min(n, 2)
    n = min(n, max(1, int(m["demand_day"] * cfg.capture_share * 3)))
    if cfg.budget is not None:
        n = min(n, int(cfg.budget // m["cost"]))
    return max(n, 0)


def tooltip(cfg, item):
    """Item tooltip (7-day cache) or None when missing (404) or the fetch fails."""
    try:
        return fetch(f"item/{item}/tooltip", {"region": cfg.region, "house": cfg.house}, cfg.cache_dir, 24 * 7, cfg.ua, False)
    except (OSError, ValueError, urllib.error.URLError):
        return None


def vendor_price(cfg, pid):
    t = tooltip(cfg, pid)
    return next((l["m"] for l in t["lines"] if l.get("k") == "money"), None) if t else None


SPECS = ("Armorsmith", "Weaponsmith", "Master Swordsmith", "Master Axesmith", "Master Hammersmith")
REP_RE = re.compile(r"^Requires (.+) - (Hated|Hostile|Unfriendly|Neutral|Friendly|Honored|Revered|Exalted)$")
OVERRIDES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "recipe_sources.json")


def load_overrides(path=OVERRIDES):
    """Hand-edited recipe sources (optional file). Entries without a 'ref' are ignored: every fact needs a source."""
    try:
        o = json.load(open(path, encoding="utf8"))
    except OSError:
        return {}
    return {sec: {k: v for k, v in o.get(sec, {}).items() if v.get("ref")} for sec in ("factions", "vendors", "cooldowns")}


def recipe_access(tip, recipe, overrides):
    """How a recipe is learned, only from tooltip lines and the override file. AH absence never decides anything.
    tip: tooltip of the recipe item, or None when missing/not fetched."""
    a = dict(access="unknown", rep_faction=None, rep_rank=None, access_extra=[], source_note="", source_ref="",
             side=None)
    if not recipe["taught_by"]:
        a["access"] = "trainer"
        return a
    if tip is None:
        return a
    head = []
    for l in tip.get("lines", []):
        if l.get("k") == "hr":  # after this comes the product's own tooltip (its class, level, sell price)
            break
        head.append(l.get("t") or "")
    for t in head:
        m = REP_RE.match(t)
        if m:
            a["rep_faction"], a["rep_rank"] = m.groups()
        elif t.startswith("Requires ") and t[9:] in SPECS:
            a["access_extra"].append(t[9:])
        elif t.startswith("Classes: "):
            a["access_extra"].append(t)
    bop = (tip.get("meta") or {}).get("binding") == "ON_ACQUIRE"
    if bop:
        a["access_extra"].append("BoP")
    a["access"] = "rep" if a["rep_faction"] else "bop" if bop else "tradable"
    f = overrides.get("factions", {}).get(a["rep_faction"]) if a["rep_faction"] else None
    v = overrides.get("vendors", {}).get(a["rep_faction"]) if a["rep_faction"] else None
    if f:
        a["side"] = f.get("side")
        a["source_ref"] = f["ref"]
        if f.get("gate"):
            a["source_note"] = f["gate"]
    if v:
        where = f"vendor {v.get('npc', '?')}, {v.get('zone', '?')}" + (f" {v['coords']}" if v.get("coords") else "")
        a["source_note"] = "; ".join(x for x in (where, a["source_note"]) if x)
        a["source_ref"] = a["source_ref"] or v["ref"]
        a["vendor_ref"] = v["ref"]
    return a


def access_text(row):
    """Short label for the grid: Trainer, AH 0.95 g, Rep: X Friendly, BoP, ?; plus any extra gates."""
    a = row["access"]
    base = {"trainer": "Trainer", "bop": "BoP", "unknown": "?"}.get(a)
    if a == "tradable":
        base = f"AH {row['recipe_price'] / 10000:.2f} g" if row["recipe_price"] else "Tradable, none listed"
    elif a == "rep":
        base = f"Rep: {row['rep_faction']} {row['rep_rank']}"
    extra = [e for e in row["access_extra"] if not (e == "BoP" and a == "bop")]
    return ", ".join([base] + extra)


def obtainable(row, unlocked=()):
    """yes / if unlocked / unknown. Rep recipes are 'yes' only once the user ticks their faction as unlocked."""
    extra = [e for e in row["access_extra"] if e != "BoP"]
    if extra:  # specialisation or class gate
        return "unknown"
    acc = row["access"]
    if acc == "trainer" or (acc == "tradable" and row["recipe_price"]):
        return "yes"
    if acc == "rep":
        return "yes" if row["rep_faction"] in unlocked else "if unlocked"
    return "unknown"


TABS = ("Craft now", "Learn recipes", "Future opportunities", "Risky")


def difficulty(skill, req, yellow, grey):
    """Skill-up colour at the character's actual skill, from the API's skill/yellow/grey thresholds.
    'too low' = below the recipe item's requirement; 'unknown' = thresholds missing (never default to grey).
    The API has no green threshold: green starts at the midpoint of yellow and grey (ASSUMPTION, Classic rule)."""
    if yellow is None or grey is None:
        return "unknown"
    if req is not None and skill < req:
        return "too low"
    return "orange" if skill < yellow else "yellow" if skill < (yellow + grey) / 2 else "green" if skill < grey else "grey"


def skillup_chance(color, skill, yellow, grey):
    """(chance per craft, basis). Orange = always, grey = never (game rule); yellow/green use the Classic
    formula (grey - skill) / (grey - yellow), an ASSUMPTION not verified for Forever."""
    if color == "orange":
        return 1.0, "rule"
    if color in ("grey", "too low"):
        return 0.0, "rule"
    if color in ("yellow", "green") and grey > yellow:
        return max(0.0, min(1.0, (grey - skill) / (grey - yellow))), "assumed"
    return None, "unknown"


def level_cost(row, chance):
    """(net cost per skill point in copper, basis). Negative = the craft earns money while levelling.
    Sold on the AH only when demand and supply allow; otherwise the product is vendored (or assumed unsold)."""
    if not chance or row["cost"] is None:
        return None, ""
    absorbs = row["passes"]["sales"] and (row["supply_days"] or 0) <= 3 and row["cons_after"] is not None
    if absorbs:
        net, basis = -row["cons_after"], f"AH sale, max ~{row['crafts_day']:.1f}/day"
    elif row.get("vendor"):
        net, basis = row["cost"] - row["vendor"] * row["qty_made"], "market can't absorb: vendored"
    else:
        net, basis = row["cost"], "market can't absorb: assumed unsold"
    return net / chance, basis


def place(row, skill, unlocked=(), side=None, known=()):
    """Set learned, difficulty, levelling cost, obtainable, hidden and tab on one analyze() row.
    Cheap, so the UI can redo it when skill-independent inputs (unlocked, learned) change."""
    known = {str(k).lower() for k in known}
    row["obtainable"] = obtainable(row, unlocked)
    row["hidden"] = bool(side and row.get("side") and row["side"] not in ("both", side.lower()))
    # trainer recipes count as learned: any trainer teaches them once the skill is reached
    row["learned"] = row["access"] == "trainer" or row["recipe"].lower() in known or str(row["recipe_id"]) in known
    within = row["req_bound"] is not None and row["req_bound"] <= skill
    row["difficulty"] = difficulty(skill, row["req"], row["yellow"], row["grey"])
    row["skillup"], row["skillup_basis"] = skillup_chance(row["difficulty"], skill, row["yellow"], row["grey"])
    row["cost_per_point"], row["level_basis"] = level_cost(row, row["skillup"]) if row["learned"] and within else (None, "")
    row["level"] = row["cost_per_point"] is not None
    if row["pass_all"] and not within:
        row["tab"] = "Future opportunities"
    elif row["pass_all"]:
        row["tab"] = "Craft now" if row["learned"] else "Learn recipes"
    elif within and (not row["listed"] or (row["med_roi"] is not None and row["med_roi"] > 0)):
        row["tab"] = "Risky"
    else:
        row["tab"] = None
    return row


def analyze(data, cfg):
    cur = data["cur"]
    days, hp = hist_accessor(data, cfg.lookback)
    known = {str(k).lower() for k in cfg.known}
    ov = load_overrides()
    out, skipped, tips = [], collections.Counter(), 0
    for r in data["rec"]["recipes"]:
        pid = r["product"]
        if not pid:
            skipped["makes no item"] += 1
            continue
        req, trainer = r["skill"], not r["taught_by"]
        if req is not None and req > cfg.max_skill:
            skipped["above target skill"] += 1
            continue
        ub = req if req is not None else r["yellow"]  # trainer recipes: only "yellow" bounds the requirement
        pc = cur.get(pid)
        listed = bool(pc and pc.get("minp"))
        rows = []
        for di in range(len(days)):
            rev = hp(pid, di)
            ps = [hp(rid, di) for rid, _ in r["reagents"]]
            if rev is not None and all(x is not None for x in ps):
                c = sum(x * q for x, (_, q) in zip(ps, r["reagents"]))
                if c > 0:
                    rows.append((rev * r["qty"], c))
        cost = 0
        for rid, q in r["reagents"]:
            mp = (cur.get(rid) or {}).get("minp")
            if not mp:
                cost = None
                break
            cost += mp * q
        house_sold = data.get("fah_sold", {}).get(pid)
        tsm_sold = (pc or {}).get("sold_per_day")
        c = dict(cost=cost, sell=pc["minp"] * r["qty"] if listed else None,
                 sold=house_sold if house_sold is not None else tsm_sold or 0,
                 qty_listed=(pc or {}).get("qty", 0), qty=r["qty"], vendor=None)
        m = evaluate(rows, c, cfg)
        recipe_item = r["taught_by"][0] if r["taught_by"] else None
        acc = recipe_access(None, r, ov)
        if m["pre_pass"] and tips < cfg.max_tooltips:
            tips += 1
            c["vendor"] = vendor_price(cfg, pid)
            time.sleep(0.03)  # stay far below the API's 200 requests/min limit
            m = evaluate(rows, c, cfg)
            if recipe_item:
                acc = recipe_access(tooltip(cfg, recipe_item), r, ov)
                time.sleep(0.03)
        elif m["pre_pass"]:
            acc["access_extra"].append("not checked (tooltip cap)")
        rp = (cur.get(recipe_item) or {}).get("minp") if recipe_item else None
        learned = r["name"].lower() in known or str(r["recipe"]) in known
        m["passes"]["skill_req"] = ub is not None and ub <= cfg.max_skill
        m["pass_all"] = m["pass_all"] and m["passes"]["skill_req"]
        cls = (pc or {}).get("cls")
        equipment = cls in (2, 4)
        m["demand_day"] = c["sold"]
        m["crafts_day"] = c["sold"] * cfg.capture_share
        cd = ov.get("cooldowns", {}).get(r["name"])
        m["cooldown_h"], m["cooldown_ref"] = (cd["hours"], cd["ref"]) if cd else (None, "")
        if cd:  # a crafting cooldown caps crafts/day, whatever the demand
            m["crafts_day"] = min(m["crafts_day"], 24 / cd["hours"])
            if m["sust_day"] is not None:
                m["sust_day"] = max(m["cons_after"], 0) * m["crafts_day"]
        avg = (pc or {}).get("avg_sale")
        # information only: what the craft earns at TSM's regional average sale price (not used by any check)
        m["avg_sale_profit"] = (avg * r["qty"] * (1 - cfg.ah_cut) - cost - (m["lost_deposit"] or 0)
                                if avg and cost is not None else None)
        batch = recommend_batch(m, cfg, equipment)
        if cd:
            batch = min(batch, 1)
        flags = [k for k, v in m["passes"].items() if not v]
        if listed is False:
            flags.append("EXPERIMENTAL: no current listings")
        if cd:
            flags.append(f"cooldown {cd['hours']:g} h")
        if m["spike"]:
            flags.append("price spike: sell capped")
        if m["supply_days"] and m["supply_days"] > 3:
            flags.append("crowded (>3d supply)")
        if m["price_cv"] and m["price_cv"] > 0.5:
            flags.append("volatile price")
        if pc and pc.get("chg24") and abs(pc["chg24"]) > 25:
            flags.append(f"24h move {pc['chg24']:+.0f}%")
        if recipe_item and rp is None:
            flags.append("recipe price unknown")
        if m["avg_sale_profit"] is not None and m["avg_sale_profit"] <= 0:
            flags.append("loses money at avg sale price")
        out.append(place(dict(
            recipe=r["name"], recipe_id=r["recipe"], product=pid, pname=(pc or {}).get("name", r["name"]),
            category=CLS.get((pc or {}).get("cls"), "unknown (no listings)"), qty_made=r["qty"],
            status="learned" if learned else "trainer-accessible (not confirmed learned)" if trainer else "recipe item required",
            req=req, req_bound=ub, yellow=r["yellow"], grey=r["grey"], taught_by=r["taught_by"], recipe_price=rp,
            sale_rate=(pc or {}).get("sale_rate"), avg_sale=(pc or {}).get("avg_sale"), ilvl=(pc or {}).get("ilvl"),
            req_level=(pc or {}).get("req"),
            reagents=[(rid, (cur.get(rid) or {}).get("name", f"#{rid}"), q, (cur.get(rid) or {}).get("minp"),
                       (cur.get(rid) or {}).get("qty")) for rid, q in r["reagents"]],
            flags=flags, batch=batch, listed=listed, auctions=(pc or {}).get("n", 0),
            qty_listed=c["qty_listed"], vendor=c["vendor"], tsm_sold=tsm_sold,
            demand_scope=DEMAND_HOUSE if house_sold is not None else DEMAND_SCOPE, **acc, **m), cfg.skill, cfg.unlocked,
            data.get("faction"), cfg.known))
    return out, dict(skipped)


def series(data, cfg, item, field="mkt", n=None):
    """(days, values) of one item's historical price, for the UI."""
    days, hp = hist_accessor(data, cfg.lookback)
    vals = [hp(item, i, field) for i in range(len(days))]
    return (days[-n:], vals[-n:]) if n else (days, vals)


def cost_series(data, cfg, recipe):
    """Historical reagent cost per day for one analyze() row (None where any price is missing)."""
    days, hp = hist_accessor(data, cfg.lookback)
    out = []
    for di in range(len(days)):
        ps = [hp(rid, di) for rid, *_ in recipe["reagents"]]
        out.append(None if any(x is None for x in ps) else sum(x * q for x, (_, _, q, *_) in zip(ps, recipe["reagents"])))
    return days, out


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--region", default="eu")
    a.add_argument("--house", type=int, required=True, help="house id, see /houses (eu PvP Horde = 113)")
    a.add_argument("--profession", default="blacksmithing")
    a.add_argument("--skill", type=int, required=True)
    a.add_argument("--max-skill", type=int, default=225)
    a.add_argument("--known", default="", help="comma list of learned recipe ids or names")
    a.add_argument("--unlocked", default="", help="comma list of reputations you have (e.g. 'Nightclaw Druids')")
    a.add_argument("--budget", type=float, help="gold available for the first batch")
    for k in ("min-sales", "min-roi", "min-profit-days", "price-drop", "ah-cut", "deposit-rate", "capture-share"):
        a.add_argument("--" + k, type=float, default=DEFAULTS[k.replace("-", "_")])
    a.add_argument("--lookback", type=int, default=14)
    a.add_argument("--refresh", action="store_true")
    a.add_argument("--top", type=int, default=8)
    a.add_argument("--json")
    A = a.parse_args()
    cfg = make_cfg(region=A.region, house=A.house, profession=A.profession, skill=A.skill, max_skill=A.max_skill,
                   known=[k.strip() for k in A.known.split(",") if k.strip()],
                   unlocked=[k.strip() for k in A.unlocked.split(",") if k.strip()],
                   budget=A.budget * 10000 if A.budget else None, refresh=A.refresh, lookback=A.lookback,
                   **{k: getattr(A, k) for k in ("min_sales", "min_roi", "min_profit_days", "price_drop", "ah_cut",
                                                 "deposit_rate", "capture_share")})
    data = load_data(cfg)
    data["fah_sold"] = fah_sales(cfg, products(data), wait=True)
    out, skipped = analyze(data, cfg)
    print(f"{data['label']} (house {cfg.house}) | scan {time.strftime('%Y-%m-%d %H:%M', time.gmtime(data['scan_ts']))} UTC"
          f" | {len(out)} recipes analysed, skipped {skipped}\n[{CREDIT}]")
    strict = all(getattr(cfg, k) == DEFAULTS[k] for k in ("min_roi", "min_sales", "min_profit_days", "price_drop"))
    print(f"Filters: {'Strict preset (the app defaults to Balanced: --min-roi 0.15 --min-sales 2 --min-profit-days 0.6 --price-drop 0.1)' if strict else 'custom'}")
    print(f"Sales/day = {DEMAND_HOUSE} where available, else {DEMAND_SCOPE}. Capture = ASSUMPTION ({cfg.capture_share:.0%} of that), not predicted income.\n")
    lvl = sorted([x for x in out if x["level"] and not x["hidden"]], key=lambda x: x["cost_per_point"])
    print(f"== Level profession ({len(lvl)}) ==")
    for x in lvl[:A.top]:
        print(f"  {x['recipe'][:30]:30} {x['difficulty']:6} skill-up {pct(x['skillup'])} ({x['skillup_basis']}) "
              f"| net cost/point {gold(x['cost_per_point'])} | {x['level_basis']}")
    for tab in TABS:
        rows = sorted([x for x in out if x["tab"] == tab and not x["hidden"]], key=lambda x: -(x["sust_day"] or 0))
        print(f"== {tab} ({len(rows)}) ==")
        for x in rows[:A.top]:
            print(f"  {x['recipe'][:30]:30} {x['category'][:10]:10} req {x['req_bound']} | ROI {pct(x['med_roi'])} "
                  f"-20% {pct(x['drop_med_roi'])} | now {gold(x['cur_profit'])} cons.after-deposit {gold(x['cons_after'])} "
                  f"| sales/d(est.) {x['demand_day']:.1f} supply {x['supply_days'] and round(x['supply_days'], 1)}d "
                  f"| batch {x['batch']} | {access_text(x)}" + (f" | {', '.join(x['flags'])}" if tab == "Risky" else ""))
    if A.json:
        json.dump({"credit": CREDIT, "results": out}, open(A.json, "w"), indent=1, default=str)
    print(CREDIT)
    if data["fah_sold"]:
        print(FAH_CREDIT)


if __name__ == "__main__":
    main()
