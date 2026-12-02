import unittest

from analysis.clock_audit import SLOTS, player_record, summarize


class ClockAuditTests(unittest.TestCase):
    def test_late_or_irregular_samples_use_elapsed_time(self):
        # This replay began a minute late and lacks a 30:00 observation.
        roster = {slot: player_record("[60,600,1200,1801]",
                                      "[0,30,50,99]" if slot < 128 else "[0,10,11,99]")
                  for slot in SLOTS}
        row = summarize(95, roster, False)
        self.assertEqual(row["clock_status"], "irregular")
        self.assertEqual((row["minute20"], row["gold20"]), (3, 195))
        self.assertIsNone(row["minute30"])

    def test_conflicting_clocks_do_not_create_a_snapshot(self):
        roster = {slot: player_record("[0,600,1200]", "[0,100,200]") for slot in SLOTS}
        roster[2] = player_record("[0,660,1260]", "[0,100,200]")
        row = summarize(96, roster, False)
        self.assertIsNone(row["minute20"])
        self.assertEqual(row["clock_status"], "missing_or_disagreeing_clocks")
