import csv
import gzip
import json
import sys
import unittest
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs/data"
sys.path.insert(0, str(ROOT / "analysis"))
from scheduling import Series, forecast, summarize


class SchedulingChecks(unittest.TestCase):
    def test_published_slots_match_replayed_game_times(self):
        with gzip.open(DATA / "match-checkpoints.csv.gz", "rt", newline="") as stream:
            durations = {r["match_id"]: int(r["duration_seconds"]) for r in csv.DictReader(stream)}
        with (DATA / "series-scheduling.csv").open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len({(r["league_id"], r["series_id"]) for r in rows}), len(rows))
        used = set()
        years = defaultdict(list)
        for r in rows:
            games = r["match_ids"].split()
            self.assertIn(len(games), (2, 3))
            self.assertEqual(len(games), len(set(games)))
            self.assertFalse(used.intersection(games))
            used.update(games)
            for name in ("actual_seconds", "fixed_minutes", "forecast_minutes"):
                r[name] = int(r[name])
            self.assertEqual(r["actual_seconds"], sum(durations[g] for g in games))
            self.assertEqual(r["forecast_minutes"] % 5, 0)
            years[r["start_utc"][:4]].append(r)
        published = json.loads((DATA / "scheduling.json").read_text())
        self.assertEqual(summarize(rows), published["all"])
        self.assertEqual({y: summarize(v) for y, v in years.items()}, published["years"])
        total = published["all"]
        self.assertEqual((len(rows), len(used), total["overTwoHours"], total["fixedFit"], total["forecastFit"]),
                         (18603, 44900, 1226, 17923, 17952))
        example, = (r for r in rows if r["series_id"] == "1014272")
        self.assertEqual((example["start_utc"][:10], example["actual_seconds"], example["forecast_minutes"]),
                         ("2025-09-24", 126 * 60, 130))

    def test_unfinished_series_cannot_influence_a_forecast(self):
        def entry(i, when, seconds):
            return Series(1, i, when, when + timedelta(seconds=seconds), seconds, (i,))
        history = [entry(1, datetime(2021, 1, 1), 3000)]
        history.extend(entry(i + 2, datetime(2023, 1, i + 1), 3600) for i in range(15))
        start = datetime(2024, 1, 1, 12)
        target = entry(20, start, 3600)
        overlap = entry(19, start - timedelta(minutes=1), 36000)
        future = entry(21, start + timedelta(days=1), 7200)
        baseline, = forecast(history + [target])
        with_other_series = list(forecast(history + [overlap, target, future]))
        self.assertEqual(baseline, next(r for r in with_other_series if r["series_id"] == 20))
