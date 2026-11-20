import itertools
import math
import unittest

from kdpp import normalizer, pair_count
from ssq import elementary


class PairDPPTests(unittest.TestCase):
    def test_exact_normalization(self):
        w = list(range(1, 10))
        pairs = [(1, 2), (3, 4)]
        for penalty in [0., .1, .5]:
            exact = sum(math.prod(w[i-1] for i in s)*(1-penalty)**pair_count(s,pairs)
                        for s in itertools.combinations(range(1,10),6))
            self.assertAlmostEqual(normalizer(w,pairs,penalty), exact)
        self.assertEqual(normalizer(w,pairs,0.), elementary(w))
