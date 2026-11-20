"""Chronological comparison of externally motivated signals and temperature calibration."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path

from ssq import BASE, Model, elementary, history

STRENGTHS = (0.25, 0.5, 1.0)


def signals(counts, gaps, long_weights, recent_weights):
    hot = [1 + n for n in counts]
    return {"hot50": hot, "cold50": [1 / x for x in hot],
            "omission": [1 + g for g in gaps], "long": long_weights,
            "ewma": recent_weights}


def compare(draws):
    if len(draws) < 100:
        raise ValueError("At least 100 draws required")
    start, split = len(draws) // 2, len(draws) * 4 // 5
    long, recent = Model(1), Model(0.5 ** (1 / 100))
    gaps = [[0] * 33, [0] * 16]
    counts = [Counter(), Counter()]
    validation, totals = [Counter(), Counter()], [Counter(), Counter()]
    for i, (_, _, reds, blue) in enumerate(draws):
        if i == split:
            selected = [max(v, key=v.get) for v in validation]
        for side, (size, observed) in enumerate(((33, reds), (16, [blue]))):
            if i >= start:
                candidates = signals([counts[side][j] for j in range(1, size + 1)],
                                     gaps[side], long.weights()[side], recent.weights()[side])
                ledger = validation[side] if i < split else totals[side]
                ledger["uniform"] += 0
                for name, raw in candidates.items():
                    for strength in STRENGTHS:
                        w = [x ** strength for x in raw]
                        z = sum(w) if side else elementary(w)
                        gain = BASE[side] - math.log(z) + sum(math.log(w[j-1]) for j in observed)
                        ledger[f"{name}@{strength}"] += gain
            gaps[side] = [0 if j in observed else g + 1 for j, g in enumerate(gaps[side], 1)]
            counts[side].update(observed)
            if i >= 50:
                old = draws[i-50]
                counts[side].subtract([old[3]] if side else old[2])
        long.update(reds, blue)
        recent.update(reds, blue)
    joint = {k: totals[0][k] + totals[1][k] for k in totals[0]}
    return dict(validation_from=draws[start][0], test_from=draws[split][0],
                test_to=draws[-1][0], test_n=len(draws)-split, selected=selected,
                calibrated_gain=sum(v[k] for v, k in zip(totals, selected)),
                v11_gain=totals[0]["long@1.0"], joint_gain=joint,
                component_gain=totals, validation_gain=validation)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="history.json")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    draws, digest = history(args.data, None)
    result = compare(draws)
    result["history_sha256"] = digest
    data = json.dumps(result, indent=2)
    if args.output:
        with args.output.open("x", encoding="utf8") as stream:
            stream.write(data + "\n")
    print(data)
