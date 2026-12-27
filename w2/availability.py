"""When a group is free, worked out from the bitmasks in their poll answers."""

from structures import HashMap, Slots


def availability(responses, min_len=4):
    """Return all runs of min_len or more, or the earliest best-attended half hour."""
    if not responses:
        return [], None
    common = Slots(Slots.FULL)
    for r in responses.values():
        common = common.and_(Slots(r.slots))
    runs = common.free_runs(min_len)
    if runs:
        return runs, None
    best, count = _busiest_half_hour(responses.values())
    if count == 0:
        return [], None
    return [], {"startSlot": best, "endSlot": best + 1, "availableCount": count}


def _busiest_half_hour(answers):
    counts = [0] * 48
    for r in answers:
        free = Slots(r.slots)
        for i in range(48):
            counts[i] += free.is_free(i)
    best = max(range(48), key=counts.__getitem__)
    return best, counts[best]


def group_duration(responses):
    """The shortest hangout anyone asked for, in half-hours, or None if nobody did."""
    asked = [r.durationSlots for r in responses.values() if r.durationSlots]
    return min(asked) if asked else None


def days_of(answer, dates):
    return dates if answer.days is None else answer.days


def schedule(responses, dates):
    """Pick the day and the runs for a closed poll.

    The first day every member can make, with a shared run as long as the group
    wants, wins. Otherwise report the half hour that most members are free,
    counting only the members who can make that day.
    Returns (date, runs, fallback, duration).
    """
    duration = group_duration(responses)
    first = dates[0]
    if not responses:
        return first, [], None, duration
    for day in dates:
        here = HashMap()
        for u, r in responses.items():
            if day in days_of(r, dates):
                here.put(u, r)
        if len(here) < len(responses):
            continue
        runs, _ = availability(here, duration or 4)
        if runs:
            return day, runs, None, duration
    top = None
    for day in dates:
        slot, count = _busiest_half_hour(
            r for r in responses.values() if day in days_of(r, dates)
        )
        if count and (top is None or count > top[0]):
            top = (count, day, slot)
    if top is None:
        return first, [], None, duration
    count, day, slot = top
    fallback = {"startSlot": slot, "endSlot": slot + 1, "availableCount": count}
    return day, [], fallback, duration


def plan_windows(runs, duration):
    """The part of each shared run the plan uses: the first `duration` half hours."""
    if not duration:
        return [tuple(r) for r in runs]
    return [(start, min(end, start + duration)) for start, end in runs]
