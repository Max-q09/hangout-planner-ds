"""Itinerary scheduling using half-hour slots and actual graph travel minutes."""
from math import inf
from .graph import network, CITY
from .recommendation import windows, open_for
from .linked_list import StopList


def _spot(i):
    if type(i) is not int or not 0 <= i < len(CITY['spots']):
        raise ValueError('unknown spot ID')
    return CITY['spots'][i]


def _schedule(ids, runs, exact):
    """Plan in one continuous free run. A visit occupies one half-hour slot."""
    if not ids:
        return []
    first = _spot(ids[0])
    best = []
    for run in runs:
        if not exact and not open_for(first, run):
            continue
        start, end = run
        order = StopList()
        used_tags = []
        stops = []
        previous = None
        while len(stops) < min(4, len(ids)):
            tree = None if previous is None else network.dijkstra(_spot(previous)['nodeId'])
            choices = [ids[len(stops)]] if exact or tree is None else ids[1:]
            best_next = None
            for i in choices:
                s = _spot(i)
                if i in order or (not exact and all(tag in used_tags for tag in s['tags'])):
                    continue
                travel = 0 if tree is None else tree.minutes[s['nodeId']]
                if travel == inf:
                    continue
                arrival = max(start + (travel+29)//30, s['opensAt'])
                if arrival + 1 > min(end, s['closesAt']):
                    continue
                key = (travel, arrival, i)
                if best_next is None or key < best_next:
                    best_next = key
            if best_next is None:
                break
            _, slot, i = best_next
            order.insert_after(previous, i)
            used_tags.extend(_spot(i)['tags'])
            stops.append(dict(spotId=i, startSlot=slot, endSlot=slot+1))
            previous = i
            start = slot+1
        if len(stops) > len(best):
            best = stops
        if len(best) == min(4,len(ids)):
            break
    if exact and len(best) != len(ids):
        raise ValueError('the changed stop order cannot fit opening hours and available time')
    return best


def build_itinerary(spotIds, commonSlots, homeNodeIds, *, pollId=None):
    """Use ranked, prefiltered spot IDs, best first. Arrival at the first spot
    starts the hangout. The optional pollId fills the PRD's missing identifier.
    The three-argument call is stateless and returns pollId=None.
    """
    ids = list(spotIds)
    for i in ids:
        _spot(i)
    for home in homeNodeIds:
        network.neighbours(home)
    return dict(pollId=pollId, stops=_schedule(ids, windows(commonSlots), exact=False))


class Itineraries:
    """W2 can inject a get/put map for poll records. Arrays work before integration.
    The saved [pollId, runs, stops] records contain only JSON-compatible values.
    """
    def __init__(self, index=None):
        self.index = index
        self.records = []

    def _read(self, poll_id):
        key = str(poll_id)
        if self.index is None:
            for record in self.records:
                if record[0] == key:
                    return record
        else:
            record = self.index.get(key)
            if record is not None:
                return record
        raise KeyError(key)

    def _write(self, record):
        if self.index is not None:
            self.index.put(record[0], record)
            return
        for i, existing in enumerate(self.records):
            if existing[0] == record[0]:
                self.records[i] = record
                return
        self.records.append(record)

    def create(self, poll_id, spotIds, commonSlots, homeNodeIds):
        """W2 calls this once when the poll closes, before serving the GET."""
        runs = windows(commonSlots)
        plan = build_itinerary(spotIds, runs, homeNodeIds, pollId=str(poll_id))
        self._write([str(poll_id), runs, plan['stops']])
        return self.get(poll_id)

    def get(self, poll_id):
        key, _, stops = self._read(poll_id)
        return dict(pollId=key, stops=[s.copy() for s in stops])

    def edit(self, poll_id, op, spotId, before=None):
        key, runs, saved = self._read(poll_id)
        order = StopList(s['spotId'] for s in saved)
        if op == 'move_before':
            order.move_before(spotId,before)
        elif op == 'remove':
            order.remove(spotId)
        else:
            raise ValueError('unrecognized edit')
        # Work on a copy. A rejected move must leave the saved plan intact.
        updated = _schedule(list(order), runs, exact=True)
        self._write([key, runs, updated])
        return self.get(key)
