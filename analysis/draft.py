"""Test how much a ten-hero draft adds to a pre-match team rating.

Captain's Mode matches must have both team IDs, five distinct heroes per side,
a dated start, positive duration and a game result. Teams and heroes begin at
neutral log odds. The common baseline learns a Radiant intercept and one
rating per team. The draft extension adds a signed main effect for each hero.
It does not model hero pairings or individual players.

Both forecasts use fixed update sizes throughout. A finished match's error
updates team ratings, Radiant bias and hero effects at steps of 0.10, 0.003 and
0.010, respectively. Inactive team and hero effects halve every 365 and 90 days.
The evaluation stream starts in 2024 after a 2016–23 warm-up. Models continue
to learn during evaluation, always using the same delayed release of outcomes.
Weekly bootstrap samples keep the two models' losses for a match together.
"""
import argparse
import csv
import heapq
import json
import math
import random
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path


TEST_START = date(2024, 1, 1)
ROOT = Path(__file__).resolve().parents[1]
SECONDS_PER_DAY = 86400


@dataclass(frozen=True, slots=True)
class Match:
    match_id: int
    start: int
    duration: int
    won: int
    teams: tuple
    radiant: tuple
    dire: tuple


def numeric_id(raw):
    if not raw:
        return 0
    try:
        value = float(raw)
        return int(value) if value.is_integer() and value > 0 else 0
    except ValueError:
        return 0


def records(path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        yield from csv.DictReader(source)


def load_matches(raw):
    matches = {}
    conflicts = set()
    counts = Counter()
    parts = sorted(raw.glob("*/main_metadata.csv"))
    if not parts:
        raise FileNotFoundError(f"No match metadata in {raw}/*")
    for metadata in parts:
        teams = {}
        for row in records(metadata.with_name("teams.csv")):
            pair = tuple(numeric_id(row[key]) for key in ("radiant.team_id", "dire.team_id"))
            if all(pair) and pair[0] != pair[1]:
                teams[row["match_id"]] = pair
        picks = defaultdict(lambda: [[], []])
        for row in records(metadata.with_name("picks_bans.csv")):
            key = row["match_id"]
            if key not in teams or row["is_pick"].lower() != "true":
                continue
            if row["team"] in ("0", "0.0", "1", "1.0"):
                picks[key][int(float(row["team"]))].append(numeric_id(row["hero_id"]))
        for row in records(metadata):
            counts["metadataRows"] += 1
            key = row["match_id"]
            if numeric_id(row["game_mode"]) != 2 or key not in teams or key not in picks:
                continue
            radiant, dire = picks[key]
            draft = radiant + dire
            if len(radiant) != 5 or len(dire) != 5 or 0 in draft or len(set(draft)) != 10:
                continue
            winner = row["radiant_win"].lower()
            duration = numeric_id(row["duration"])
            if winner not in ("true", "false") or not duration or not row["start_date_time"]:
                continue
            stamp = datetime.fromisoformat(row["start_date_time"])
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=timezone.utc)
            match = Match(int(key), int(stamp.timestamp()), duration, int(winner == "true"),
                          teams[key], tuple(sorted(radiant)), tuple(sorted(dire)))
            if match.match_id in matches and matches[match.match_id] != match:
                conflicts.add(match.match_id)
            matches[match.match_id] = match
    for key in conflicts:
        matches.pop(key)
    counts["conflictingEligibleRecords"] = len(conflicts)
    return sorted(matches.values(), key=lambda m: (m.start, m.match_id)), dict(counts)


class Ratings:
    """Online log-odds adjustments, shrinking inactive IDs back toward zero."""
    def __init__(self, half_life_days):
        self.values = {}
        self.half_life = half_life_days * SECONDS_PER_DAY

    def get(self, key, now):
        if key not in self.values:
            return 0.0
        value, previous = self.values[key]
        return value * 0.5 ** ((now - previous) / self.half_life)

    def add(self, key, now, amount):
        self.values[key] = self.get(key, now) + amount, now


def logistic(x):
    return 1 / (1 + math.exp(-x))


def available_at(match):
    # Scores from a match enter the model only after its estimated finish,
    # a full calendar day of buffer, and the following midnight.
    end_day = (match.start + match.duration) // SECONDS_PER_DAY
    return (end_day + 2) * SECONDS_PER_DAY


def forecast(matches):
    teams, heroes = Ratings(365), Ratings(90)
    side = 0.0
    pending = []
    for match in matches:
        while pending and pending[0][0] <= match.start:
            ready, _, old, base, draft = heapq.heappop(pending)
            team_step = 0.10 * (old.won - base)
            teams.add(old.teams[0], ready, team_step)
            teams.add(old.teams[1], ready, -team_step)
            side += 0.003 * (old.won - base)
            hero_step = 0.010 * (old.won - draft)
            for hero in old.radiant:
                heroes.add(hero, ready, hero_step)
            for hero in old.dire:
                heroes.add(hero, ready, -hero_step)
        odds = side + teams.get(match.teams[0], match.start) - teams.get(match.teams[1], match.start)
        lineup = sum(heroes.get(h, match.start) for h in match.radiant)
        lineup -= sum(heroes.get(h, match.start) for h in match.dire)
        base, draft = logistic(odds), logistic(odds + lineup)
        heapq.heappush(pending, (available_at(match), match.match_id, match, base, draft))
        yield match, base, draft


def match_date(match):
    return datetime.fromtimestamp(match.start, timezone.utc).date()


def evaluate(matches):
    by_year = defaultdict(lambda: [0, 0.0, 0.0])
    by_week = defaultdict(lambda: [0, 0.0])
    correct = [0, 0]
    for match, base, draft in forecast(matches):
        day = match_date(match)
        if day < TEST_START:
            continue
        base_loss, draft_loss = (base - match.won) ** 2, (draft - match.won) ** 2
        year = by_year[day.year]
        year[0] += 1
        year[1] += base_loss
        year[2] += draft_loss
        week = by_week[day.isocalendar()[:2]]
        week[0] += 1
        week[1] += draft_loss - base_loss
        correct[0] += int((base >= 0.5) == match.won)
        correct[1] += int((draft >= 0.5) == match.won)
    total = sum(x[0] for x in by_year.values())
    if not total:
        raise ValueError("No eligible evaluation matches")
    rng = random.Random(20261202)
    weeks = list(by_week.values())
    deltas = []
    for _ in range(2000):
        sample = rng.choices(weeks, k=len(weeks))
        deltas.append(sum(x[1] for x in sample) / sum(x[0] for x in sample))
    deltas.sort()
    return {
        "eligible": len(matches), "testStart": TEST_START.isoformat(),
        "testEnd": match_date(matches[-1]).isoformat(), "testN": total,
        "baselineBrier": sum(x[1] for x in by_year.values()) / total,
        "draftBrier": sum(x[2] for x in by_year.values()) / total,
        "baselineAccuracy": correct[0] / total, "draftAccuracy": correct[1] / total,
        "deltaCI": [deltas[49], deltas[1949]], "testWeeks": len(weeks),
        "byYear": [{"year": y, "n": n, "baselineBrier": a / n, "draftBrier": b / n}
                   for y, (n, a, b) in sorted(by_year.items())],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path, help="Directory containing the per-period CSV folders")
    parser.add_argument("--out", type=Path, default=ROOT / "docs/data/draft.json")
    args = parser.parse_args()
    matches, coverage = load_matches(args.raw)
    summary = {**evaluate(matches), **coverage}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
