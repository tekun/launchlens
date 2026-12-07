"""Offline tests (no network): python -m unittest discover -s tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from launchlens.baseline import auc, base_rate_at_age, bucket, median, wilson  # noqa: E402
from launchlens.dataset import load  # noqa: E402
from launchlens.live import profile  # noqa: E402
from launchlens.oos import SPLIT_UTC, features_at_1h, features_at_graduation, validate  # noqa: E402
from launchlens.score import Evidence, band, score  # noqa: E402


class Core(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = load()
        cls.ev = Evidence(cls.rows, [])

    def test_dataset(self):
        self.assertEqual(len(self.rows), 5417)
        self.assertTrue(all(r["mint"] for r in self.rows))

    def test_stats(self):
        self.assertEqual(median([3, 1, 2]), 2)
        self.assertEqual(auc([(1, 0), (2, 1)]), 1.0)
        self.assertEqual(auc([(1, 1), (2, 0)]), 0.0)
        self.assertEqual(bucket(-0.95), 0)
        self.assertEqual(bucket(1.5), 4)

    def test_score_bounds_and_monotonic(self):
        calm = {"age_h": 200, "ret_since_first": 0.2, "liq_usd": 80000, "vol_h24": 50000,
                "last_trade_age_h": 0.1, "buys_h1": 50, "sells_h1": 40,
                "mint_authority": False, "freeze_authority": False}
        bad = dict(calm, age_h=0.2, ret_since_first=-0.95, liq_usd=500, vol_h24=10,
                   last_trade_age_h=8, mint_authority=True)
        s1, s2 = score(calm, self.ev), score(bad, self.ev)
        self.assertLess(s1["score"], s2["score"])
        self.assertLessEqual(s2["score"], 100)
        self.assertEqual(band(0), "Lower")
        self.assertEqual(band(80), "Extreme")

    def test_unknowns_do_not_score(self):
        s = score({}, self.ev)
        self.assertEqual(s["score"], 0)
        self.assertFalse(any(r["hit"] for r in s["rules"]))


    def test_wilson(self):
        lo, hi = wilson(5, 10)
        self.assertTrue(lo < 50 < hi)
        self.assertEqual(wilson(0, 0), (None, None))
        self.assertEqual(wilson(0, 20)[0], 0.0)

    def test_oos_split_has_no_look_ahead(self):
        v = validate(self.rows, [])
        self.assertLess(v["calibration"]["to"], SPLIT_UTC)
        self.assertGreaterEqual(v["test"]["from"], SPLIT_UTC)
        self.assertEqual(v["calibration"]["n"] + v["test"]["n"], len(self.rows))
        # decision-point features never include outcome columns
        r = self.rows[0]
        for f in (features_at_graduation(r), features_at_1h(r)):
            self.assertFalse({"ret_24h", "survived_1h", "survived_24h", "max_ret_1h"} & set(f))
        self.assertNotIn("ret_since_first", features_at_graduation(r))
        band_n = sum(b["1h"]["n"] for b in v["test"]["at_graduation"]["bands"])
        self.assertEqual(band_n, v["test"]["at_graduation"]["base"]["1h"]["n"])

    def test_base_rate_and_profile(self):
        self.assertEqual(base_rate_at_age(self.rows, [], 0.5)[2], "at 1 h")
        self.assertIsNone(base_rate_at_age(self.rows, [], 24 * 400))
        tok = {"facts": {"age_h": 2.0, "mint_authority": False, "freeze_authority": True, "liq_usd": 1000.0,
                         "vol_h24": 50.0}, "dex": "pumpswap", "score": 40, "band": "Elevated"}
        p = profile([tok])
        self.assertEqual(p["auth_on_pct"], 100.0)
        self.assertEqual(p["young_7d_pct"], 100.0)


if __name__ == "__main__":
    unittest.main()
