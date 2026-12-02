import csv
import gzip
import json
import re
import unittest
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

DATA = Path(__file__).resolve().parents[1] / "docs/data"


class PublishedChecks(unittest.TestCase):
    def test_annual_twenty_minute_chart_matches_match_export(self):
        summary = json.loads((DATA / "gold.json").read_text(encoding="utf-8"))
        annual = Counter()
        with gzip.open(DATA / "match-checkpoints.csv.gz", "rt", encoding="utf-8") as fp:
            for row in csv.DictReader(fp):
                if row["gold20"] in ("", "0"):
                    continue
                self.assertGreater(int(row["duration_seconds"]), 1200)
                leader_won = (int(row["gold20"]) > 0) == bool(int(row["radiant_win"]))
                annual[int(row["date"][:4]), leader_won] += 1
        for r in summary["rows"]:
            if r["minute"] != 20 or r["band"] != "all" or r["year"] == 0:
                continue
            self.assertEqual((r["wins"], r["n"] - r["wins"]),
                             (annual[r["year"], True], annual[r["year"], False]))
        self.assertEqual(sum(annual.values()), summary["overview"]["eligible20"])

    def test_sponsorship_table_joins_to_published_matches(self):
        with (DATA / "nouns-renewal-2022.csv").open(encoding="utf-8", newline="") as source:
            games = list(csv.DictReader(source))
        case = {game["match_id"]: game for game in games}
        self.assertEqual(len(case), len(games))
        self.assertEqual(len(case), 92)
        rosters = {frozenset(game["nouns_player_ids"].split()) for game in games}
        self.assertEqual(len(rosters), 1)
        self.assertEqual(len(next(iter(rosters))), 5)

        totals = Counter()
        wins = Counter()
        with gzip.open(DATA / "match-checkpoints.csv.gz", "rt", encoding="utf-8", newline="") as source:
            for match in csv.DictReader(source):
                game = case.pop(match["match_id"], None)
                if game is None:
                    continue
                self.assertEqual(game["date_utc"], match["date"])
                period = "pilot" if match["date"] < "2022-07-18" else "renewal"
                self.assertEqual(game["funding_period"], period)
                self.assertIn(game["nouns_side"], ("Radiant", "Dire"))
                winning_side = "Radiant" if match["radiant_win"] == "1" else "Dire"
                won = game["nouns_side"] == winning_side
                self.assertEqual(int(game["nouns_won"]), int(won))
                totals[period] += 1
                wins[period] += won
        self.assertFalse(case, "Every sponsorship game must appear in the published match export")

        document = (DATA.parent / "index.html").read_text(encoding="utf-8")
        table, = re.findall(r'<table\b[^>]*\bid="sponsorship-results"[^>]*>.*?</table>', document, re.S)
        displayed = {row.attrib["data-period"]: [cell.text for cell in row.findall("td")]
                     for row in ET.fromstring(table).findall("tbody/tr")}
        expected = {period: [f"{wins[period]} of {n}", f"{100 * wins[period] / n:.1f}%"]
                    for period, n in totals.items()}
        self.assertEqual(displayed, expected)
