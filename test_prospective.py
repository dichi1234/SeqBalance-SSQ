import json
import math
import unittest
from pathlib import Path

from prospective import score
from ssq import BASE


class FrozenForecastTests(unittest.TestCase):
    def setUp(self):
        self.record = json.loads(Path(__file__).with_name("forecast_2026134.json").read_bytes())
        self.draw = ("2026134", "fixture", (1, 2, 3, 4, 5, 6), 1)

    def test_frozen_score(self):
        result = score(self.record, self.draw)
        self.assertAlmostEqual(result["scores"]["uniform"]["gain_over_uniform"], 0)
        self.assertAlmostEqual(result["scores"]["v1.1"]["blue_loss"], BASE[1])
        self.assertAlmostEqual(result["scores"]["long"]["red_loss"], result["scores"]["v1.1"]["red_loss"])
        self.assertTrue(math.isfinite(result["v11_gain_over_v10"]))

    def test_wrong_issue(self):
        with self.assertRaises(ValueError):
            score(self.record, ("2026133", *self.draw[1:]))
