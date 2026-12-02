"""Offline tests (no network): python -m unittest discover -s tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from launchlens.baseline import auc, bucket, median  # noqa: E402
from launchlens.dataset import load  # noqa: E402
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


if __name__ == "__main__":
    unittest.main()
