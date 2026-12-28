import hashlib
import os
import uuid

from flask import (Flask, abort, flash, render_template, redirect, jsonify,
                   send_from_directory, session, url_for, request)
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import config
from google_sheets import get_sheet, append_row, get_all_rows
from forms import AddRunnerForm
from strava_validation import validate_submission
from streaks import calculate_streak as _streak_for_dates

app = Flask(__name__)
app.config['SECRET_KEY'] = config.SECRET_KEY
app.config['MAX_CONTENT_LENGTH'] = 12 * 1024 * 1024  # screenshot uploads

UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "instance", "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)


# -----------------------------
# ADMIN PIN SYSTEM
# -----------------------------
ADMIN_PIN = config.ADMIN_PIN

def is_admin():
    return session.get("admin_logged_in", False)


# -----------------------------
# NEXT RUN CALCULATION (Friday 6:30 PM)
# -----------------------------
def get_next_run():
    now = datetime.now(ZoneInfo("America/New_York"))
    days_ahead = (4 - now.weekday()) % 7
    next_run = now + timedelta(days=days_ahead)
    next_run = next_run.replace(hour=18, minute=30, second=0, microsecond=0)

    if next_run < now:
        next_run += timedelta(days=7)

    # Skip no-meetup Fridays (e.g. Christmas, New Year's Day).
    while next_run.date() in config.NO_MEETUP_DATES:
        next_run += timedelta(days=7)

    return next_run


# -----------------------------
# 4-WEEK CALENDAR GENERATOR
# -----------------------------
def get_four_week_calendar(start_date=None):
    if not start_date:
        start_date = date.today()

    start_of_week = start_date - timedelta(days=start_date.weekday() + 1 if start_date.weekday() < 6 else 0)
    days = [start_of_week + timedelta(days=i) for i in range(28)]
    weeks = [days[i:i+7] for i in range(0, 28, 7)]
    return weeks


# -----------------------------
# GOOGLE SHEETS HELPERS
# -----------------------------
RUNNERS_WS = "Runners"
ATTENDANCE_WS = "Attendance"
STRAVA_WS = "StravaSubmissions"

def get_runners():
    rows = get_all_rows(RUNNERS_WS)
    if not rows:
        return []

    headers = rows[0]
    data = rows[1:]

    runners = []
    for row in data:
        if not row or not str(row[0]).strip().isdigit():
            continue
        if len(row) < len(headers):
            row += [""] * (len(headers) - len(row))

        runners.append({
            "id": int(row[0]),
            "name": row[1],
            "phone": row[2],
            "referral": row[3],
            "avatar": row[4],
            "shoe": row[5],
            "waiver_signed": row[6]
        })
    return runners


def get_attendance():
    rows = get_all_rows(ATTENDANCE_WS)
    if not rows:
        return []

    headers = rows[0]
    data = rows[1:]

    attendance = []
    for row in data:
        if not row or not str(row[0]).strip().isdigit():
            continue
        if len(row) < len(headers):
            row += [""] * (len(headers) - len(row))

        attendance.append({
            "id": int(row[0]),
            "date": row[1],
            "verified": row[2],
            "reward_date": row[3] if len(row) > 3 else ""
        })
    return attendance


def add_attendance(runner_id):
    today = date.today().strftime("%Y-%m-%d")
    append_row(ATTENDANCE_WS, [runner_id, today, "No"])


# -----------------------------
# Detect duplicates
# -----------------------------
def find_duplicate_runners():
    runners = get_runners()
    id_map = {}

    for r in runners:
        if r["name"] not in id_map:
            id_map[r["name"]] = []
        id_map[r["name"]].append(r)

    duplicates = {name: items for name, items in id_map.items() if len(items) > 1}
    return duplicates


# -----------------------------
# WEEKLY ATTENDANCE (SAFE)
# -----------------------------
def get_weekly_attendance():
    attendance = get_attendance()
    if not attendance:
        return {}

    parsed = []
    for a in attendance:
        try:
            d = datetime.strptime(a["date"], "%Y-%m-%d").date()
            parsed.append({"id": a["id"], "date": d, "verified": a["verified"]})
        except:
            continue

    weekly = {}
    for a in parsed:
        week_start = a["date"] - timedelta(days=a["date"].weekday())
        week_key = week_start.strftime("%Y-%m-%d")

        if week_key not in weekly:
            weekly[week_key] = {
                "week_start": week_start,
                "runs": 0,
                "verified_runs": 0,
                "pending_runs": 0,
                "runners": set()
            }

        weekly[week_key]["runs"] += 1
        weekly[week_key]["runners"].add(a["id"])

        if a["verified"].lower() == "yes":
            weekly[week_key]["verified_runs"] += 1
        else:
            weekly[week_key]["pending_runs"] += 1

    return weekly


