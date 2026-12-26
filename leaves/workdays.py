"""Working-day calculation: weekends (Sat/Sun) and public holidays are not counted."""
from datetime import timedelta

WEEKEND = {5, 6}  # Saturday, Sunday
MAX_RANGE_DAYS = 365


def day_breakdown(start, end):
    """Return (working_days, skipped) for start..end inclusive.

    `skipped` is a list of {"date": "YYYY-MM-DD", "reason": "Weekend" | holiday name}.
    """
    from .models import Holiday

    holidays = {h.date: h.name for h in Holiday.objects.filter(date__range=(start, end))}
    working = 0
    skipped = []
    day = start
    while day <= end:
        if day.weekday() in WEEKEND:
            skipped.append({"date": day.isoformat(), "reason": "Weekend"})
        elif day in holidays:
            skipped.append({"date": day.isoformat(), "reason": holidays[day]})
        else:
            working += 1
        day += timedelta(days=1)
    return working, skipped


def count_working_days(start, end):
    return day_breakdown(start, end)[0]
