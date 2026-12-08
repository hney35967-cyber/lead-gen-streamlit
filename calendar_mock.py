"""Mock calendar: weekdays 10:00/14:00/16:00 business time (UTC+5).
Replace get_slots/book with Google Calendar or Cal.com calls for production."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import config
from db import query

BIZ_TZ = timezone(timedelta(hours=5))
HOURS = [10, 14, 16]


def valid_tz(tz):
    try:
        ZoneInfo(tz)
        return True
    except Exception:
        return False


def epoch_ms(iso):
    dt = datetime.fromisoformat(iso)
    if dt.tzinfo is None:
        raise ValueError("slot_iso must include a UTC offset")
    return int(dt.timestamp() * 1000)


def get_slots(tz, days_ahead):
    tz = tz if valid_tz(tz) else config.DEFAULT_TZ
    booked = {r["slot_epoch"] for r in query("SELECT slot_epoch FROM bookings WHERE status='confirmed'")}
    now = datetime.now(BIZ_TZ)
    out = []
    for d in range(1, days_ahead + 1):
        day = (now + timedelta(days=d)).date()
        if day.weekday() >= 5:
            continue
        for h in HOURS:
            dt = datetime(day.year, day.month, day.day, h, tzinfo=BIZ_TZ)
            if int(dt.timestamp() * 1000) in booked:
                continue
            shown = dt.astimezone(ZoneInfo(tz)).strftime("%A, %d %B %Y, %H:%M")
            out.append({"slot_iso": dt.isoformat(), "display": f"{shown} ({tz})"})
    return out


def book(slot_iso, name, email, summary, idem_key):
    return {"event_id": f"mock_{idem_key[:12]}"}
