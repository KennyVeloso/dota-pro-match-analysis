"""Map the gold export's row labels to actual game-clock timestamps.

Run on the version 257 Kaggle zip, without extracting the player tables.
For each match the ten player clocks must agree. At each requested second,
sum the players' cumulative gold, Radiant minus Dire, for an independent
cross-check against the match-level gold export.
"""
import argparse
import csv
import io
import json
import math
import re
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path


CHECKPOINTS = (10, 20, 30)
SLOTS = frozenset([0, 1, 2, 3, 4, 128, 129, 130, 131, 132])
COLUMNS = ["match_id", "clock_status", *[f"minute{m}" for m in CHECKPOINTS],
           *[f"gold{m}" for m in CHECKPOINTS]]


@lru_cache(maxsize=2048)
def read_clock(text):
    try:
        times = tuple(json.loads(text))
    except (TypeError, ValueError):
        return ()
    if not times or any(type(s) not in (int, float) or not math.isfinite(s) for s in times):
        return ()
    if any(a >= b for a, b in zip(times, times[1:])):
        return ()
    return times


@lru_cache(maxsize=2048)
def positions(times):
    indices = {second: n + 1 for n, second in enumerate(times)}
    return tuple(indices.get(m * 60) for m in CHECKPOINTS)


def player_record(times_text, gold_text):
    times = read_clock(times_text)
    if not times:
        return (), ()
    try:
        gold = json.loads(gold_text)
    except (ValueError, TypeError):
        return times, (None,) * len(CHECKPOINTS)
    if not isinstance(gold, list) or len(gold) != len(times):
        return times, (None,) * len(CHECKPOINTS)
    values = []
    for i in positions(times):
        value = gold[i - 1] if i is not None else None
        values.append(int(value) if type(value) in (int, float) and
                      math.isfinite(value) and value == int(value) else None)
    return times, tuple(values)


def summarize(match_id, players, conflict):
    row = dict.fromkeys(COLUMNS)
    row["match_id"] = match_id
    if conflict or set(players) != SLOTS:
        row["clock_status"] = "conflicting_or_incomplete_roster"
        return row
    clocks = {record[0] for record in players.values()}
    if () in clocks or len(clocks) != 1:
        row["clock_status"] = "missing_or_disagreeing_clocks"
        return row
    times = clocks.pop()
    row["clock_status"] = "regular" if all(t == i * 60 for i, t in enumerate(times)) else "irregular"
    for j, (minute, label) in enumerate(zip(CHECKPOINTS, positions(times))):
        if label is None:
            continue
        values = [(slot, record[1][j]) for slot, record in players.items()]
        if any(v is None for _, v in values):
            continue
        row[f"minute{minute}"] = label
        row[f"gold{minute}"] = sum(value if slot < 128 else -value for slot, value in values)
    return row


def audit_year(task):
    archive, year, members, dest = task
    csv.field_size_limit(128 * 1024 * 1024)
    by_match = defaultdict(dict)
    conflicts = set()
    with zipfile.ZipFile(archive) as source:
        for member in members:
            with source.open(member) as raw, io.TextIOWrapper(raw, encoding="utf-8-sig", newline="") as f:
                reader = csv.reader(f)
                header = next(reader)
                match, slot, times, gold = [header.index(k) for k in ("match_id", "player_slot", "times", "gold_t")]
                for row in reader:
                    match_id = int(row[match])
                    roster = by_match[match_id]
                    try:
                        seat = int(float(row[slot]))
                    except ValueError:
                        conflicts.add(match_id)
                        continue
                    record = player_record(row[times], row[gold])
                    previous = roster.setdefault(seat, record)
                    if previous != record:
                        conflicts.add(match_id)
    path = dest / f"{year}.csv"
    temp = path.with_suffix(".tmp")
    summary = Counter()
    with temp.open("w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        for match_id, players in sorted(by_match.items()):
            row = summarize(match_id, players, match_id in conflicts)
            summary[row["clock_status"]] += 1
            for m in CHECKPOINTS:
                label = row[f"minute{m}"]
                if label is not None:
                    summary[f"available_at_{m}"] += 1
                    if label != m + 1:
                        summary[f"shifted_at_{m}"] += 1
            writer.writerow(row)
    temp.replace(path)
    print(f"Clock audit {year}: {len(by_match):,} matches", flush=True)
    return year, dict(sorted(summary.items()))


def run(archive, dest, jobs):
    with zipfile.ZipFile(archive) as source:
        by_year = defaultdict(list)
        for name in sorted(source.namelist()):
            match = re.fullmatch(r"(20\d{2})(?:\d{2})?/players\.csv", name)
            if match:
                by_year[int(match[1])].append(name)
    if set(by_year) != set(range(2016, 2027)):
        raise ValueError(f"Unexpected year folders: {sorted(by_year)}")
    dest.mkdir(exist_ok=True, parents=True)
    tasks = [(archive, year, files, dest) for year, files in sorted(by_year.items())]
    with ProcessPoolExecutor(jobs) as pool:
        report = dict(pool.map(audit_year, tasks))
    (dest / "clock-audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("archive", type=Path)
    ap.add_argument("--output", default=Path("work/clocks"), type=Path)
    ap.add_argument("--jobs", type=int, default=4)
    args = ap.parse_args()
    run(args.archive, args.output, args.jobs)
