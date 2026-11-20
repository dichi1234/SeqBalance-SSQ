"""Advance the fixed 30-draw trial using the latest available draw history."""
import argparse
import hashlib
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from prospective import forecast, score
from ssq import history

ROOT = Path(__file__).resolve().parent
FIRST = "2026134"
LIMIT = 30
CST = timezone(timedelta(hours=8))


def save(path, obj):
    with path.open("x", encoding="utf8") as stream:
        json.dump(obj, stream, indent=2)
        stream.write("\n")


def advance(draws, digest, folder, now):
    folder.mkdir(exist_ok=True)
    files = [ROOT / "forecast_2026134_v12.json", *sorted(folder.glob("forecast_*.json"))]
    actual = {row[0]: row for row in draws}
    totals = dict.fromkeys(("v1.2", "v1.1", "v1.0"), 0.)
    completed = []
    for path in files:
        raw = path.read_bytes()
        record = json.loads(raw)
        target = record["target"]
        if target not in actual:
            break
        draw = actual[target]
        deadline = datetime.fromisoformat(draw[1] + "T21:15:00+08:00")
        if datetime.fromisoformat(record["generated_utc"]) >= deadline:
            raise ValueError(f"Forecast generated after draw deadline: {target}")
        result = score(record, draw)
        result["forecast_sha256"] = hashlib.sha256(raw).hexdigest()
        result["ticket_hits"] = [dict(red=len(set(r) & set(draw[2])), blue=b == draw[3])
                                 for r, b in record["tickets"]]
        out = folder / f"score_{target}.json"
        if out.exists():
            if json.loads(out.read_bytes()) != json.loads(json.dumps(result)):
                raise ValueError(f"Archived score conflicts with history: {target}")
        else:
            save(out, result)
        for model in totals:
            totals[model] += result["scores"][model]["gain_over_uniform"]
        completed.append(target)
    pending = len(files) > len(completed)
    if not pending and len(files) < LIMIT:
        last, day = draws[-1][:2]
        # Keep a stale source from creating a forecast after the scheduled draw.
        next_day = date.fromisoformat(day) + timedelta(days=1)
        while next_day.weekday() not in (1, 3, 6):
            next_day += timedelta(days=1)
        deadline = datetime.fromisoformat(next_day.isoformat() + "T21:15:00+08:00")
        if now < deadline:
            target = str(int(last) + 1) if next_day.year == int(last[:4]) else f"{next_day.year}001"
            save(folder / f"forecast_{target}.json", forecast(draws, digest, target, 42, True))
            pending = True
    return dict(scored=len(completed), planned=LIMIT, pending=int(pending),
                completed=completed, cumulative_gain_over_uniform=totals)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="history_2026133.json")
    args = parser.parse_args()
    draws, digest = history(args.data, None)
    print(json.dumps(advance(draws, digest, ROOT / "trial", datetime.now(CST)), indent=2))