# -----------------------------
# HOME PAGE
# -----------------------------
@app.route("/")
def index():
    next_run = get_next_run()
    weeks = get_four_week_calendar()
    fridays = [d for week in weeks for d in week if d.weekday() == 4]
    next_run_ts = int(next_run.timestamp() * 1000)

    runners = get_runners()
    attendance = get_attendance()

    # Add streaks
    for r in runners:
        r["streak"] = calculate_streak(r["id"], attendance)

    # Leaderboard
    streak_leaderboard = sorted(
        [r for r in runners if r["streak"] > 0],
        key=lambda x: x["streak"],
        reverse=True
    )[:5]

    return render_template(
        "index.html",
        next_run=next_run,
        next_run_ts=next_run_ts,
        weeks=weeks,
        fridays=fridays,
        streak_leaderboard=streak_leaderboard,
        miles_leaderboard=strava_leaderboard("week")[:5]
    )


# -----------------------------
# CHECK-IN PAGE
# -----------------------------
@app.route("/checking", methods=["GET"])
def checking():
    runners = get_runners()
    attendance = get_attendance()

    today = date.today().strftime("%Y-%m-%d")
    checked_in_today = {a["id"] for a in attendance if a["date"] == today}

    for r in runners:
        r["checked_in_today"] = r["id"] in checked_in_today

    return render_template("checking.html", runners=runners)


# -----------------------------
# CHECK-IN ENDPOINT
# -----------------------------
@app.route("/checkin_runner/<int:runner_id>", methods=["POST"])
def checkin_runner(runner_id):
    today = date.today().strftime("%Y-%m-%d")
    already = any(a["id"] == runner_id and a["date"] == today
                  for a in get_attendance())
    if already:
        flash("Already checked in today - one check-in per runner per day.")
        return redirect(url_for("checking"))

    if config.ENFORCE_CHECKIN_WINDOW:
        now = datetime.now(ZoneInfo(config.TIMEZONE))
        start, end = config.CHECKIN_WINDOW
        if now.weekday() != config.RUN_WEEKDAY or not (start <= now.hour < end):
            flash("Check-in is open Fridays 4:00-10:00pm ET.")
            return redirect(url_for("checking"))

    add_attendance(runner_id)
    return redirect(url_for("rewards"))


# -----------------------------
# ADMIN LOGIN
# -----------------------------
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        pin = request.form.get("pin")
        if pin == ADMIN_PIN:
            session["admin_logged_in"] = True
            return redirect(url_for("admin_verify"))
        else:
            return render_template("admin_login.html", error="Incorrect PIN")

    return render_template("admin_login.html")


@app.route("/admin/logout")
def admin_logout():
    session.pop("admin_logged_in", None)
    return redirect(url_for("admin_login"))


# -----------------------------
# ADMIN VERIFY PAGE (ID-BASED)
# -----------------------------
@app.route("/admin/verify", methods=["GET", "POST"])
def admin_verify():
    if not is_admin():
        return redirect(url_for("admin_login"))

    today_str = date.today().strftime("%Y-%m-%d")

    runners = get_runners()
    attendance = get_attendance()

    pending = []
    for idx, a in enumerate(attendance, start=2):  # row index in sheet (header is row 1)
        row_date = a["date"]
        verified = a["verified"].strip().lower() == "yes"

        if row_date == today_str and not verified:
            # look up runner name by id
            name = next((r["name"] for r in runners if r["id"] == a["id"]), "Unknown")

            pending.append({
                "sheet_row": idx,
                "runner_id": a["id"],
                "name": name,
                "date": row_date
            })

    if request.method == "POST":
        sheet_row = int(request.form.get("sheet_row"))

        sheet = get_sheet(ATTENDANCE_WS)
        # col 3 = verified, col 4 = reward_date
        sheet.update_cell(sheet_row, 3, "Yes")
        sheet.update_cell(sheet_row, 4, today_str)

        return redirect(url_for("admin_verify"))

    return render_template("admin_verify.html", pending=pending)



