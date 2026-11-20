"""Reproducible set-valued forecasts for Double Color Ball draws."""
import argparse
import hashlib
import json
import math
import random
from datetime import date
from pathlib import Path

VERSION = "1.0"
RED_SETS = math.comb(33, 6)
BASE = (math.log(RED_SETS), math.log(16))
DECAYS = {"long": 1.0, "recent": 0.5 ** (1 / 100)}


def history(path, cutoff):
    raw = Path(path).read_bytes()
    draws = []
    for row in json.loads(raw):
        day = date.fromisoformat(row["date"])
        if cutoff and day > cutoff:
            continue
        issue = str(row["issue"])
        if len(issue) == 5:
            issue = "20" + issue
        reds = tuple(sorted(map(int, row["red"])))
        blue, = map(int, row["blue"])
        if (len(reds) != 6 or len(set(reds)) != 6 or not 1 <= reds[0] <= reds[-1] <= 33
                or not 1 <= blue <= 16 or len(issue) != 7 or not issue.isdigit()
                or int(issue[:4]) != day.year):
            raise ValueError(f"Invalid draw: {row}")
        draws.append((issue, day.isoformat(), reds, blue))
    draws.sort()
    for a, b in zip(draws, draws[1:]):
        expected = int(a[0][-3:]) + 1 if a[0][:4] == b[0][:4] else 1
        if a[1] >= b[1] or int(b[0][-3:]) != expected:
            raise ValueError(f"Check dates or missing issues: {a[0]} -> {b[0]}")
    return draws, hashlib.sha256(raw).hexdigest()


def elementary(weights):
    """Degree-six coefficient of product (1 + weight*x)."""
    coef = [1.] + [0.] * 6
    for w in weights:
        for k in range(6, 0, -1):
            coef[k] += w * coef[k - 1]
    return coef[6]


class Model:
    def __init__(self, decay):
        self.decay = decay
        self.red = [0.] * 33
        self.blue = [0.] * 16

    def weights(self):
        return ([x + 160 * 6 / 33 for x in self.red],
                [x + 10 for x in self.blue])

    def update(self, reds, blue):
        self.red = [v * self.decay for v in self.red]
        self.blue = [v * self.decay for v in self.blue]
        for r in reds:
            self.red[r - 1] += 1
        self.blue[blue - 1] += 1

    def losses(self, reds, blue):
        r, b = self.weights()
        return (math.log(elementary(r)) - sum(math.log(r[i - 1]) for i in reds),
                math.log(sum(b) / b[blue - 1]))


def evaluate(draws):
    n = len(draws)
    if n < 100:
        raise ValueError("At least 100 draws required")
    warm, split = n // 2, n * 4 // 5
    models = {name: Model(d) for name, d in DECAYS.items()}
    validation = dict.fromkeys(models, 0.)
    scores = []
    for i, (issue, _, reds, blue) in enumerate(draws):
        if i == split:
            candidate = min(validation, key=validation.get)
        for name, model in models.items():
            if warm <= i < split:
                validation[name] += sum(model.losses(reds, blue))
            if i >= split and name == candidate:
                scores.append((issue, *model.losses(reds, blue)))
            model.update(reds, blue)
    mean = [sum(row[k] for row in scores) / len(scores) for k in (1, 2)]
    gain = (sum(BASE) - sum(mean)) * len(scores)
    selected = candidate if gain >= math.log(20) else "uniform"
    summary = dict(draws=n, cutoff=draws[-1][:2], test_from=scores[0][0],
                   test_n=len(scores), candidate=candidate, mean_loss=mean,
                   baseline_loss=BASE, log_likelihood_ratio=gain, selected=selected)
    return summary, models, scores


def ticket(rng, red, blue):
    # Prefix coefficients give exact conditional inclusion probabilities.
    rows = [[1.] + [0.] * 6]
    for w in red:
        prev = rows[-1]
        rows.append([1.] + [prev[k] + w * prev[k-1] for k in range(1, 7)])
    chosen = []
    for i in range(len(red), 0, -1):
        k = 6 - len(chosen)
        if not k:
            break
        if rng.random() < red[i-1] * rows[i-1][k-1] / rows[i][k]:
            chosen.append(i)
    return sorted(chosen), rng.choices(range(1, 17), weights=blue)[0]


def simulate(n, boost, rng):
    weights = [boost] + [1.] * 15
    return [(str(i), "", rng.sample(range(1, 34), 6),
             rng.choices(range(1, 17), weights)[0]) for i in range(n)]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=["backtest", "predict", "experiment"])
    p.add_argument("--data", default="history.json")
    p.add_argument("--cutoff", type=date.fromisoformat)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--count", type=int, default=10, choices=range(1, 101), metavar="1..100")
    p.add_argument("--runs", type=int, default=20)
    p.add_argument("--length", type=int, help="simulation length (default: history length)")
    p.add_argument("--output", help="create a new JSON file; refuses overwrites")
    p.add_argument("--trace", action="store_true", help="include per-issue holdout losses")
    args = p.parse_args()
    rng = random.Random(args.seed)
    draws, digest = history(args.data, args.cutoff)
    report, models, scores = evaluate(draws)
    report.update(version=VERSION, input_sha256=digest, seed=args.seed)
    if args.trace:
        report["issue_red_loss_blue_loss"] = scores
    if args.command == "predict":
        selected = report["selected"]
        r, b = models[selected].weights() if selected in models else ([1.] * 33, [1.] * 16)
        tickets = []
        while len(tickets) < args.count:
            t = ticket(rng, r, b)
            if t not in tickets:
                tickets.append(t)
        report["tickets"] = tickets
    if args.command == "experiment":
        length = args.length or len(draws)
        if args.runs < 1 or length < 100:
            p.error("runs >= 1 and length >= 100 required")
        report.update(simulation_length=length, runs_per_bias=args.runs, experiment=[])
        for boost in (1, 1.5, 2, 4):
            gains = [evaluate(simulate(length, boost, rng))[0]["log_likelihood_ratio"]
                     for _ in range(args.runs)]
            rate = sum(g >= math.log(20) for g in gains) / len(gains)
            report["experiment"].append(dict(blue_01_weight=boost, detection_rate=rate))
            if boost == 1 and length == len(draws):
                report["null_upper_tail_mc"] = (1 + sum(g >= report["log_likelihood_ratio"]
                                                         for g in gains)) / (1 + len(gains))
    result = json.dumps(report, indent=2)
    if args.output:
        with open(args.output, "x", encoding="utf8") as f:
            f.write(result + "\n")
    print(result)


if __name__ == "__main__":
    main()
