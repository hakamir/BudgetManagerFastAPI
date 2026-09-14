import calendar
from datetime import date
from dateutil.relativedelta import relativedelta

from app.models.recurring import RecurrenceUnit


def compute_next_run(current: date, unit: RecurrenceUnit, interval: int,
                     anchor_day: int, anchor_to_month_end: bool) -> date:
    if unit == RecurrenceUnit.DAY:
        return current + relativedelta(days=interval)
    if unit == RecurrenceUnit.WEEK:
        return current + relativedelta(weeks=interval)

    months = interval if unit == RecurrenceUnit.MONTH else interval * 12
    target = current + relativedelta(months=months)
    last_day_of_target_month = calendar.monthrange(target.year, target.month)[1]

    if anchor_to_month_end or anchor_day > last_day_of_target_month:
        day = last_day_of_target_month
    else:
        day = anchor_day
    return target.replace(day=day)
