import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analysis"))
from character_trends import CharacterYear, combine_years, popularity_ranking, read_counts, render


class CharacterTrendTests(unittest.TestCase):
    def setUp(self):
        self.years = read_counts(ROOT / "docs/data/character-rates.csv")

    def test_counts_and_rate_denominators(self):
        self.assertEqual(sorted(self.years), list(range(2016, 2027)))
        for year, rows in self.years.items():
            games, = {r.games for r in rows.values()}
            self.assertEqual(sum(r.picks for r in rows.values()), games * 10, year)
            self.assertEqual(sum(r.wins for r in rows.values()), games * 5, year)
        for year, counts in [(2024, (26651, 914, 477)), (2025, (26599, 3014, 1455))]:
            warlock = next(r for r in self.years[year].values() if r.name == "Warlock")
            self.assertEqual((warlock.games, warlock.picks, warlock.wins), counts)
        early = next(r for r in self.years[2016].values() if r.name == "Dawnbreaker")
        self.assertEqual(early.pick_rate, 0)
        self.assertIsNone(early.win_rate)

    def test_all_years_uses_pooled_counts_and_years_have_their_own_ranks(self):
        combined = popularity_ranking(combine_years(self.years))
        self.assertEqual(len(combined), 127)
        _, leader = combined[0]
        self.assertEqual((leader.name, leader.picks, leader.games), ("Rubick", 47833, 189441))
        latest = popularity_ranking(self.years[2026])
        self.assertEqual([(r.name, r.picks) for _, r in latest[:2]], [("Shadow Fiend", 3451), ("Rubick", 3437)])
        self.assertEqual(latest[0][1].through, date(2026, 9, 13))

    def test_zero_picks_and_ties(self):
        day = date(2025, 12, 31)
        rows = {1: CharacterYear("Z", 10, 3, 1, day), 2: CharacterYear("A", 10, 3, 2, day),
                3: CharacterYear("B", 10, 0, 0, day)}
        self.assertEqual([hero for hero, _ in popularity_ranking(rows)], [2, 1])

    def test_published_ranking_renders_from_the_csv(self):
        page = (ROOT / "docs/index.html").read_text(encoding="utf-8")
        self.assertEqual(page, render(page, self.years))
        self.assertIn("Rubick ranked first overall and in 6 of the 11 years.", page)
        self.assertNotIn("Did more popular characters win more often?", page)
        self.assertNotIn('id="replay-check"', page)
        self.assertNotIn("How I checked the missing games", page)
