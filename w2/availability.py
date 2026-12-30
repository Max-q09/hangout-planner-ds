"""When a group is free, worked out from the bitmasks in their poll answers."""

from structures import HashMap, HashSet, MinHeap, Slots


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


def good_times(responses, dates, fits, most):
    """Up to `most` separate times that suit the most people, best first.

    Everyone if possible, never half or fewer. Every time suits the same number of
    people, so nobody has to vote on a plan that needlessly leaves someone out.

    Each (day, start, budget limit) allows one largest group: the people free for the
    whole hangout who can spend at least that much. A heap hands the groups over from the
    largest to the smallest, then by earliest day and start, and the first one with a
    place that fits() wins. Later ones count only if they don't overlap it, and other days
    come before other hours on the same day.
    Each is (date, shared runs, window, IDs left out, duration).
    """
    duration = group_duration(responses)
    length = duration or 4
    groups = MinHeap()
    for d, day in enumerate(dates):
        here = [
            (u, Slots(r.slots), r.budgetMax)
            for u, r in responses.items()
            if day in days_of(r, dates)
        ]
        for start in range(48 - length + 1):
            needed = Slots(((1 << length) - 1) << start)
            free = [(u, budget) for u, slots, budget in here if slots.covers(needed)]
            for limit in sorted(HashSet(budget for _, budget in free)):
                group = [u for u, budget in free if budget >= limit]
                if 2 * len(group) <= len(responses):
                    break
                groups.push((-len(group), d, start), (day, start, limit, group))
    tried, found = HashMap(), []
    while not groups.is_empty():
        _, (day, start, limit, group) = groups.pop()
        if found and len(group) < len(responses) - len(found[0][3]):
            break
        if any(day == d and start < w[1] and w[0] < start + length for d, _, w, _, _ in found):
            continue
        answers = HashMap()
        for u in group:
            answers.put(u, responses[u])
        runs, _ = availability(answers, length)
        end = next(b for a, b in runs if a <= start < b)
        window = (start, start + duration if duration else end)
        # Only these three decide whether a place fits, so never ask twice.
        tags = tuple(sorted(HashSet(t for r in answers.values() for t in r.activities)))
        case = (window, limit, tags)
        if case not in tried:
            tried.put(case, fits(answers, window))
        if tried[case]:
            out = sorted(u for u in responses if u not in answers)
            found.append((day, runs, window, out, duration))
    seen, first, rest = HashSet(), [], []
    for time in found:
        (rest if time[0] in seen else first).append(time)
        seen.add(time[0])
    return (first + rest)[:most]


def windows_of(poll):
    """When a closed poll's hangout happens, as W3 wants it."""
    if poll.window:
        return [tuple(poll.window)]
    return plan_windows(poll.common, poll.duration)


def plan_windows(runs, duration):
    """The part of each shared run the plan uses: the first `duration` half hours."""
    if not duration:
        return [tuple(r) for r in runs]
    return [(start, min(end, start + duration)) for start, end in runs]
