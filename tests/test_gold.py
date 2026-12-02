import sqlite3
import unittest
from pathlib import Path

SQL = (Path(__file__).resolve().parents[1] / "analysis/gold.sql").read_text(encoding="utf-8")


class GoldStudyTests(unittest.TestCase):
    def test_signed_team_margin_ties_missing_and_bin_edges(self):
        with sqlite3.connect(":memory:") as db:
            db.execute("CREATE TABLE matches(date TEXT, radiant_win INTEGER, gold10 INTEGER, gold20 INTEGER, gold30 INTEGER)")
            values = [
                ("2016-01-01", 0, None, -999, None),
                ("2016-02-01", 0, None, 1000, None),
                ("2026-01-01", 1, None, -3000, None),
                ("2026-02-01", 1, None, 5000, None),
                ("2026-03-01", 1, 40, 0, None),
                ("2026-04-01", 0, None, None, None),
            ]
            db.executemany("INSERT INTO matches VALUES(?,?,?,?,?)", values)
            result = {(y,m,b):(n,wins) for y,m,b,n,wins in db.execute(SQL)}
        self.assertEqual(result[0,20,"all"], (4,2))
        self.assertEqual(result[2016,20,"all"], (2,1))
        self.assertEqual(result[0,20,"under1k"], (1,1))
        self.assertEqual(result[0,20,"1to3k"], (1,0))
        self.assertEqual(result[0,20,"3to5k"], (1,0))
        self.assertEqual(result[0,20,"5kplus"], (1,1))
        self.assertNotIn((0,30,"all"), result)