# -----------------------------
# ADMIN CLEAR ALL PENDING
# -----------------------------
@app.route("/admin/clear_pending", methods=["POST"])
def clear_pending():
    if not is_admin():
        return redirect(url_for("admin_login"))

    sheet = get_sheet(ATTENDANCE_WS)
    rows = sheet.get_all_values()

    if not rows or len(rows) == 1:
        return redirect(url_for("admin_verify"))

    today = date.today().strftime("%Y-%m-%d")

    new_rows = [rows[0]]

    for row in rows[1:]:
        runner_id, row_date, verified = row[0], row[1], row[2]
        if row_date != today or verified == "Yes":
            new_rows.append(row)

    sheet.clear()
    sheet.update("A1", new_rows)

    return redirect(url_for("admin_verify"))


# -----------------------------
# ADMIN DASHBOARD
# -----------------------------
@app.route("/admin/dashboard")
def admin_dashboard():
    if not is_admin():
        return redirect(url_for("admin_login"))

    weekly = get_weekly_attendance()

    runners = get_runners()
    attendance = get_attendance()

    for r in runners:
        total_runs = sum(
            1 for a in attendance
            if a["id"] == r["id"] and a["verified"] == "Yes"
        )
        r["total_runs"] = total_runs

        earned, next_reward = get_runner_rewards(total_runs)
        r["earned_rewards"] = earned
        r["next_reward"] = next_reward

    sorted_weeks = dict(sorted(
        weekly.items(),
        key=lambda x: x[1]["week_start"],
        reverse=True
    ))

    return render_template("admin_dashboard.html", weekly=sorted_weeks, runners=runners)


# -----------------------------
# DELETE RUNNERS
# -----------------------------
@app.route("/admin/delete_runners", methods=["POST"])
def delete_runners():
    if not is_admin():
        return redirect(url_for("admin_login"))

    to_delete = request.form.getlist("delete_ids")

    sheet = get_sheet(RUNNERS_WS)
    rows = sheet.get_all_values()

    new_rows = [rows[0]]

    for idx, row in enumerate(rows[1:], start=2):
        row_id = str(idx)
        if row_id not in to_delete:
            new_rows.append(row)

    sheet.clear()
    sheet.update("A1", new_rows)

    return redirect(url_for("admin_verify"))


# -----------------------------
# Reward Tier Table
# -----------------------------
REWARD_TIERS = [
    (2, "🍺 Beer"),
    (4, "🍺 Beer"),
    (10, "👕 T-Shirt"),
    (11, "🍺 Beer"),
    (13, "🍺 Beer"),
    (15, "📎 Stickers"),
    (18, "🍺 Beer Flight"),
    (20, "🍺 Beer"),
    (23, "🍺 Beer"),
    (24, "🧲 Magnet"),
    (26, "🥨 Nachos")
]


# -----------------------------
# Streak Calculator
# -----------------------------
def calculate_streak(runner_id, attendance):
    # Consecutive club Fridays, skipping no-meetup dates. Counting
    # starts at config.STREAK_START_DATE (None until the club is live,
    # so streaks are 0 before launch). See streaks.py.
    dates = {
        datetime.strptime(a["date"], "%Y-%m-%d").date()
        for a in attendance
        if a["id"] == runner_id and a["verified"].strip().lower() == "yes"
    }
    return _streak_for_dates(dates, config.NO_MEETUP_DATES,
                             config.STREAK_START_DATE)


# -----------------------------
# Reward Engine
# -----------------------------
def get_runner_rewards(total_runs):
    earned = []
    next_reward = None

    for runs_required, reward_name in REWARD_TIERS:
        if total_runs >= runs_required:
            earned.append(reward_name)
        elif next_reward is None:
            next_reward = {
                "runs_required": runs_required,
                "name": reward_name,
                "remaining": runs_required - total_runs,
                "progress": int((total_runs / runs_required) * 100)
            }

    if next_reward is None:
        next_reward = {
            "runs_required": None,
            "name": "All rewards earned!",
            "remaining": 0,
            "progress": 100
        }

    return earned, next_reward


