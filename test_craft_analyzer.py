import copy, json, os, time, unittest
from craft_analyzer import (evaluate, make_cfg, recipe_access, obtainable, place, access_text, load_overrides,
                            difficulty, skillup_chance)

FX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
tip = lambda n: json.load(open(os.path.join(FX, f"tooltip_{n}.json"), encoding="utf8"))
RECIPE = dict(taught_by=[1])
OV = load_overrides()

S = 100  # 1 silver in copper


class T(unittest.TestCase):
    def test_green_iron_boots_spike_rejected(self):
        # cost 50.94s, historical median selling price 35.96s, temporary current spike to 90s
        rows = [(round(35.96 * S), round(50.94 * S))] * 20
        cur = dict(cost=5094, sell=9000, sold=20, qty_listed=10, qty=1, vendor=1000)
        m = evaluate(rows, cur, make_cfg())
        self.assertGreater(m["cur_profit"], 0)          # the spike alone looks profitable
        self.assertFalse(m["pass_all"])
        self.assertLessEqual(m["cons_profit"], 0)       # executable price capped at historical level

    def test_rising_trend_uses_current_price(self):
        # Dense Grinding Stone case: product and materials both rising for days; cost is today's price, so is the sale
        rows = [(1800 + 300 * i, 1300 + 100 * i) for i in range(10)]  # last 3 days ~ 4200-4500
        cur = dict(cost=4020, sell=4866, sold=400, qty_listed=10, vendor=200)
        m = evaluate(rows, cur, make_cfg(min_roi=0.1))
        self.assertEqual(m["cons_sell"], 4866)
        self.assertFalse(m["spike"])
        self.assertTrue(m["pass_all"], m["passes"])

    def test_one_day_spike_capped(self):
        m = evaluate([(1000, 500)] * 20, dict(cost=500, sell=3000, sold=20, vendor=100), make_cfg())
        self.assertTrue(m["spike"])
        self.assertEqual(m["cons_sell"], 1250)  # 1.25 x last-3-day median

    def test_good_recipe_passes(self):
        rows = [(1000, 500)] * 20
        cur = dict(cost=500, sell=1000, sold=20, qty_listed=10, qty=1, vendor=100)
        m = evaluate(rows, cur, make_cfg())
        self.assertTrue(m["pass_all"], m["passes"])
        self.assertAlmostEqual(m["lost_deposit"], 100 * 0.30 * 1 * 1)

    def test_missing_current_price_never_recommended(self):
        rows = [(1000, 500)] * 20
        for cur in (dict(cost=None, sell=1000, sold=20), dict(cost=500, sell=None, sold=20)):
            m = evaluate(rows, cur, make_cfg())
            self.assertFalse(m["pass_all"])
            self.assertFalse(m["passes"]["current_price"])
            self.assertIsNone(m["cur_profit"])

    def test_unknown_deposit_is_only_a_warning(self):
        m = evaluate([(1000, 500)] * 20, dict(cost=500, sell=1000, sold=20, vendor=None), make_cfg())
        self.assertTrue(m["pass_all"])
        self.assertFalse(m["passes"]["deposit_known"])
        self.assertAlmostEqual(m["cons_after"], 1000 * 0.95 - 500)

    def test_risk_indicators_never_exclude(self):
        # 1 sale/day, 2 days of history, crowded: all warnings, still eligible on margin
        m = evaluate([(1000, 500)] * 2, dict(cost=500, sell=1000, sold=1, qty_listed=50, vendor=100), make_cfg())
        self.assertTrue(m["pass_all"], m["passes"])
        self.assertFalse(m["passes"]["sales"] or m["passes"]["hist_data"])

    def test_capture_share_only_changes_income(self):
        cur = dict(cost=500, sell=1000, sold=20, qty_listed=10, vendor=100)
        a, b = (evaluate([(1000, 500)] * 20, cur, make_cfg(capture_share=c)) for c in (0.01, 1.0))
        self.assertEqual((a["pass_all"], a["cons_after"]), (b["pass_all"], b["cons_after"]))
        self.assertLess(a["sust_day"], b["sust_day"])

    def test_budget_and_min_margin_are_hard(self):
        cur = dict(cost=500, sell=1000, sold=20, vendor=100)
        self.assertFalse(evaluate([(1000, 500)] * 20, cur, make_cfg(budget=400))["pass_all"])
        self.assertFalse(evaluate([(1000, 500)] * 20, cur, make_cfg(min_roi=1.0))["pass_all"])  # margin 90%

    def test_price_drop_and_deposit_rejects_thin_margin(self):
        rows = [(650, 500)] * 20  # positive after fee, negative after a 20% price cut
        cur = dict(cost=500, sell=650, sold=20, qty_listed=5, qty=1, vendor=100)
        m = evaluate(rows, cur, make_cfg(min_roi=0.1))
        self.assertFalse(m["passes"]["drop"])
        self.assertTrue(m["pass_all"])  # fails the price-drop test: a warning, not an exclusion

    def test_no_history_is_not_zero(self):
        m = evaluate([], dict(cost=500, sell=None, sold=0), make_cfg())
        self.assertIsNone(m["med_roi"])
        self.assertFalse(m["pass_all"])



