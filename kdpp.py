"""Fixed-size DPP with at most four disjoint, learned repulsive pairs."""
import argparse
import itertools
import json
import math
import random
from collections import Counter
from pathlib import Path

from ssq import Model, elementary, history, simulate

STRENGTHS = (0., 0.10, 0.25, 0.50)


def pair_count(reds, pairs):
    return sum(i in reds and j in reds for i, j in pairs)


class PairHistory:
    def __init__(self):
        self.n = 0
        self.single = Counter()
        self.joint = Counter()

    def update(self, reds):
        self.n += 1
        self.single.update(reds)
        self.joint.update(itertools.combinations(sorted(reds), 2))

    def select(self):
        # Approximate expected co-occurrence adjusted for fixed draw size.
        def residual(pair):
            i, j = pair
            expected = self.single[i] * self.single[j] * (5 * 33 / (6 * 32)) / self.n
            return (self.joint[pair] - expected) / math.sqrt(1 + expected)
        pairs = []
        used = set()
        for pair in sorted(itertools.combinations(range(1, 34), 2), key=residual):
            if used.isdisjoint(pair) and residual(pair) < 0:
                pairs.append(pair)
                used.update(pair)
                if len(pairs) == 4:
                    break
        return pairs


def normalizer(weights, pairs, penalty):
    # Each pair contributes 1 + (a+b)x + (1-penalty)ab x^2.
    paired = {i for pair in pairs for i in pair}
    coef = [1.] + [0.] * 6
    for i, w in enumerate(weights, 1):
        if i not in paired:
            for k in range(6, 0, -1):
                coef[k] += w * coef[k-1]
    for i, j in pairs:
        a, b = weights[i-1], weights[j-1]
        for k in range(6, 0, -1):
            coef[k] += (a+b)*coef[k-1]
            if k >= 2:
                coef[k] += (1-penalty)*a*b*coef[k-2]
    return coef[6]


def compare(draws):
    model, past = Model(1), PairHistory()
    n = len(draws)
    if n < 100:
        raise ValueError("At least 100 draws required")
    start, split = n//2, n*4//5
    validation = dict.fromkeys(STRENGTHS, 0.)
    test = dict.fromkeys(STRENGTHS, 0.)
    for idx, (_, _, reds, _) in enumerate(draws):
        if idx == split:
            selected = max(validation, key=validation.get)
        if idx >= start:
            if idx == start or idx == split or (idx-start) % 50 == 0:
                pairs = past.select()
            w = [math.sqrt(x) for x in model.weights()[0]]
            base = elementary(w)
            hits = pair_count(reds, pairs)
            table = validation if idx < split else test
            for p in STRENGTHS[1:]:
                table[p] += math.log(base/normalizer(w, pairs, p)) + hits*math.log1p(-p)
        model.update(reds, 1)
        past.update(reds)
    # Refit the same pair-selection rule for a new forecast.
    return dict(selected=selected, validation_gain=validation, test_gain=test,
                selected_test_gain=test[selected], test_from=draws[split][0],
                test_to=draws[-1][0], test_n=n-split, next_pairs=past.select())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="history.json")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--controls", type=int, default=0,
                        help="replicates per condition, each as long as real history")
    args = parser.parse_args()
    draws, digest = history(args.data, None)
    result = compare(draws)
    result["history_sha256"] = digest
    if args.controls:
        rng = random.Random(42)
        for name, penalty in (("fair", 0.), ("injected", .75)):
            gains = []
            pairs = [(1,2),(3,4),(5,6),(7,8)]
            for _ in range(args.controls):
                artificial = simulate(len(draws), 1, rng)
                for k, (issue, day, reds, blue) in enumerate(artificial):
                    while rng.random() > (1-penalty)**pair_count(reds, pairs):
                        reds = rng.sample(range(1,34),6)
                    artificial[k] = (issue,day,reds,blue)
                gains.append(compare(artificial)["selected_test_gain"])
            result[name] = gains
    data = json.dumps(result, indent=2)
    if args.output:
        with args.output.open("x", encoding="utf8") as f:
            f.write(data+"\n")
    print(data)
