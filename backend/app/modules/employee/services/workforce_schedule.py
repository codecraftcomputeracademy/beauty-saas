"""Validate recurring employee shifts, including DST and cross-branch zones."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from fastapi import HTTPException


def validate_schedules(schedules, timezones, today=None):
    # A weekly pattern can change UTC relationships at DST boundaries. Check a
    # complete upcoming annual cycle. Breaks do not permit a second branch shift.
    start = today or date.today()
    intervals = []
    for offset in range(-1, 372):
        day = start + timedelta(days=offset)
        for row in schedules:
            if row.day_of_week != day.weekday():
                continue
            zone = ZoneInfo(timezones[row.branch_id])
            begin = datetime.combine(day, row.starts_at, zone).astimezone(timezone.utc)
            end = datetime.combine(day, row.ends_at, zone).astimezone(timezone.utc)
            if end <= begin:
                raise HTTPException(422, "A shift is invalid across a daylight-saving transition")
            intervals.append((begin, end))
    intervals.sort()
    latest_end = None
    for begin, end in intervals:
        if latest_end and begin < latest_end:
            raise HTTPException(422, "Working shifts overlap, including another branch or daylight-saving transition")
        latest_end = max(latest_end, end) if latest_end else end
