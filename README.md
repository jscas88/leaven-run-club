# Leaven Brewing Run Club

Flask web app for the Friday 6:30pm Leaven Brewing Run Club (Riverview, FL):
runner registration + waiver, check-in, streaks, rewards, admin verification,
Google Sheets storage, personal trackers, and a **verified Strava-screenshot
miles leaderboard**.

See `PROJECT_CHARTER.md` for the original project scope.

## Run it in Visual Studio / VS Code

1. Clone this repo and open the folder.
2. Create a venv and install deps:
   `python -m venv .venv`, activate it, `pip install -r requirements.txt`
3. Press **F5** (launch config included) or run `python app.py`.
4. Open http://localhost:5000

**No Google setup needed locally.** Without `GOOGLE_CREDS_JSON` set, storage
falls back to `instance/local_store.json` (git-ignored), so registration,
check-in, Strava submissions and the leaderboard all work on your machine.
In production, set `GOOGLE_CREDS_JSON` (service-account JSON) and data lives
in the Google Sheet (`Runners`, `Attendance`, `StravaSubmissions` tabs; the
Strava tab is created automatically with headers if missing).

Visual Studio 2022: File → Open → Folder, then run `python app.py` from the
integrated terminal (this is a Python folder project, not a .sln).

## Strava screenshot leaderboard

Runners upload a screenshot of their Strava activity on `/leaderboard`.
The browser OCRs it (Tesseract.js) and pre-fills activity date, start time
and distance; the server re-checks everything in `strava_validation.py`.

Miles count (`verified`) only when **all** of these hold:

- Activity date is a **Friday** (run-club day)
- Activity start time is **4:00–10:00pm ET**
- Uploaded within **72 hours** of the run, timestamp not in the future
- Distance within **0.5–20 miles** (km screenshots auto-convert)
- The screenshot text corroborates the submitted date/time/distance —
  edited fields that the screenshot doesn't show do **not** auto-count
- That exact screenshot hasn't been submitted before, by anyone
  (SHA-256 hash check)

Unclear submissions go to **Admin → Strava** as `pending` (with the
screenshot visible to the admin only) and count only if approved.
Wrong day/time, stale or impossible submissions are `rejected`.
Leaderboard tabs: This Friday / This month / All time, first name +
last initial, verified miles only.

Rules live in `config.py`. Set `STRAVA_AUTO_APPROVE_CLEAN = False` there if
every screenshot should need admin approval. Honest limit: screenshots can
be faked by a determined person; the timestamp window + OCR corroboration +
duplicate check + review queue stop casual cheating and honest mistakes.
Real Strava API sync (per-runner OAuth) is the upgrade path.

> Screenshot files are stored in `instance/uploads/`. On hosts with
> ephemeral disks (e.g. Heroku dynos) they won't survive restarts — the
> submission record and verdict in Google Sheets will. Move uploads to
> object storage (S3 etc.) if you need the images kept long-term.

## Other merged behavior

- **Duplicate check-ins blocked**: one check-in per runner per day.
- **Check-in window**: set `ENFORCE_CHECKIN_WINDOW=1` to limit check-in to
  Fridays 4:00–10:00pm ET (off by default so table/demo check-ins work).
- **Streaks are weekly**: consecutive Fridays, each date counted once.
- **Personal tracker**: `/tracker/<runner_id>` — verified runs, streak,
  13-Friday heat map, rewards, verified Strava miles.
- **Secrets from environment**: `SECRET_KEY`, `ADMIN_PIN`,
  `GOOGLE_CREDS_JSON`, `GOOGLE_SHEET_ID`, `PORT`. Set real values in
  production; the fallbacks in `config.py` are for local dev only.
- Tests: `python -m unittest discover tests`

## Deploy

`Procfile` runs gunicorn (`web: gunicorn app:app`). Set the environment
variables above on the host.
