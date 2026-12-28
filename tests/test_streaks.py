"""Run: python -m unittest discover tests"""
import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from streaks import calculate_streak

SKIP = {date(2026, 12, 25), date(2027, 1, 1)}  # Christmas, New Year's Day
LIVE = date(2026, 12, 4)


class TestStreaks(unittest.TestCase):
    def test_not_live_yet_counts_nothing(self):
        attended = {date(2026, 12, 11), date(2026, 12, 18)}
        self.assertEqual(calculate_streak(attended, SKIP, None), 0)

    def test_pre_launch_attendance_ignored(self):
        attended = {date(2026, 11, 27), date(2026, 12, 4), date(2026, 12, 11)}
        self.assertEqual(
            calculate_streak(attended, SKIP, date(2026, 12, 11)), 1)

    def test_holiday_skips_do_not_break_streak(self):
        # Dec 18 -> (skip Dec 25, Jan 1) -> Jan 8 is still consecutive.
        attended = {date(2026, 12, 11), date(2026, 12, 18), date(2027, 1, 8)}
        self.assertEqual(calculate_streak(attended, SKIP, LIVE), 3)

    def test_missed_club_friday_breaks_streak(self):
        attended = {date(2026, 12, 11), date(2027, 1, 8)}  # missed Dec 18
        self.assertEqual(calculate_streak(attended, SKIP, LIVE), 1)

    def test_run_on_skip_date_still_counts(self):
        attended = {date(2026, 12, 18), date(2026, 12, 25), date(2027, 1, 8)}
        self.assertEqual(calculate_streak(attended, SKIP, LIVE), 3)

    def test_plain_consecutive_fridays(self):
        attended = {date(2026, 12, 4), date(2026, 12, 11), date(2026, 12, 18)}
        self.assertEqual(calculate_streak(attended, SKIP, LIVE), 3)


if __name__ == "__main__":
    unittest.main()
