"""Run: python -m unittest discover tests"""
import os
import sys
import unittest
from datetime import date, datetime
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from strava_validation import parse_screenshot_text, validate_submission

TZ = ZoneInfo("America/New_York")
# Friday Dec 25, 2026, run 6:42pm ET, uploaded same evening.
FRIDAY = date(2026, 12, 25)
NOW = datetime(2026, 12, 25, 20, 0, tzinfo=TZ)
GOOD = "Evening Run December 25, 2026 at 6:42 PM Riverview, Florida 3.11 mi"


class TestParse(unittest.TestCase):
    def test_parses_strava_text(self):
        p = parse_screenshot_text(GOOD)
        self.assertEqual(p["date"], (2026, 12, 25))
        self.assertEqual(p["time"], (18, 42))
        self.assertEqual(p["miles"], 3.11)

    def test_km_converts(self):
        self.assertEqual(parse_screenshot_text("5.02 km")["miles"], 3.12)


class TestValidate(unittest.TestCase):
    def test_clean_friday_evening_verifies(self):
        status, _ = validate_submission(FRIDAY, (18, 42), 3.11, GOOD, NOW)
        self.assertEqual(status, "verified")

    def test_saturday_rejected(self):
        status, _ = validate_submission(
            date(2026, 12, 26), (18, 42), 3.11,
            "December 26, 2026 at 6:42 PM 3.11 mi",
            datetime(2026, 12, 26, 20, 0, tzinfo=TZ))
        self.assertEqual(status, "rejected")

    def test_friday_morning_rejected(self):
        status, _ = validate_submission(
            FRIDAY, (7, 0), 3.11, "December 25, 2026 at 7:00 AM 3.11 mi", NOW)
        self.assertEqual(status, "rejected")

    def test_edited_date_goes_to_review(self):
        # Screenshot says Saturday; runner claims Friday.
        status, _ = validate_submission(
            FRIDAY, (18, 42), 3.11,
            "December 26, 2026 at 6:42 PM 3.11 mi", NOW)
        self.assertEqual(status, "pending")

    def test_stale_upload_rejected(self):
        status, _ = validate_submission(
            FRIDAY, (18, 42), 3.11, GOOD,
            datetime(2026, 12, 30, 20, 0, tzinfo=TZ))
        self.assertEqual(status, "rejected")

    def test_missing_timestamp_pending(self):
        status, _ = validate_submission(None, None, 3.11, "3.11 mi", NOW)
        self.assertEqual(status, "pending")


if __name__ == "__main__":
    unittest.main()
