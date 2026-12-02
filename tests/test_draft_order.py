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
                for match, won in [(1, True), (2, True), (3, False), (4, False), (5, True), (6, True)]:
                    writer.writerow([match, 2, 1800, "2025-02-01 12:30:00", won])
            with (folder / "picks_bans.csv").open("w", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(["match_id", "order", "is_pick", "team", "hero_id"])
                for match, first in [(1, 0), (2, 1), (3, 1), (4, 0), (5, 1), (6, 0)]:
                    writer.writerow([match, 0, False, 1 - first, 99])
                    for i in reversed(range(9 if match == 5 else 10)):
                        writer.writerow([match, i + 3, True, (first + i) % 2, i + 1])
            series = [SimpleNamespace(matches=(m,)) for m in [1, 3, 5]]
            with patch.object(draft_order, "PERIODS", ["2025"]), patch.object(draft_order, "load_series", return_value=series):
                draft_order.write_counts(raw, raw / "output.csv")
            all_games, openers = records(raw / "output.csv")
            def counts(row, *fields):
                return tuple(int(row[key]) for key in fields)
            self.assertEqual(counts(all_games, "candidate_games", "eligible_games", "first_pick_wins", "second_pick_wins"), (6, 5, 3, 2))
            self.assertEqual(counts(openers, "candidate_games", "eligible_games", "first_pick_wins", "second_pick_wins"), (3, 2, 2, 0))
            for combo, expected in {"radiant_first": (2, 3), "radiant_second": (1, 2),
                                    "dire_first": (1, 2), "dire_second": (1, 3)}.items():
                self.assertEqual(counts(all_games, combo + "_wins", combo + "_games"), expected)
            self.assertEqual(all_games["radiant_first_win_pct"], "66.67")
            self.assertEqual(counts(openers, "radiant_first_wins", "dire_first_wins"), (1, 1))

    def test_ambiguous_or_incomplete_picks_are_excluded(self):
        valid = [(i, i % 2, i + 1) for i in range(10)]
        self.assertEqual(draft_order.first_picker(valid[::-1]), 0)
        for replacement in [(-1, 0, 1), (1, 0, 1), (0, 1, 1), (0, 0, 2), (0, 0, 0)]:
            self.assertIsNone(draft_order.first_picker([replacement] + valid[1:]))
        self.assertIsNone(draft_order.first_picker(valid[:-1]))
        self.assertIsNone(draft_order.first_picker(valid + [valid[0]]))
        same_team_starts = [(i, side, i + 1) for i, side in enumerate([0, 0, 1, 1, 0, 1, 0, 1, 0, 1])]
        self.assertIsNone(draft_order.first_picker(same_team_starts))

    def test_side_rates_pool_counts_and_leave_unplayed_groups_empty(self):
        rows = []
        for year, wins, games in [("2024", 9, 10), ("2025", 0, 1)]:
            row = {"year": year}
            for combo in draft_order.OPPONENT:
                row[combo + "_games"] = games if combo in ("radiant_first", "dire_second") else 0
                row[combo + "_wins"] = 0
            row["radiant_first_wins"] = wins
            row["dire_second_wins"] = games - wins
            rows.append(row)
        lines, totals = draft_order.side_table("all", rows, {r["year"]: r["year"] for r in rows})
        self.assertEqual((totals["radiant_first_wins"], totals["radiant_first_games"]), (9, 11))
        self.assertIn('data-matchup="radiant_first" data-wins="9" data-games="11">81.82%', lines[1])
        self.assertIn('data-matchup="dire_first" data-wins="0" data-games="0">—', lines[1])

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
            for combo, opponent in draft_order.OPPONENT.items():
                won, played = int(r[combo + "_wins"]), int(r[combo + "_games"])
                self.assertEqual(played, int(r[opponent + "_games"]))
                self.assertEqual(won + int(r[opponent + "_wins"]), played)
                self.assertEqual(r[combo + "_win_pct"], f"{100*won/played:.2f}" if played else "")
            for order, won in [("first", first), ("second", second)]:
                self.assertEqual(sum(int(r[f"{side}_{order}_wins"]) for side in draft_order.SIDES), won)
                self.assertEqual(sum(int(r[f"{side}_{order}_games"]) for side in draft_order.SIDES), n)
            if r["scope"] == "openers":
                self.assertEqual(int(r["candidate_games"]), annual[r["year"]])
        page = (ROOT / "docs/index.html").read_text(encoding="utf-8")
        self.assertEqual(draft_order.render(page, rows), page)
