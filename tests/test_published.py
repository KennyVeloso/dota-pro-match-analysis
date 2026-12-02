import csv
import gzip
import json
import unittest
from collections import Counter
from pathlib import Path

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
