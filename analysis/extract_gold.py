"""Join match outcomes to verified clock-aligned gold differences."""
import argparse
import csv
import gzip
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

from download import PERIODS, ROOT

MINUTES = (10, 20, 30)
DATA = ROOT / "docs/data"


def read_outcomes(raw):
    matches = {}
    for period in PERIODS:
        with (raw / period / "main_metadata.csv").open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                key = int(row["match_id"])
                if row["radiant_win"] not in ("True", "False"):
                    raise ValueError(f"Unknown outcome for {key}")
                record = (row["start_date_time"][:10], int(row["duration"]), int(row["radiant_win"] == "True"))
                if key in matches and matches[key] != record:
                    raise ValueError(f"Conflicting metadata for match {key}")
                matches[key] = record
    return matches


def read_clocks(folder):
    requested = {}
    for year in range(2016, 2027):
        with (folder / f"{year}.csv").open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                key = int(row["match_id"])
                offsets = {}
                for minute in MINUTES:
                    index, gold = row[f"minute{minute}"], row[f"gold{minute}"]
                    if index and gold:
                        offsets[int(index)] = (minute, int(gold))
                if key in requested and requested[key] != offsets:
                    raise ValueError(f"Conflicting clock information for match {key}")
                if offsets:
                    requested[key] = offsets
    return requested


def find_samples(raw, requested):
    found = {}
    for period in PERIODS:
        with (raw / period / "radiant_gold_adv.csv").open(encoding="utf-8-sig", newline="") as stream:
            rows = csv.reader(stream)
            header = next(rows)
            id_col, idx_col, gold_col = [header.index(k) for k in ("match_id", "minute", "gold")]
            for row in rows:
                key = int(row[id_col])
                expected = requested.get(key)
                if not expected or not row[idx_col]:
                    continue
                clock = expected.get(int(row[idx_col]))
                if clock is None or not row[gold_col]:
                    continue
                minute, player_total = clock
                amount = float(row[gold_col])
                value = int(amount) if amount.is_integer() and amount == player_total else None
                lookup = (key, minute)
                if lookup in found and found[lookup] != value:
                    value = None
                found[lookup] = value
    return found


def build(raw, clocks):
    matches = read_outcomes(raw)
    requested = read_clocks(clocks)
    samples = find_samples(raw, requested)
    qa = defaultdict(Counter)
    DATA.mkdir(parents=True, exist_ok=True)
    path = DATA / "match-checkpoints.csv.gz"
    temp = path.with_suffix(".tmp")
    with temp.open("wb") as out, gzip.GzipFile(filename="", fileobj=out, mode="wb", mtime=0) as compressed:
        with io.TextIOWrapper(compressed, encoding="utf-8", newline="") as text:
            writer = csv.writer(text, lineterminator="\n")
            writer.writerow(["match_id", "date", "duration_seconds", "radiant_win", "gold10", "gold20", "gold30"])
            for key, (date, duration, win) in sorted(matches.items()):
                values = []
                expected_minutes = {m for m, _ in requested.get(key, {}).values()}
                for minute in MINUTES:
                    sample = samples.get((key, minute))
                    if duration <= minute * 60:
                        reason = "ended"
                    elif minute not in expected_minutes:
                        reason = "no_verified_clock"
                    elif (key, minute) not in samples:
                        reason = "missing_gold_row"
                    elif sample is None:
                        reason = "gold_disagrees"
                    elif sample == 0:
                        reason = "tied"
                    else:
                        reason = "eligible"
                    qa[minute][reason] += 1
                    values.append(sample if reason in ("eligible", "tied") else None)
                writer.writerow([key, date, duration, win, *values])
    temp.replace(path)
    (DATA / "coverage.json").write_text(json.dumps(qa, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(qa, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw", type=Path, default=ROOT / "work/raw")
    p.add_argument("--clocks", type=Path, default=ROOT / "work/clocks")
    args = p.parse_args()
    build(args.raw, args.clocks)
