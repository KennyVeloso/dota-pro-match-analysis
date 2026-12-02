import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analysis"))
from character_trends import read_counts, render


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

    def test_published_comparison_renders_from_the_csv(self):
        page = (ROOT / "docs/index.html").read_text(encoding="utf-8")
        self.assertEqual(page, render(page, self.years))
        self.assertIn("6 of 10 characters picked in both years had a lower win rate in 2025.", page)
        self.assertNotIn('id="replay-check"', page)
        self.assertNotIn("How I checked the missing games", page)
