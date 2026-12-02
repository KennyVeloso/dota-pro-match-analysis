import unittest

from analysis.draft import Match, SECONDS_PER_DAY, available_at, forecast


class DraftChronologyTests(unittest.TestCase):
    def test_result_is_delayed_and_cannot_update_same_day_forecasts(self):
        def game(key, start, teams=(1, 2), won=1):
            return Match(key, start, 3600, won, teams, (1, 2, 3, 4, 5), (6, 7, 8, 9, 10))
        first = game(10, 23 * 3600 + 1800)
        release = available_at(first)
        self.assertEqual(release, 3 * SECONDS_PER_DAY)
        rows = [first, game(11, first.start), game(12, release - 1),
                game(13, release, teams=(3, 4))]
        result = list(forecast(rows))
        self.assertEqual([r[1:] for r in result[:3]], [(0.5, 0.5)] * 3)
        # Unseen teams have equal strength; the common learned side intercept
        # and the separately learned hero effect are present after release.
        self.assertGreater(result[-1][1], 0.5)
        self.assertGreater(result[-1][2], result[-1][1])

    def test_focal_outcome_cannot_change_its_own_forecast(self):
        lineup = ((1, 2), (1, 2, 3, 4, 5), (6, 7, 8, 9, 10))
        old = Match(100, 0, 600, 0, *lineup)
        first = Match(101, 4 * SECONDS_PER_DAY, 600, 0, *lineup)
        flipped = Match(101, 4 * SECONDS_PER_DAY, 600, 1, *lineup)
        self.assertEqual(list(forecast([old, first]))[-1][1:],
                         list(forecast([old, flipped]))[-1][1:])
