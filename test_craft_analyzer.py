import copy, json, os, unittest
from craft_analyzer import evaluate, make_cfg, recipe_access, obtainable, place, access_text, load_overrides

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

    def test_unknown_deposit_blocks_recommendation(self):
        m = evaluate([(1000, 500)] * 20, dict(cost=500, sell=1000, sold=20, vendor=None), make_cfg())
        self.assertFalse(m["pass_all"])
        self.assertIsNone(m["cons_after"])

    def test_price_drop_and_deposit_rejects_thin_margin(self):
        rows = [(650, 500)] * 20  # positive after fee, negative after a 20% price cut
        cur = dict(cost=500, sell=650, sold=20, qty_listed=5, qty=1, vendor=100)
        self.assertFalse(evaluate(rows, cur, make_cfg())["passes"]["drop"])

    def test_no_history_is_not_zero(self):
        m = evaluate([], dict(cost=500, sell=None, sold=0), make_cfg())
        self.assertIsNone(m["med_roi"])
        self.assertFalse(m["pass_all"])



class Access(unittest.TestCase):
    def row(self, t, price=None, unlocked=()):
        a = recipe_access(t, RECIPE, OV)
        a.update(recipe_price=price, pass_all=True, req_bound=50, listed=True, med_roi=0.5)
        return place(a, 155, unlocked, "horde")

    def test_nightclaw_friendly_bop(self):
        a = self.row(tip("nightclaw_friendly_bop"))
        self.assertEqual((a["access"], a["rep_faction"], a["rep_rank"]), ("rep", "Nightclaw Druids", "Friendly"))
        self.assertIn("BoP", a["access_extra"])
        self.assertIn("Vayn Moongaze", a["source_note"])
        self.assertTrue(a["source_ref"].startswith("https://"))
        self.assertEqual((a["obtainable"], a["tab"]), ("if unlocked", "Needs access"))
        self.assertEqual(access_text(a), "Rep: Nightclaw Druids Friendly, BoP")
        b = self.row(tip("nightclaw_friendly_bop"), unlocked=["Nightclaw Druids"])
        self.assertEqual((b["obtainable"], b["tab"], b["hidden"]), ("yes", "Craft now", False))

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
        self.assertEqual((a["access"], a["obtainable"], a["tab"]), ("unknown", "unknown", "Needs access"))
        self.assertEqual(recipe_access(None, dict(taught_by=[]), OV)["access"], "trainer")

    def test_other_side_rep_hidden(self):
        t = copy.deepcopy(tip("nightclaw_friendly_bop"))
        t["lines"][2]["t"] = "Requires Kirin Tor - Friendly"
        self.assertTrue(self.row(t)["hidden"])


if __name__ == "__main__":
    unittest.main()