# -----------------------------
# ADD RUNNER PAGE
# -----------------------------
@app.route("/runners", methods=["GET", "POST"])
def runners_page():
    form = AddRunnerForm()
    runners = get_runners()

    if form.validate_on_submit():
        rows = get_all_rows(RUNNERS_WS)
        new_id = len(rows)

        append_row(RUNNERS_WS, [
            new_id,
            form.name.data,
            form.phone.data,
            form.referral.data,
            form.avatar.data,
            form.shoe.data,
            form.waiver_signed.data
        ])

        session["new_runner_added"] = True
        return redirect(url_for("checking"))

    return render_template("runners.html", form=form, runners=runners)


# -----------------------------
# REWARDS PAGE
# -----------------------------
@app.route("/rewards")
def rewards():
    runners = get_runners()
    attendance = get_attendance()

    for r in runners:
        total_runs = sum(
            1 for a in attendance
            if a["id"] == r["id"] and a["verified"] == "Yes"
        )
        r["total_runs"] = total_runs

        r["streak"] = calculate_streak(r["id"], attendance)

        earned, next_reward = get_runner_rewards(total_runs)
        r["earned_rewards"] = earned
        r["next_reward"] = next_reward

    return render_template("rewards.html", runners=runners)


# -----------------------------
# CLEAR TOAST FLAG
# -----------------------------
@app.route("/clear_new_runner_flag", methods=["POST"])
def clear_new_runner_flag():
    session.pop("new_runner_added", None)
    return jsonify({"cleared": True})


# -----------------------------
# STRAVA SCREENSHOT LEADERBOARD
# -----------------------------
def get_submissions():
    rows = get_all_rows(STRAVA_WS)
    if not rows:
        return []
    submissions = []
    for idx, row in enumerate(rows[1:], start=2):  # sheet row (header = 1)
        if not row or not row[0]:
            continue
        row = row + [""] * (12 - len(row))
        try:
            miles = float(row[5])
        except ValueError:
            miles = 0.0
        submissions.append({
            "sheet_row": idx, "id": row[0],
            "runner_id": int(row[1]) if str(row[1]).isdigit() else row[1],
            "runner_name": row[2], "activity_date": row[3],
            "activity_time": row[4], "miles": miles, "status": row[6],
            "reasons": row[7], "image_hash": row[8], "image_file": row[9],
            "uploaded_at": row[10],
        })
    return submissions


def strava_leaderboard(period="week"):
    today = date.today()
    def in_period(sub):
        try:
            d = datetime.strptime(sub["activity_date"], "%Y-%m-%d").date()
        except ValueError:
            return False
        if period == "all":
            return True
        if period == "month":
            return (d.year, d.month) == (today.year, today.month)
        # week = most recent run day (Friday) on/before today
        friday = today - timedelta(days=(today.weekday() - config.RUN_WEEKDAY) % 7)
        return d == friday

    totals = {}
    for sub in get_submissions():
        if sub["status"] != "verified" or not in_period(sub):
            continue
        parts = sub["runner_name"].split()
        display = parts[0] + (f" {parts[1][0]}." if len(parts) > 1 else "")
        cur = totals.setdefault(sub["runner_id"],
                                {"name": display, "miles": 0.0, "runs": 0})
        cur["miles"] = round(cur["miles"] + sub["miles"], 2)
        cur["runs"] += 1
    return sorted(totals.values(), key=lambda x: x["miles"], reverse=True)


@app.route("/leaderboard")
def leaderboard():
    period = request.args.get("period", "week")
    if period not in ("week", "month", "all"):
        period = "week"
    return render_template("leaderboard.html", period=period,
                           board=strava_leaderboard(period),
                           runners=get_runners())


