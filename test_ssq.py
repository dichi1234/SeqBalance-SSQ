import itertools
import math
import random
import unittest

from ssq import BASE, Model, elementary, evaluate, simulate, ticket


class ProbabilityTests(unittest.TestCase):
    def test_normalizer(self):
        weights = list(range(1, 10))
        self.assertEqual(elementary(weights), sum(math.prod(c) for c in itertools.combinations(weights, 6)))

    def test_uniform(self):
        for loss, expected in zip(Model(1).losses(range(1, 7), 16), BASE):
            self.assertAlmostEqual(loss, expected)

    def test_forecasts_ignore_future(self):
        draws = simulate(200, 1, random.Random(10))
        before = evaluate(draws)[2]
        draws[-5:] = simulate(5, 4, random.Random(11))
        self.assertEqual(before[:-5], evaluate(draws)[2][:-5])

    def test_sampling(self):
        rng = random.Random(42)
        for _ in range(100):
            reds, blue = ticket(rng, [1.] * 33, [1.] * 16)
            self.assertEqual(len(set(reds)), 6)
            self.assertTrue(1 <= min(reds) <= max(reds) <= 33 and 1 <= blue <= 16)
