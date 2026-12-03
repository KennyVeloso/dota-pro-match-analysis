import csv
import gzip
import json
import re
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analysis"))
from annual_trends import SLOTS, THRESHOLD, verified_curve, winner_deficit

DATA = ROOT / "docs/data"


class AnnualTrendsTests(unittest.TestCase):
    def test_gold_must_cover_the_clock_and_match_the_ten_players(self):
        # Index zero is pregame. Only 0:00 through 2:00 belong to this 126-second game.
        players = [(1, slot, "[-60,0,60,120]", "[0,0,0,0]") for slot in sorted(SLOTS)]
        players[0] = (1, 0, players[0][2], "[30000,2,3,4]")
        gold = {0: 30000, 1: 2, 2: 3, 3: 4}
        self.assertEqual(verified_curve(players, gold, 126), [2, 3, 4])
        self.assertIsNone(verified_curve(players, gold, 181))
        self.assertIsNone(verified_curve(players, {**gold, 2: 10}, 126))
        self.assertIsNone(verified_curve(players[:-1], gold, 126))

    def test_either_side_can_win_after_multiple_deficits(self):
        leads = [0, -24000, 1000, -22000, 15000]
        self.assertEqual(winner_deficit(leads, True), 24000)
        self.assertEqual(winner_deficit([-v for v in leads], False), 24000)
        self.assertLessEqual(winner_deficit([0, -20000, 9000], True), THRESHOLD)
        self.assertEqual(winner_deficit([0, 28000], True), 0)

    def test_recent_radiant_counts_match_published_series_and_independent_results(self):
        with (DATA / "series-scheduling.csv").open(newline="") as f:
            opening_ids = {int(row["match_ids"].split()[0]) for row in csv.DictReader(f)}
        games, wins = Counter(), Counter()
        with gzip.open(DATA / "match-checkpoints.csv.gz", "rt", encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                if int(row["match_id"]) in opening_ids:
                    year = int(row["date"][:4])
                    games[year] += 1
                    wins[year] += int(row["radiant_win"])
        years = json.loads((DATA / "annual-trends.json").read_text(encoding="utf-8"))["years"]
        self.assertEqual(sum(games.values()), len(opening_ids))
        for row in years:
            if row["year"] in games:
                self.assertEqual((row["series_openers"], row["radiant_wins"]),
                                 (games[row["year"]], wins[row["year"]]))

    def test_dashboard_distinguishes_overall_side_rates_from_series_openers(self):
        outcomes = Counter()
        match_ids = set()
        with gzip.open(DATA / "match-checkpoints.csv.gz", "rt", encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                outcomes[row["radiant_win"]] += 1
                match_ids.add(row["match_id"])
        total = len(match_ids)
        self.assertEqual(set(outcomes), {"0", "1"})
        self.assertEqual(total, sum(outcomes.values()))

        html = (ROOT / "docs/index.html").read_text(encoding="utf-8")
        section = html.split('id="starting-side"', 1)[1].split("</section>", 1)[0]
        visible = " ".join(re.sub(r"<[^>]+>", " ", section).split())
        self.assertIn(f"across all {total:,} matches", visible)
        for name, wins in (("Radiant", outcomes["1"]), ("Dire", outcomes["0"])):
            self.assertIn(f"{name} {wins / total:.1%} {wins:,} wins", visible)

        years = json.loads((DATA / "annual-trends.json").read_text(encoding="utf-8"))["years"]
        openers = sum(year["series_openers"] for year in years)
        radiant_wins = sum(year["radiant_wins"] for year in years)
        self.assertIn(f"{radiant_wins / openers:.1%} of first games in best-of-three series "
                      f"({radiant_wins:,} of {openers:,})", visible)

    def test_published_counts_and_example(self):
        report = json.loads((DATA / "annual-trends.json").read_text(encoding="utf-8"))
        with (DATA / "annual-trends.csv").open(newline="") as f:
            csv_rows = list(csv.DictReader(f))
        self.assertEqual([r["year"] for r in report["years"]], list(range(2016, 2027)))
        self.assertEqual(len(csv_rows), len(report["years"]))
        for a, b in zip(report["years"], csv_rows):
            self.assertEqual(a, {key: int(b[key]) for key in a})
        self.assertEqual([sum(r[k] for r in report["years"]) for k in
                          ("matches", "gold_games", "comeback_wins", "series_openers", "radiant_wins")],
                         [211051, 200737, 835, 52924, 26692])
        example = report["example"]
        curve = example["radiantGoldLead"]
        self.assertFalse(example["radiantWon"])
        self.assertEqual((max(curve), curve.index(max(curve))), (22253, 37))
        self.assertLess(curve[45], 0)
