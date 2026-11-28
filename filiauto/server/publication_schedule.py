"""Publication windows in the destination's timezone, with UTC instants at the boundaries."""
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo


def local_time(instant, zone):
    if instant.utcoffset() is None:
        raise ValueError('O horário precisa incluir o fuso.')
    return instant.astimezone(ZoneInfo(zone) if isinstance(zone, str) else zone)


def open_window(windows, local):
    if not windows:
        return True
    minute = local.hour * 60 + local.minute
    for window in windows:
        start = time.fromisoformat(window['start'])
        end = time.fromisoformat(window['end'])
        first, last = start.hour * 60 + start.minute, end.hour * 60 + end.minute
        weekday = local.weekday()
        if first < last and weekday in window['weekdays'] and first <= minute < last:
            return True
        if first > last and ((weekday in window['weekdays'] and minute >= first) or
                             ((weekday - 1) % 7 in window['weekdays'] and minute < last)):
            return True
    return False


def next_publication(earliest, expires, windows, zone, has_capacity):
    instant = local_time(earliest, timezone.utc)
    limit = min(expires, instant + timedelta(days=7))
    while instant < limit:
        local = local_time(instant, zone)
        day = local.date()
        next_slot = datetime.combine(day + timedelta(days=1), time.min, tzinfo=local.tzinfo)
        if has_capacity(day.isoformat()):
            if open_window(windows, local):
                return instant
            for window in windows:
                if local.weekday() in window['weekdays'] and window['start'] != window['end']:
                    start = datetime.combine(day, time.fromisoformat(window['start']), tzinfo=local.tzinfo)
                    if local < start < next_slot:
                        next_slot = start
        instant = local_time(next_slot, timezone.utc)
    return None

def after_interval(instant, last_confirmed, minutes):
    return max(instant, last_confirmed + timedelta(minutes=minutes)) if last_confirmed else instant


def timing_hold(blocked):
    return blocked == 'publication_timing' or bool(blocked and (
        blocked.startswith('Fora do horário de funcionamento no fuso ') or
        blocked.startswith('Intervalo entre publicações ainda não cumprido')))
