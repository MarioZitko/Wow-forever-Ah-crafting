import unittest
from craft_analyzer import evaluate, make_cfg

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


if __name__ == "__main__":
    unittest.main()
