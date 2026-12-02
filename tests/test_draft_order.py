import csv
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analysis"))
import draft_order
from draft import records


class DraftOrderTests(unittest.TestCase):
    def test_actual_picks_on_either_side_are_matched_to_the_winner_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)
            folder = raw / "2025"
            folder.mkdir()
            with (folder / "main_metadata.csv").open("w", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(["match_id", "game_mode", "duration", "start_date_time", "radiant_win"])
                for match, won in [(1, True), (2, True), (3, False), (4, False), (5, True)]:
                    writer.writerow([match, 2, 1800, "2025-02-01 12:30:00", won])
            with (folder / "picks_bans.csv").open("w", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(["match_id", "order", "is_pick", "team", "hero_id"])
                for match, first in [(1, 0), (2, 1), (3, 1), (4, 0), (5, 1)]:
                    writer.writerow([match, 0, False, 1 - first, 99])
                    for i in reversed(range(9 if match == 5 else 10)):
                        writer.writerow([match, i + 3, True, (first + i) % 2, i + 1])
            series = [SimpleNamespace(matches=(m,)) for m in [1, 3, 5]]
            with patch.object(draft_order, "PERIODS", ["2025"]), patch.object(draft_order, "load_series", return_value=series):
                groups, _ = draft_order.count_drafts(raw)
            self.assertEqual(groups[2025, "all"], dict(candidate_games=5, first_pick_wins=2, second_pick_wins=2))
            self.assertEqual(groups[2025, "openers"], dict(candidate_games=3, first_pick_wins=2))

    def test_ambiguous_or_incomplete_picks_are_excluded(self):
        valid = [(i, i % 2, i + 1) for i in range(10)]
        self.assertEqual(draft_order.first_picker(valid[::-1]), 0)
        for replacement in [(-1, 0, 1), (1, 0, 1), (0, 1, 1), (0, 0, 2), (0, 0, 0)]:
            self.assertIsNone(draft_order.first_picker([replacement] + valid[1:]))
        self.assertIsNone(draft_order.first_picker(valid[:-1]))
        self.assertIsNone(draft_order.first_picker(valid + [valid[0]]))
        same_team_starts = [(i, side, i + 1) for i, side in enumerate([0, 0, 1, 1, 0, 1, 0, 1, 0, 1])]
        self.assertIsNone(draft_order.first_picker(same_team_starts))

    def test_export_and_page_agree_with_existing_annual_opening_games(self):
        data = ROOT / "docs/data"
        rows = list(records(data / "draft-order.csv"))
        annual = {r["year"]: int(r["series_openers"]) for r in records(data / "annual-trends.csv")}
        self.assertEqual({(r["year"], r["scope"]) for r in rows}, {(y, s) for y in annual for s in draft_order.SCOPES})
        for r in rows:
            n = int(r["eligible_games"])
            first, second = int(r["first_pick_wins"]), int(r["second_pick_wins"])
            self.assertEqual(first + second, n)
            self.assertLessEqual(n, int(r["candidate_games"]))
            for wins, col in [(first, "first_pick_win_pct"), (second, "second_pick_win_pct")]:
                self.assertEqual(r[col], f"{100*wins/n:.2f}")
            if r["scope"] == "openers":
                self.assertEqual(int(r["candidate_games"]), annual[r["year"]])
        page = (ROOT / "docs/index.html").read_text(encoding="utf-8")
        self.assertEqual(draft_order.render(page, rows), page)
