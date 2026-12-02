"""Build the yearly comeback and starting-side charts from Kaggle release 257.

Run after analysis/download.py, passing the extracted raw directory and original zip.
The gold export numbers samples from 1. The ten player clocks map those samples
to elapsed game time, and their gold totals independently verify every minute.
"""
import argparse
import csv
import io
import json
import sqlite3
import zipfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from functools import lru_cache
from itertools import groupby, repeat
from operator import itemgetter
from pathlib import Path

from clock_audit import SLOTS, read_clock
from download import PERIODS, ROOT, VERSION
from draft import records
from scheduling import load_series

THRESHOLD = 20_000
EXAMPLE = 8448290176


@lru_cache(maxsize=2048)
def minute_positions(times, last_minute):
    if len(times) < last_minute + 1:
        return ()
    positions = {second: i for i, second in enumerate(times)}
    try:
        return tuple(positions[60 * minute] for minute in range(last_minute + 1))
    except KeyError:
        return ()


def verified_curve(players, team_gold, duration):
    """Return signed Radiant leads for whole minutes, or None for an incomplete graph."""
    if duration <= 0 or not team_gold or len(players) != 10 or {p[1] for p in players} != SLOTS:
        return None
    clocks = {read_clock(p[2]) for p in players}
    if len(clocks) != 1:
        return None
    times = clocks.pop()
    positions = minute_positions(times, duration // 60)
    if not positions or any(i not in team_gold for i in positions):
        return None
    totals = [0] * len(positions)
    for _, slot, _, gold_text in players:
        try:
            gold = json.loads(gold_text)
        except (ValueError, TypeError):
            return None
        if not isinstance(gold, list) or len(gold) != len(times):
            return None
        sign = 1 if slot < 128 else -1
        for minute, i in enumerate(positions):
            if type(gold[i]) is not int:
                return None
            totals[minute] += sign * gold[i]
    return totals if all(totals[m] == team_gold[i] for m, i in enumerate(positions)) else None


def winner_deficit(curve, radiant_win):
    return max(0, -min(curve) if radiant_win else max(curve))


def read_period(raw, archive, period, selected_matches=None):
    csv.field_size_limit(128 * 1024 * 1024)
    folder = raw / period
    games = {}
    for row in records(folder / "main_metadata.csv"):
        match = int(row["match_id"])
        if selected_matches is not None and match not in selected_matches:
            continue
        if match in games:
            raise ValueError(f"Duplicate match ID {match}")
        games[match] = (row["start_date_time"][:10], int(row["duration"]),
                        {"True": 1, "False": 0}[row["radiant_win"]])
    team_gold = defaultdict(dict)
    for row in records(folder / "radiant_gold_adv.csv"):
        match = int(row["match_id"])
        if match in games and row["gold"]:
            samples = team_gold[match]
            index = int(row["minute"]) - 1
            value = float(row["gold"])
            if index < 0 or index in samples or not value.is_integer():
                raise ValueError(f"Invalid gold sample in {period}: {row['match_id']}, {index + 1}")
            samples[index] = int(value)

    depths = {}
    example = None
    with zipfile.ZipFile(archive) as z, z.open(f"{period}/players.csv") as source, \
            io.TextIOWrapper(source, encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
        match_col, slot_col, clock_col, gold_col = [header.index(k) for k in
                                                   ("match_id", "player_slot", "times", "gold_t")]
        # The pinned export groups each match's ten rows together.
        players = ((int(r[match_col]), int(float(r[slot_col])), r[clock_col], r[gold_col]) for r in reader)
        for match, group in groupby(players, key=itemgetter(0)):
            if match not in games:
                continue
            if match in depths:
                raise ValueError(f"Repeated group of player rows for match {match}")
            day, duration, won = games[match]
            curve = verified_curve(list(group), team_gold.get(match), duration)
            depths[match] = None if curve is None else winner_deficit(curve, won)
            if match == EXAMPLE and curve is not None:
                teams = next(r for r in records(folder / "teams.csv") if int(r["match_id"]) == match)
                example = {"matchId": match, "date": day, "radiant": teams["radiant.name"],
                           "dire": teams["dire.name"], "radiantWon": bool(won), "radiantGoldLead": curve}
    return [(match, day, won, depths.get(match)) for match, (day, _, won) in games.items()], example


def collect(raw, archive, jobs):
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        db.execute("CREATE TABLE games (match_id INTEGER PRIMARY KEY, day TEXT, radiant_win INTEGER, depth INTEGER)")
        db.execute("CREATE TABLE openers (match_id INTEGER PRIMARY KEY)")
        db.executemany("INSERT INTO openers VALUES (?)", ((s.matches[0],) for s in load_series(raw)))
        example = None
        with ProcessPoolExecutor(jobs) as pool:
            for games, candidate in pool.map(read_period, repeat(raw), repeat(archive), PERIODS):
                db.executemany("INSERT INTO games VALUES (?, ?, ?, ?)", games)
                if candidate is not None:
                    example = candidate
        missing = db.execute("SELECT match_id FROM openers EXCEPT SELECT match_id FROM games").fetchone()
        if missing or example is None:
            raise ValueError("Missing series opener or example game in the source data")
        years = db.execute("""
            SELECT CAST(substr(day,1,4) AS INTEGER) AS year, COUNT(*) AS matches,
                   COUNT(depth) AS gold_games,
                   SUM(CASE WHEN depth > ? THEN 1 ELSE 0 END) AS comeback_wins,
                   COUNT(o.match_id) AS series_openers,
                   SUM(CASE WHEN o.match_id IS NOT NULL THEN radiant_win ELSE 0 END) AS radiant_wins
            FROM games LEFT JOIN openers o USING (match_id)
            GROUP BY year ORDER BY year
        """, (THRESHOLD,)).fetchall()
        first, last = db.execute("SELECT MIN(day), MAX(day) FROM games").fetchone()
    return {"release": VERSION, "firstDate": first, "lastDate": last, "thresholdGold": THRESHOLD,
            "years": [dict(row) for row in years], "example": example}


def publish(data, out):
    out.mkdir(parents=True, exist_ok=True)
    base = out / "annual-trends"
    temp_csv = base.with_suffix(".csv.tmp")
    with temp_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=[*data["years"][0], "comebacks_per_1000", "radiant_win_percent"],
                                lineterminator="\n")
        writer.writeheader()
        for row in data["years"]:
            n, m = row["gold_games"], row["series_openers"]
            writer.writerow({**row, "comebacks_per_1000": round(1000 * row["comeback_wins"] / n, 4) if n else "",
                             "radiant_win_percent": round(100 * row["radiant_wins"] / m, 4) if m else ""})
    temp_json = base.with_suffix(".json.tmp")
    temp_json.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temp_csv.replace(base.with_suffix(".csv"))
    temp_json.replace(base.with_suffix(".json"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--output", type=Path, default=ROOT / "docs/data")
    opts = parser.parse_args()
    publish(collect(opts.raw, opts.archive, opts.jobs), opts.output)
