"""Leaven Run Club settings. Edit here (or override with environment variables)."""
import os

CLUB_NAME = "Leaven Brewing Run Club"
TIMEZONE = "America/New_York"

# Run club meets Fridays 6:30pm. weekday(): Monday=0 ... Friday=4.
RUN_WEEKDAY = 4
RUN_START_HOUR = 18
RUN_START_MINUTE = 30

# Self check-in window (Eastern). Duplicate same-day check-ins are always
# blocked. Set ENFORCE_CHECKIN_WINDOW=1 in the environment (or True here)
# to also block check-ins outside Fridays 4:00-10:00pm ET.
ENFORCE_CHECKIN_WINDOW = os.environ.get("ENFORCE_CHECKIN_WINDOW", "0") == "1"
CHECKIN_WINDOW = (16, 22)  # 4:00pm-10:00pm ET

# --- Strava screenshot leaderboard rules ---
# Miles count only when the activity timestamp read from the screenshot is
# on a run day inside this Eastern window.
STRAVA_ACTIVITY_WINDOW = (16, 22)  # Friday 4:00pm-10:00pm ET
STRAVA_UPLOAD_DEADLINE_HOURS = 72
STRAVA_MIN_MILES = 0.5
STRAVA_MAX_MILES = 20.0
# True: clean screenshots count immediately; unclear ones wait for admin
# approval. False: every screenshot needs admin approval before counting.
STRAVA_AUTO_APPROVE_CLEAN = True

# Secrets: set these in the hosting environment. Fallbacks keep local
# development working but must not be relied on in production.
SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-change-me")
ADMIN_PIN = os.environ.get("ADMIN_PIN", "0710")