@app.route("/strava/submit", methods=["POST"])
def strava_submit():
    runner_id = request.form.get("runner_id", type=int)
    runner = next((r for r in get_runners() if r["id"] == runner_id), None)
    image = request.files.get("screenshot")
    if runner is None or image is None or not image.filename:
        flash("Pick your name and attach your Strava screenshot.")
        return redirect(url_for("leaderboard"))

    try:
        activity_date = datetime.strptime(
            request.form.get("activity_date", ""), "%Y-%m-%d").date()
    except ValueError:
        activity_date = None
    try:
        hh, mm = request.form.get("activity_time", "").split(":")
        activity_time = (int(hh), int(mm))
    except ValueError:
        activity_time = None
    try:
        miles = float(request.form.get("miles", ""))
    except ValueError:
        miles = None
    ocr_text = request.form.get("ocr_text", "")

    image_bytes = image.read()
    image_hash = hashlib.sha256(image_bytes).hexdigest()
    if any(s["image_hash"] == image_hash and s["status"] != "rejected"
           for s in get_submissions()):
        flash("That exact screenshot was already submitted.")
        return redirect(url_for("leaderboard"))

    status, reasons = validate_submission(
        activity_date, activity_time, miles, ocr_text)

    ext = os.path.splitext(image.filename)[1].lower()
    if ext not in (".png", ".jpg", ".jpeg", ".webp"):
        ext = ".png"
    image_file = image_hash[:16] + ext
    with open(os.path.join(UPLOAD_DIR, image_file), "wb") as f:
        f.write(image_bytes)

    append_row(STRAVA_WS, [
        uuid.uuid4().hex, runner["id"], runner["name"],
        activity_date.isoformat() if activity_date else "",
        f"{activity_time[0]:02d}:{activity_time[1]:02d}" if activity_time else "",
        miles if miles is not None else "", status, " ".join(reasons),
        image_hash, image_file,
        datetime.now(ZoneInfo(config.TIMEZONE)).isoformat(),
        ocr_text[:500],
    ])

    if status == "verified":
        flash("Verified - your miles are on the leaderboard!")
    elif status == "pending":
        flash("Sent for admin review - miles count once approved. "
              + " ".join(reasons))
    else:
        flash("Not counted: " + " ".join(reasons))
    return redirect(url_for("leaderboard"))


@app.route("/admin/strava")
def admin_strava():
    if not is_admin():
        return redirect(url_for("admin_login"))
    pending = [s for s in get_submissions() if s["status"] == "pending"]
    recent = list(reversed(get_submissions()))[-20:]
    return render_template("admin_strava.html", pending=pending, recent=recent)


@app.route("/admin/strava/review", methods=["POST"])
def admin_strava_review():
    if not is_admin():
        return redirect(url_for("admin_login"))
    sheet_row = request.form.get("sheet_row", type=int)
    approve = request.form.get("approve") == "1"
    sheet = get_sheet(STRAVA_WS)
    sheet.update_cell(sheet_row, 7, "verified" if approve else "rejected")
    sheet.update_cell(sheet_row, 8,
                      "Approved by admin." if approve else "Rejected by admin.")
    return redirect(url_for("admin_strava"))


@app.route("/admin/strava/image/<path:filename>")
def admin_strava_image(filename):
    if not is_admin():
        abort(403)
    return send_from_directory(UPLOAD_DIR, os.path.basename(filename))


# -----------------------------
# PERSONAL TRACKER
# -----------------------------
@app.route("/tracker/<int:runner_id>")
def tracker(runner_id):
    runner = next((r for r in get_runners() if r["id"] == runner_id), None)
    if runner is None:
        abort(404)
    attendance = get_attendance()
    verified_dates = {
        a["date"] for a in attendance
        if a["id"] == runner_id and a["verified"].strip().lower() == "yes"}
    # Heat map: last 13 Fridays
    today = date.today()
    friday = today - timedelta(days=(today.weekday() - config.RUN_WEEKDAY) % 7)
    heatmap = [{"date": (friday - timedelta(weeks=i)).isoformat(),
                "attended": (friday - timedelta(weeks=i)).isoformat()
                in verified_dates,
                "skipped": (friday - timedelta(weeks=i))
                in config.NO_MEETUP_DATES}
               for i in range(12, -1, -1)]
    total_runs = len(verified_dates)
    earned, next_reward = get_runner_rewards(total_runs)
    verified_miles = round(sum(
        s["miles"] for s in get_submissions()
        if s["runner_id"] == runner_id and s["status"] == "verified"), 2)
    return render_template(
        "tracker.html", runner=runner, heatmap=heatmap,
        streak=calculate_streak(runner_id, attendance),
        total_runs=total_runs, earned_rewards=earned,
        next_reward=next_reward, verified_miles=verified_miles,
        streak_live=config.STREAK_START_DATE is not None)


# -----------------------------
# RUN APP
# -----------------------------
if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1",
            port=int(os.environ.get("PORT", 5000)))
