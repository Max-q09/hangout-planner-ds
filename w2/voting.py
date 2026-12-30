"""Choosing between several plans. Repository mixes this in.

Closing a poll drafts up to three plans. Everyone gets one vote and can change it. The
group's choice is final once more than half have voted for one plan, or once everyone has
voted and one plan leads. The organiser can also finish early with whatever leads.
"""

from structures import HashMap, HashSet, MinHeap

from .availability import good_times
from .errors import ApiError, ConflictError, InvalidInputError
from .models import answers_without

MOST_PLANS = 3


class OnlyOrganiser(ApiError):
    code, http_status = "forbidden", 403


def leaders(votes):
    """The plans with the most votes, and how many votes that is."""
    counts, ranked = HashMap(), MinHeap()
    for option in votes.values():
        counts.put(option, counts.get(option, 0) + 1)
    for option, count in counts.items():
        ranked.push((-count, option), option)
    if ranked.is_empty():
        return [], 0
    (top, _), option = ranked.pop()
    lead = [option]
    while not ranked.is_empty():
        (count, _), option = ranked.pop()
        if count != top:
            break
        lead.append(option)
    return lead, -top


class Voting:
    def draft_plans(self, poll):
        """Different times first, then other places at those times."""
        times = good_times(poll.responses, poll.dates, self.engine.fits, MOST_PLANS)
        ranked = [
            self.engine.best(answers_without(poll.responses, out), [window], MOST_PLANS)
            for _, _, window, out, _ in times
        ]
        plans, used = [], HashSet()
        for turn in range(MOST_PLANS):
            for time, places in zip(times, ranked):
                fresh = next((r for r in places if r["spotId"] not in used), None)
                # Another time is worth offering even if it leads with the same place.
                place = fresh or (places[0] if turn == 0 else None)
                if place is None or len(plans) == MOST_PLANS:
                    continue
                used.add(place["spotId"])
                plans.append(self.draft_plan(poll, time, place))
        return plans

    def draft_plan(self, poll, time, place):
        date, common, window, out, duration = time
        answers = answers_without(poll.responses, out)
        return {
            "date": date,
            "commonSlots": [list(run) for run in common],
            "window": list(window),
            "leftOutIds": out,
            "durationSlots": duration,
            "spotId": place["spotId"],
            "stops": self.engine.draft(answers, window, place["spotId"]),
            "trips": {
                uid: {"minutes": t["minutes"], "costRs": t["costRs"]}
                for uid, t in place["perUser"].items()
            },
        }

    def use_plan(self, poll, option):
        """Make the poll describe this plan."""
        plan = poll.options[option]
        poll.date, poll.duration = plan["date"], plan["durationSlots"]
        poll.common = [tuple(run) for run in plan["commonSlots"]]
        poll.window, poll.leftOut = tuple(plan["window"]), list(plan["leftOutIds"])

    def choose_plan(self, poll, option):
        poll.chosen = option
        self.use_plan(poll, option)
        self.engine.prepare(
            poll.id, poll.coming, [poll.window], poll.options[option]["spotId"]
        )

    def voters(self, poll):
        members = self.groups[poll.groupId].memberIds
        return sorted(u for u in members if self.sees(poll, u))

    def needs_vote(self, poll):
        if not poll.voting:
            raise ConflictError("There's no vote on this poll now", code="vote_over")

    def vote_plan(self, poll, uid, option):
        self.needs_vote(poll)
        if option is None:
            poll.votes.remove(uid)
        elif option < len(poll.options):
            poll.votes.put(uid, option)
        else:
            raise InvalidInputError("Unknown plan")
        self.count_votes(poll)
        self.poll_changed(poll)

    def count_votes(self, poll):
        """Finish the vote if nobody's remaining vote is needed."""
        lead, count = leaders(poll.votes)
        people = len(self.voters(poll))
        if len(lead) == 1 and (2 * count > people or len(poll.votes) == people):
            self.announce_plan(poll, lead[0])

    def finalize(self, poll, uid, option=None):
        """The organiser ends the vote early, or breaks a tie."""
        self.needs_vote(poll)
        if uid != self.editor(poll):
            raise OnlyOrganiser("Only the organiser can finish the vote")
        lead, _ = leaders(poll.votes)
        if not lead:
            raise ConflictError("Nobody has voted yet", code="no_votes")
        if option is None and len(lead) > 1:
            raise ConflictError("Several plans share the lead", code="tied_vote")
        if option is not None and option not in lead:
            raise ConflictError("Another plan has more votes", code="not_leading")
        self.announce_plan(poll, lead[0] if option is None else option)
        self.poll_changed(poll)

    def announce_plan(self, poll, option):
        self.choose_plan(poll, option)
        group = self.groups[poll.groupId]
        sender = self.editor(poll) or min(group.memberIds, key=lambda u: int(u[1:]))
        self.send(group, sender, "", kind="plan", pollId=poll.id)

    def drop_votes(self, group, uid):
        """Someone left, which can also settle a vote."""
        for poll in (self.polls[pid] for pid in group.pollIds):
            if poll.voting:
                poll.votes.remove(uid)
                self.count_votes(poll)
                self.poll_changed(poll)
