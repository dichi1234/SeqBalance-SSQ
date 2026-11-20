"""Freeze a next-draw forecast or score a frozen forecast against draw history."""
import argparse
import hashlib
import json
import math
import random
from datetime import date, datetime, timezone
from pathlib import Path

from kdpp import compare, normalizer, pair_count
from ssq import BASE, elementary, evaluate, history, ticket


def forecast(draws, digest, target, seed, calibrated=False, kdpp=False):
    last = draws[-1][0]
    if not (len(target) == 7 and target.isdigit() and
            (int(target) == int(last) + 1 or target == f"{int(last[:4]) + 1}001")):
        raise ValueError("Target must be the next issue after the data cutoff")
    summary, models, _ = evaluate(draws)
    distributions = {}
    weights = {name: model.weights() for name, model in models.items()}
    weights["uniform"] = ([1.] * 33, [1.] * 16)
    weights["v1.1"] = (weights["long"][0], weights["uniform"][1])
    ticket_model = "v1.1"
    if calibrated or kdpp:
        ticket_model = "v1.2"
        weights[ticket_model] = ([math.sqrt(x) for x in weights["long"][0]],
                                 [x ** 0.25 for x in weights["recent"][1]])
    for name, (reds, blues) in weights.items():
        distributions[name] = dict(red_weights=reds, blue_prob=[v / sum(blues) for v in blues])
    if kdpp:
        fit = compare(draws)
        ticket_model = "v1.3"
        weights[ticket_model] = weights["v1.2"]
        distributions[ticket_model] = dict(distributions["v1.2"], pairs=fit["next_pairs"],
                                            penalty=fit["selected"])
    rng = random.Random(seed)
    tickets = []
    while len(tickets) < 10:
        entry = ticket(rng, *weights[ticket_model])
        if kdpp and fit["selected"] > 0:
            acceptance = (1 - fit["selected"]) ** pair_count(entry[0], fit["next_pairs"])
            if rng.random() >= acceptance:
                continue
        if entry not in tickets:
            tickets.append(entry)
    return dict(schema=2, target=target, cutoff=draws[-1][:2], draws=len(draws),
                generated_utc=datetime.now(timezone.utc).isoformat(), history_sha256=digest,
                v1_0_model=summary["selected"], distributions=distributions,
                ticket_model=ticket_model, seed=seed, tickets=tickets)


def score(record, draw):
    issue, day, reds, blue = draw
    if record.get("schema") != 2 or record["target"] != issue or record["cutoff"][0] >= issue:
        raise ValueError("A matching schema-2 forecast dating from an earlier issue is required")
    results = {}
    for name, dist in record["distributions"].items():
        r, b = dist["red_weights"], dist["blue_prob"]
        if (len(r) != 33 or len(b) != 16 or not math.isclose(sum(b), 1.)
                or any(not math.isfinite(v) or v <= 0 for v in r + b)):
            raise ValueError("Invalid frozen probability distribution")
        red_loss = math.log(elementary(r)) - sum(math.log(r[i-1]) for i in reds)
        if name == "v1.3":
            pairs, penalty = dist["pairs"], dist["penalty"]
            ids = [i for pair in pairs for i in pair]
            if (not 0 <= penalty < 1 or any(len(pair) != 2 for pair in pairs)
                    or len(ids) != len(set(ids)) or any(i not in range(1,34) for i in ids)):
                raise ValueError("Invalid k-DPP pair blocks")
            red_loss += (math.log(normalizer(r, pairs, penalty) / elementary(r))
                         - pair_count(reds, pairs) * math.log1p(-penalty))
        blue_loss = -math.log(b[blue-1])
        results[name] = dict(red_loss=red_loss, blue_loss=blue_loss,
                             gain_over_uniform=sum(BASE) - red_loss - blue_loss)
    results["v1.0"] = results[record["v1_0_model"]]
    return dict(issue=issue, date=day, red=reds, blue=blue, scores=results,
                v11_gain_over_v10=results["v1.1"]["gain_over_uniform"] -
                                  results["v1.0"]["gain_over_uniform"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    predict = actions.add_parser("predict")
    predict.add_argument("--target", required=True)
    predict.add_argument("--cutoff", type=date.fromisoformat)
    predict.add_argument("--seed", type=int, default=42)
    predict.add_argument("--calibrated", action="store_true", help="include and sample the v1.2 candidate")
    predict.add_argument("--kdpp", action="store_true", help="fit and freeze v1.3 pair repulsion")
    scoring = actions.add_parser("score")
    scoring.add_argument("--forecast", required=True, type=Path)
    for command in (predict, scoring):
        command.add_argument("--data", default="history.json")
        command.add_argument("--output", type=Path)
    args = parser.parse_args()
    draws, digest = history(args.data, getattr(args, "cutoff", None))
    if args.action == "predict":
        result = forecast(draws, digest, args.target, args.seed, args.calibrated, args.kdpp)
    else:
        raw = args.forecast.read_bytes()
        record = json.loads(raw)
        if record.get("schema") != 2:
            parser.error("This forecast lacks the frozen distributions required for scoring")
        draw = next((d for d in draws if d[0] == record["target"]), None)
        if draw is None:
            parser.error("Target issue is absent from the supplied history")
        result = score(record, draw)
        result.update(forecast_sha256=hashlib.sha256(raw).hexdigest(), history_sha256=digest)
    data = json.dumps(result, indent=2)
    if args.output:
        with args.output.open("x", encoding="utf8") as stream:
            stream.write(data + "\n")
    print(data)


if __name__ == "__main__":
    main()