# a profitable, sellable row (pass_all) with the fields place() reads
BASE = dict(recipe="X", recipe_id=1, pass_all=True, listed=True, med_roi=0.5, flags=[], cost=16113, cons_after=17128,
            supply_days=1.3, crafts_day=0.3, qty_made=1, vendor=None, passes=dict(sales=True))
# Shining Mithril Pauldrons as the API gives it: plan BoP, skill 195, yellow 215, grey 235
PAULDRONS = dict(BASE, recipe="Shining Mithril Pauldrons", recipe_id=54753, req=195, req_bound=195, yellow=215, grey=235,
                 access="bop", access_extra=["BoP"], rep_faction=None, recipe_price=None)


class Sales(unittest.TestCase):
    def test_forever_ah_down_falls_back(self):
        import tempfile, urllib.error, craft_analyzer as ca
        orig = ca.fetch
        def down(*a, **k):
            raise urllib.error.URLError("503")
        ca.fetch = down
        try:  # wait=True joins the background refresh, which fails: no figures, so every item uses TSM
            self.assertEqual(ca.fah_sales(make_cfg(cache_dir=tempfile.mkdtemp()), [1, 2], wait=True), {})
        finally:
            ca.fetch = orig

    def test_forever_ah_chunks_and_stale_cache(self):
        import tempfile, craft_analyzer as ca
        d, calls = tempfile.mkdtemp(), []
        cfg = make_cfg(cache_dir=d)
        def fake(path, q, cache_dir, *a, **k):  # writes the cache like the real fetch
            if path == "houses":
                body = [dict(region="eu", house_id=113, house_key=21)]
            else:
                ids = [int(i) for i in q["ids"].split(",")]
                calls.append(len(ids))
                body = {"rows": [{"item": {"item_id": i}, "stats": {"sold_per_day": 2.5}} for i in ids]}
            os.makedirs(cache_dir, exist_ok=True)
            json.dump(body, open(ca.cache_file(path, q, cache_dir), "w"))
            return body
        orig, sleep = ca.fetch, ca.time.sleep
        ca.fetch, ca.time.sleep = fake, (lambda s: None)
        try:
            out = ca.fah_sales(cfg, list(range(250)), wait=True)
            self.assertEqual((calls, len(out), out[7]), ([100, 100, 50], 250, 2.5))
            old = time.time() - 7 * 3600  # older than FAH_HOURS: served at once, refreshed in the background
            for f in os.listdir(os.path.join(d, "fah")):
                os.utime(os.path.join(d, "fah", f), (old, old))
            self.assertEqual(len(ca.fah_sales(cfg, list(range(250)))), 250)
            ca._FAH_JOBS[(os.path.join(d, "fah"), "eu", 113)].join()
            self.assertEqual(len(calls), 6)
        finally:
            ca.fetch, ca.time.sleep = orig, sleep


