"""Weekly streak logic.

A streak is consecutive club Fridays attended. No-meetup Fridays
(config.NO_MEETUP_DATES) are skipped: they neither break a streak nor
need attendance, but a run logged on one still counts.

Streak counting does not start until the club goes live:
config.STREAK_START_DATE is None until launch, and while it is None
every streak is 0. Once set (the first live Friday), only attendance
on/after that date counts toward streaks.
"""
from datetime import timedelta


def _previous_club_friday(day, skip_dates, attended):
    """The club Friday before `day`, stepping over no-meetup dates
    the runner did not attend."""
    prev = day - timedelta(days=7)
    while prev in skip_dates and prev not in attended:
        prev -= timedelta(days=7)
    return prev


def calculate_streak(attended_dates, skip_dates=(), start_date=None):
    """attended_dates: iterable of date objects (verified attendance).
    skip_dates: no-meetup Fridays. start_date: first live Friday, or
    None if streak counting has not started yet."""
    if start_date is None:
        return 0
    attended = {d for d in attended_dates if d >= start_date}
    if not attended:
        return 0
    skip = set(skip_dates)

    streak = 0
    day = max(attended)
    while day in attended:
        streak += 1
        day = _previous_club_friday(day, skip, attended)
    return streak
