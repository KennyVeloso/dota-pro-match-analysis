"""Back-test playing-time budgets for completed best-of-three Dota 2 series."""
import argparse
import csv
import json
from bisect import bisect_left
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import ceil
from pathlib import Path

from download import PERIODS, ROOT
from draft import numeric_id, records


@dataclass(frozen=True)
class Game:
    match: int
    start: datetime
    seconds: int
    mode: int
    kind: int
    teams: tuple
    winner: int


@dataclass(frozen=True)
class Series:
    league: int
    series_id: int
    start: datetime
    end: datetime
    seconds: int
    matches: tuple


def load_series(raw):
    grouped = defaultdict(list)
    seen = {}
    for period in PERIODS:
        folder = raw / period
        team_ids = defaultdict(set)
        for row in records(folder / "teams.csv"):
            match = numeric_id(row["match_id"])
            pair = tuple(numeric_id(row[f"{side}.team_id"]) for side in ("radiant", "dire"))
            team_ids[match].add(pair)
        for row in records(folder / "main_metadata.csv"):
            key = (numeric_id(row["leagueid"]), numeric_id(row["series_id"]))
            if not all(key):
                continue
            match = numeric_id(row["match_id"])
            metadata = [numeric_id(row.get(f"{side}_team_id")) for side in ("radiant", "dire")]
            options = team_ids.get(match, set())
            recorded = next(iter(options)) if len(options) == 1 else (0, 0)
            pair = tuple(0 if a and b and a != b else a or b for a, b in zip(metadata, recorded))
            side = {"True": 0, "False": 1}.get(row["radiant_win"])
            game = Game(match, datetime.fromisoformat(row["start_date_time"]),
                        numeric_id(row["duration"]), numeric_id(row["game_mode"]),
                        numeric_id(row["series_type"]), pair, pair[side] if side is not None else 0)
            if match in seen:
                if seen[match] != (key, game):
                    raise ValueError(f"Conflicting metadata for match {match}")
                continue
            seen[match] = key, game
            grouped[key].append(game)

    for (league, series_id), games in grouped.items():
        if len(games) not in (2, 3):
            continue
        games.sort(key=lambda g: (g.start, g.match))
        pair = set(games[0].teams)
        if len(pair) != 2 or 0 in pair:
            continue
        if any(g.kind != 1 or g.mode != 2 or not g.seconds or not g.winner
               or set(g.teams) != pair for g in games):
            continue
        if any(a.start + timedelta(seconds=a.seconds) > b.start for a, b in zip(games, games[1:])):
            continue
        wins_before_last = Counter(g.winner for g in games[:-1])
        if max(wins_before_last.values()) >= 2 or wins_before_last[games[-1].winner] != 1:
            continue
        yield Series(league, series_id, games[0].start,
                     games[-1].start + timedelta(seconds=games[-1].seconds),
                     sum(g.seconds for g in games), tuple(g.match for g in games))


def percentile95(values):
    ordered = sorted(values)
    return ordered[ceil(0.95 * len(ordered)) - 1]


def five_minute_slot(seconds):
    return 5 * ceil(seconds / 300)


def forecast(series):
    initial = [s.seconds for s in series if s.end.year < 2022]
    fallback = percentile95(initial)
    histories = defaultdict(list)
    for s in series:
        histories[s.league].append((s.end, s.series_id, s.seconds))
    for history in histories.values():
        history.sort()
    predictions = []
    for s in sorted(series, key=lambda series: (series.start, series.league, series.series_id)):
        if s.start.year < 2022:
            continue
        history = histories[s.league]
        # A series finishing exactly at this start is also unavailable to the planner.
        stop = bisect_left(history, (s.start,))
        prior = history[max(0, stop - 30):stop]
        estimate = percentile95(p[2] for p in prior) if len(prior) >= 15 else fallback
        predictions.append((s, estimate, len(prior)))
    calibration = [(s.seconds, estimate) for s, estimate, _ in predictions if s.end.year < 2024]
    fixed = five_minute_slot(percentile95(actual for actual, _ in calibration))
    allowance = percentile95(actual - estimate for actual, estimate in calibration)
    for s, estimate, prior_count in predictions:
        if s.start.year >= 2024:
            yield {"start_utc": s.start.isoformat(), "league_id": s.league,
                   "series_id": s.series_id, "match_ids": " ".join(map(str, s.matches)),
                   "recent_series_available": prior_count, "actual_seconds": s.seconds,
                   "fixed_minutes": fixed, "forecast_minutes": five_minute_slot(estimate + allowance)}


def summarize(rows):
    return {"n": len(rows),
            "overTwoHours": sum(r["actual_seconds"] > 7200 for r in rows),
            "fixedMinutes": sum(r["fixed_minutes"] for r in rows) / len(rows),
            "forecastMinutes": sum(r["forecast_minutes"] for r in rows) / len(rows),
            "fixedFit": sum(r["actual_seconds"] <= 60 * r["fixed_minutes"] for r in rows),
            "forecastFit": sum(r["actual_seconds"] <= 60 * r["forecast_minutes"] for r in rows)}


def publish(raw, output):
    rows = list(forecast(list(load_series(raw))))
    yearly = defaultdict(list)
    for row in rows:
        yearly[row["start_utc"][:4]].append(row)
    summary = {"firstStart": rows[0]["start_utc"][:10], "lastStart": rows[-1]["start_utc"][:10],
               "all": summarize(rows), "years": {y: summarize(v) for y, v in sorted(yearly.items())}}
    output.mkdir(parents=True, exist_ok=True)
    with (output / "series-scheduling.csv").open("w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    (output / "scheduling.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path, help="Version 257 tables prepared by analysis/download.py")
    parser.add_argument("--output", type=Path, default=ROOT / "docs/data")
    options = parser.parse_args()
    publish(options.raw, options.output)