class Skill(unittest.TestCase):
    def test_colour_at_actual_skill(self):
        self.assertEqual(difficulty(164, 195, 215, 235), "too low")
        self.assertEqual(difficulty(195, 195, 215, 235), "orange")
        self.assertEqual(difficulty(215, 195, 215, 235), "yellow")
        self.assertEqual(difficulty(225, 195, 215, 235), "green")
        self.assertEqual(difficulty(235, 195, 215, 235), "grey")
        self.assertEqual(difficulty(195, 195, None, 235), "unknown")  # missing data is never grey
        self.assertEqual(skillup_chance("orange", 195, 215, 235), (1.0, "rule"))
        self.assertEqual(skillup_chance("yellow", 220, 215, 235), (0.75, "assumed"))
        self.assertEqual(skillup_chance("unknown", 195, None, None), (None, "unknown"))

    def test_pauldrons_164_future(self):
        self.assertEqual(place(dict(PAULDRONS), 164)["tab"], "Future opportunities")

    def test_pauldrons_195_learn_then_craft(self):
        a = place(dict(PAULDRONS), 195)
        self.assertEqual((a["tab"], a["level"]), ("Learn recipes", False))
        b = place(dict(PAULDRONS), 195, known=["Shining Mithril Pauldrons"])
        self.assertEqual((b["tab"], b["difficulty"], b["level"]), ("Craft now", "orange", True))
        self.assertAlmostEqual(b["cost_per_point"], -17128)  # orange: 1 point per craft, sold at a profit

    def test_level_cost_respects_demand(self):
        crowded = dict(PAULDRONS, passes=dict(sales=False), vendor=8704)
        b = place(crowded, 195, known=["54753"])
        self.assertEqual(b["cost_per_point"], 16113 - 8704)  # cannot sell: vendored, not AH profit
        self.assertIn("vendored", b["level_basis"])

    def test_crowded_is_a_warning_not_a_tab(self):
        self.assertEqual(place(dict(PAULDRONS, flags=["crowded (>3d supply)"]), 195)["tab"], "Learn recipes")

    def test_skyforged_rep_not_craftable(self):
        a = place(dict(PAULDRONS, access="rep", rep_faction="Kirin Tor", req=175, req_bound=175, yellow=185, grey=190),
                  195, unlocked=["Kirin Tor"])
        self.assertEqual((a["obtainable"], a["tab"]), ("yes", "Learn recipes"))


class Access(unittest.TestCase):
    def row(self, t, price=None, unlocked=()):
        a = recipe_access(t, RECIPE, OV)
        a.update(BASE, recipe_price=price, req=50, req_bound=50, yellow=55, grey=60)
        return place(a, 155, unlocked, "horde")

    def test_nightclaw_friendly_bop(self):
        a = self.row(tip("nightclaw_friendly_bop"))
        self.assertEqual((a["access"], a["rep_faction"], a["rep_rank"]), ("rep", "Nightclaw Druids", "Friendly"))
        self.assertIn("BoP", a["access_extra"])
        self.assertIn("Vayn Moongaze", a["source_note"])
        self.assertTrue(a["source_ref"].startswith("https://"))
        self.assertEqual((a["obtainable"], a["tab"]), ("if unlocked", "Learn recipes"))
        self.assertEqual(access_text(a), "Rep: Nightclaw Druids Friendly, BoP")
        b = self.row(tip("nightclaw_friendly_bop"), unlocked=["Nightclaw Druids"])
        self.assertEqual((b["obtainable"], b["tab"], b["hidden"]), ("yes", "Learn recipes", False))  # not learned yet

    def test_null_binding_is_tradable(self):
        self.assertEqual(self.row(tip("tradable"))["obtainable"], "unknown")  # not on the AH: source unknown
        a = self.row(tip("tradable"), price=9500)
        self.assertEqual((a["access"], a["access_extra"], a["obtainable"]), ("tradable", [], "yes"))
        self.assertEqual(access_text(a), "AH 0.95 g")

    def test_specialisation_is_a_gate(self):
        a = self.row(tip("armorsmith"), price=100)
        self.assertEqual((a["access"], a["access_extra"], a["obtainable"]), ("tradable", ["Armorsmith"], "unknown"))

    def test_class_line_only_counts_before_hr(self):
        t = tip("justice_leggings_class_after_hr")
        self.assertEqual(self.row(t)["access_extra"], ["BoP"])  # "Classes: Paladin" belongs to the product
        t2 = copy.deepcopy(t)
        t2["lines"].insert(1, {"t": "Classes: Paladin"})
        a = self.row(t2)
        self.assertEqual((a["access"], a["access_extra"], a["obtainable"]), ("bop", ["Classes: Paladin", "BoP"], "unknown"))

    def test_missing_tooltip_is_unknown(self):
        a = self.row(None, price=100)
        self.assertEqual((a["access"], a["obtainable"], a["tab"]), ("unknown", "unknown", "Learn recipes"))
        self.assertEqual(recipe_access(None, dict(taught_by=[]), OV)["access"], "trainer")

    def test_other_side_rep_hidden(self):
        t = copy.deepcopy(tip("nightclaw_friendly_bop"))
        t["lines"][2]["t"] = "Requires Kirin Tor - Friendly"
        self.assertTrue(self.row(t)["hidden"])


if __name__ == "__main__":
    unittest.main()
