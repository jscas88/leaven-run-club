"""Strava screenshot parsing + timestamp validation.

The browser OCRs the screenshot (Tesseract.js) and pre-fills the form;
the server re-checks everything here before miles can count.

Statuses:
  verified - counts on the leaderboard now
  pending  - does not count until an admin approves it
  rejected - can never count (wrong day/time, stale, impossible distance)
"""
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import config

MONTHS = {name: i for i, name in enumerate(
    ["january", "february", "march", "april", "may", "june", "july",
     "august", "september", "october", "november", "december"], start=1)}
MONTHS.update({name[:3]: i for name, i in list(MONTHS.items())})


def parse_screenshot_text(text):
    """Extract activity date, start time and distance from OCR text.

    Handles e.g. "December 25, 2026 at 6:42 PM", "Dec 25, 2026 - 6:42 PM",
    "12/25/2026 6:42 PM", distance "3.11 mi" / "5.02 km".
    """
    t = re.sub(r"\s+", " ", text or "")
    found_date = found_time = miles = None

    m = re.search(
        r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
        r"jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|"
        r"dec(?:ember)?)\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})", t, re.I)
    if m:
        found_date = (int(m.group(3)), MONTHS[m.group(1).lower().rstrip(".")],
                      int(m.group(2)))
    else:
        m = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", t)
        if m:
            found_date = (int(m.group(3)), int(m.group(1)), int(m.group(2)))

    m = re.search(r"\b(\d{1,2}):(\d{2})\s*([ap])\.?m\.?\b", t, re.I)
    if m:
        hour = int(m.group(1)) % 12 + (12 if m.group(3).lower() == "p" else 0)
        found_time = (hour, int(m.group(2)))

    m = re.search(r"(\d+(?:\.\d+)?)\s*(mi|miles?|km|kilometers?)\b", t, re.I)
    if m:
        miles = float(m.group(1))
        if m.group(2).lower().startswith("k"):
            miles *= 0.621371
        miles = round(miles, 2)

    return {"date": found_date, "time": found_time, "miles": miles}


def validate_submission(activity_date, activity_time, miles, ocr_text, now=None):
    """activity_date: date, activity_time: (hour, minute) ET, miles: float.

    Returns (status, reasons list).
    """
    reasons, hard, soft = [], False, False

    def fail(msg, is_hard):
        nonlocal hard, soft
        reasons.append(msg)
        hard = hard or is_hard
        soft = soft or not is_hard

    if activity_date is None:
        fail("No activity date could be read from the screenshot.", False)
    if activity_time is None:
        fail("No activity start time could be read from the screenshot.", False)
    if miles is None:
        fail("No distance could be read from the screenshot.", False)
    if reasons:
        return "pending", reasons

    if activity_date.weekday() != config.RUN_WEEKDAY:
        fail("Activity date is not a run-club day (Friday).", True)

    start, end = config.STRAVA_ACTIVITY_WINDOW
    minutes = activity_time[0] * 60 + activity_time[1]
    if minutes < start * 60 or minutes > end * 60:
        fail(f"Activity start time is outside the {start}:00-{end}:00 ET "
             "run window.", True)

    if miles < config.STRAVA_MIN_MILES or miles > config.STRAVA_MAX_MILES:
        fail(f"Distance {miles} mi is outside the "
             f"{config.STRAVA_MIN_MILES}-{config.STRAVA_MAX_MILES} mi "
             "club range.", True)

    tz = ZoneInfo(config.TIMEZONE)
    now = now or datetime.now(tz)
    activity_dt = datetime(activity_date.year, activity_date.month,
                           activity_date.day, activity_time[0],
                           activity_time[1], tzinfo=tz)
    age = now - activity_dt
    if age < timedelta(minutes=-15):
        fail("Activity timestamp is in the future.", True)
    if age > timedelta(hours=config.STRAVA_UPLOAD_DEADLINE_HOURS):
        fail(f"Screenshot uploaded more than "
             f"{config.STRAVA_UPLOAD_DEADLINE_HOURS}h after the run.", True)

    # The OCR text itself must corroborate the claimed date/time/distance.
    # Edited fields that the screenshot doesn't show go to admin review.
    parsed = parse_screenshot_text(ocr_text)
    if not parsed["date"] or not parsed["time"]:
        fail("Screenshot text is missing a clear date/time - "
             "needs admin review.", False)
    elif (parsed["date"] != (activity_date.year, activity_date.month,
                             activity_date.day)
          or parsed["time"][0] != activity_time[0]
          or abs(parsed["time"][1] - activity_time[1]) > 1):
        fail("Entered date/time does not match the screenshot text - "
             "needs admin review.", False)
    if parsed["miles"] is not None and abs(parsed["miles"] - miles) > 0.05:
        fail("Entered distance does not match the screenshot text - "
             "needs admin review.", False)

    if hard:
        return "rejected", reasons
    if soft or not config.STRAVA_AUTO_APPROVE_CLEAN:
        return "pending", reasons or ["Awaiting admin approval."]
    return "verified", ["Timestamp and distance verified against the screenshot."]
