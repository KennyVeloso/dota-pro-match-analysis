import sys
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analysis"))
from annual_trends import SLOTS, THRESHOLD
from international import replay_depth
from render_international import read_rows, render, replay_evidence

DOCS = ROOT / "docs"


class InternationalTests(unittest.TestCase):
    def test_unique_games_roll_up_to_every_held_edition(self):
        editions = read_rows(DOCS / "data/international-editions.csv")
        games = read_rows(DOCS / "data/international-games.csv")
        ids = {r["match_id"] for r in games}
        self.assertEqual(len(ids), len(games))
        self.assertTrue({"3368387319", "4982304736", "6225656878", "6831863605"}.isdisjoint(ids))
        self.assertTrue({"2558332885", "4066995932", "7930252755"}.issubset(ids))
        played, checked, wins = Counter(), Counter(), Counter()
        for r in games:
            y = r["year"]
            played[y] += 1
            if not r["winner_deficit"]:
                self.assertEqual((r["comeback"], r["gold_source"]), ("", "Incomplete graph"))
                continue
            checked[y] += 1
            comeback = int(r["winner_deficit"]) > THRESHOLD
            self.assertEqual(r["comeback"], str(int(comeback)))
            wins[y] += comeback
        self.assertEqual([int(r["year"]) for r in editions], list(range(2016, 2027)))
        for r in editions:
            y = r["year"]
            if y == "2020":
                self.assertEqual(r["held"], "0")
                self.assertEqual((r["played"], r["comebacks"], r["prize_usd"]), ("", "", ""))
                continue
            self.assertEqual((int(r["played"]), int(r["checked"]), int(r["comebacks"])),
                             (played[y], checked[y], wins[y]))
            self.assertGreater(int(r["prize_usd"]), 0)
        self.assertEqual((sum(played.values()), sum(checked.values()), sum(wins.values())), (1726, 1706, 10))

    def test_official_result_resolves_a_replay_with_no_winning_side(self):
        game = {"match_id": 42, "leagueid": 17, "game_mode": 2, "duration": 61,
                "radiant_win": None, "radiant_team_id": 5, "dire_team_id": 9,
                "radiant_gold_adv": [0, -24000],
                "players": [{"player_slot": s, "times": [0,60], "gold_t": [0,24000 if s == 128 else 0]}
                            for s in sorted(SLOTS)]}
        with patch("international.cached_json", return_value=game):
            self.assertEqual(replay_depth(None, 42, 17, 5)[:2], (True, 24000))
            self.assertEqual(replay_depth(None, 42, 17, 9)[:2], (False, 0))

    def test_replay_evidence_tracks_coverage_and_new_comebacks_separately(self):
        games = [
            {"gold_source": "Kaggle v257", "comeback": "1"},
            {"gold_source": "Incomplete graph", "comeback": ""},
            {"gold_source": "OpenDota", "year": "2024", "match_id": "10", "winner_deficit": "0", "comeback": "0"},
            {"gold_source": "OpenDota", "year": "2017", "match_id": "11", "winner_deficit": "22000", "comeback": "1"},
        ]
        editions = {"2024": {"league_id": "16935"}, "2017": {"league_id": "5401"}}
        evidence = replay_evidence(games, editions, played=4, checked=3, confirmed=2)
        summary = " ".join(evidence["replay-summary"])
        self.assertIn("25.0% to 75.0%", summary)
        self.assertIn("1 of the 2 confirmed comebacks", summary)
        self.assertIn("22,000 gold in 2017", evidence["replay-example"][0])
        self.assertEqual(len(evidence["replay-rows"]), 2)
        self.assertIn("/matches/11/graphs", evidence["replay-rows"][0])
        self.assertIn("/leagues/5401/matches", evidence["replay-rows"][0])
        self.assertIn("/matches/10/graphs", evidence["replay-rows"][1])
        self.assertIn("league_id=16935", evidence["replay-rows"][1])

    def test_published_html_renders_from_the_csvs(self):
        editions = read_rows(DOCS / "data/international-editions.csv")
        games = read_rows(DOCS / "data/international-games.csv")
        page = (DOCS / "index.html").read_text(encoding="utf-8")
        self.assertEqual(page, render(page, editions, games))
        for row in games:
            if row["comeback"] == "1":
                self.assertIn(f'https://www.opendota.com/matches/{row["match_id"]}/graphs', page)
        for removed in ("scheduling", "match-trends", "sponsorship", "method", "draft"):
            self.assertNotIn(f'id="{removed}"', page)
