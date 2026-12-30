"""Single-process repository with one atomic JSON commit per successful mutation."""

from __future__ import annotations

import json
import os
import secrets
from contextlib import contextmanager
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from threading import RLock

from structures import HashMap, HashSet

from .asks import Asks
from .availability import schedule, windows_of
from .engines import ROOT, Engine, selected_mode
from .errors import ApiError, ConflictError, InvalidInputError, NotFoundError
from .media import MediaFolder
from .messaging import Forbidden, Messaging, message_from, message_row
from .models import Answer, Group, Poll, User
from .realtime import Hub
from .storage import SnapshotFile, StateMoved
from .voting import Voting

# Per-member chat state, saved as [userId, value] pairs or plain lists of users.
POSITIONS = ("joined", "read", "delivered", "cleared")
PEOPLE = ("admins", "muted", "pinned", "archived")
OUTCOME = ("common", "fallback", "duration", "window", "leftOut", "options", "chosen")


def identity(token):
    return sha256(token.encode("utf8")).hexdigest()


def default_path(mode):
    return Path(os.getenv("W2_STATE", ROOT / "w2" / "local" / f"{mode}.json"))


class Repository(Messaging, Voting, Asks):
    def __init__(self, path, mode=None, storage=None, files=None):
        mode = mode or selected_mode()
        self.path = Path(path)
        self.storage = storage or SnapshotFile(self.path)
        self.files = files or MediaFolder(self.path)
        self.hub = Hub()
        self.lock = RLock()
        self.engine = Engine(mode, self)
        self._writing = False
        self._reset()
        raw = self.storage.previous
        if raw is not None:
            self._restore(json.loads(raw))
        self._committed = self._encode()

    def _reset(self):
        self.users, self.names, self.tokens = HashMap(), HashMap(), HashMap()
        # User ID to password hash. Kept off User, which is sent to other people.
        self.passwords = HashMap()
        self.groups, self.polls = HashMap(), HashMap()
        self.media, self.seen = HashMap(), HashMap()
        # Indexes rebuilt from the groups: user to their groups, pair to direct chat,
        # invite code to group.
        self.memberships, self.directs, self.invites = HashMap(), HashMap(), HashMap()
        # Invitations nobody has answered yet, and everyone and every group they involve.
        self.asks, self.asked = HashMap(), HashMap()
        # Events to push and files to delete once the current change is saved.
        self.outbox, self.trash = [], []

    def _encode(self):
        # Hash chains reorder on restore. Sort keys so rollback cannot turn into
        # a spurious write on shutdown. Preserve message, poll and stop order.
        state = {
            "version": 1,
            "engine": self.engine.mode,
            "cityId": self.engine.city_id,
            "users": [asdict(self.users[k]) for k in sorted(self.users)],
            "sessions": sorted(self.tokens.items()),
            "passwords": sorted(self.passwords.items()),
            "groups": [
                {
                    "id": g.id,
                    "name": g.name,
                    "createdBy": g.createdBy,
                    "memberIds": sorted(g.memberIds),
                    "pollIds": g.pollIds,
                    "kind": g.kind,
                    "description": g.description,
                    "photoId": g.photoId,
                    "invite": g.invite,
                    **{k: sorted(getattr(g, k).items()) for k in POSITIONS},
                    **{k: sorted(getattr(g, k)) for k in PEOPLE},
                    "messages": [message_row(m) for m in g.chat],
                }
                for _, g in sorted(self.groups.items())
            ],
            "polls": [
                {
                    "id": p.id,
                    "groupId": p.groupId,
                    "createdBy": p.createdBy,
                    "date": p.date,
                    "dates": p.dates,
                    "status": p.status,
                    "skipped": p.skipped,
                    # What closing decided, so a restart never changes a plan.
                    "outcome": {k: getattr(p, k) for k in OUTCOME},
                    "rsvps": sorted(p.rsvps.items()),
                    "votes": sorted(p.votes.items()),
                    "responses": [
                        (uid, a.model_dump()) for uid, a in sorted(p.responses.items())
                    ],
                }
                for _, p in sorted(self.polls.items())
            ],
            "itineraries": self.engine.dump(),
            "asks": [self.asks[k] for k in sorted(self.asks)],
            "media": [self.media[k] for k in sorted(self.media)],
            "seen": sorted(self.seen.items()),
        }
        return json.dumps(
            state,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
            sort_keys=True,
        )

    def _restore(self, state):
        if state["version"] != 1 or state["engine"] != self.engine.mode:
            raise ValueError(
                "State version or W3 engine mismatch. Use a separate W2_STATE file."
            )
        if state.get("cityId") != self.engine.city_id:
            raise ValueError(
                "The saved map differs or has no map ID. Keep this file and choose a "
                "fresh W2_STATE path to avoid reusing old home and spot IDs."
            )
        self._reset()
        for row in state["users"]:
            user = User(**row)
            self.check_home(user.homeNodeId)
            self.users.put(user.id, user)
            self.names.put(user.username.casefold(), user.id)
        for key, uid in state["sessions"]:
            if uid not in self.users:
                raise ValueError("Unknown session owner")
            self.tokens.put(key, uid)
        # Accounts from before passwords have none.
        for uid, saved in state.get("passwords", ()):
            self.passwords.put(uid, saved)
        for row in state["groups"]:
            group = Group(
                row["id"], row["name"], row["createdBy"], pollIds=row["pollIds"]
            )
            for uid in row["memberIds"]:
                self.enter(group, uid)
            for msg in row["messages"]:
                group.chat.append(message_from(msg))
            self._restore_chat(group, row)
            self.groups.put(group.id, group)
        for row in state["polls"]:
            poll = Poll(
                row["id"], row["groupId"], row["createdBy"], row["date"], row["status"]
            )
            # Older saves hold one day per poll.
            poll.dates = row.get("dates") or [row["date"]]
            poll.skipped = row.get("skipped", [])
            for uid, status in row.get("rsvps", ()):
                poll.rsvps.put(uid, status)
            for uid, option in row.get("votes", ()):
                poll.votes.put(uid, option)
            for uid, answer in row["responses"]:
                poll.responses.put(uid, Answer.model_validate(answer))
            if "outcome" in row:
                # Plans saved before there was a vote have no options, so they stay final.
                for name in OUTCOME:
                    if name in row["outcome"]:
                        setattr(poll, name, row["outcome"][name])
            elif poll.status == "closed":
                # Saved before plans could go with the majority. Keep what it showed.
                self.settle_for_all(poll)
            self.polls.put(poll.id, poll)
        for ask in state.get("asks", ()):
            self.keep_ask(ask)
        self.engine.load(state["itineraries"])
        for record in state.get("media", ()):
            self.media.put(record["id"], record)
        for uid, at in state.get("seen", ()):
            self.seen.put(uid, at)

    def _restore_chat(self, group, row):
        for name in ("kind", "description", "photoId", "invite"):
            setattr(group, name, row.get(name, getattr(group, name)))
        for name in PEOPLE:
            setattr(group, name, HashSet(row.get(name, ())))
        for name in POSITIONS:
            for uid, seq in row.get(name, ()):
                getattr(group, name).put(uid, seq)
        if "read" not in row:
            # Saved before receipts existed. Count everything so far as read.
            group.admins.add(group.createdBy)
            for uid in group.memberIds:
                group.read.put(uid, self.last_seq(group))
                group.delivered.put(uid, self.last_seq(group))
        if group.invite:
            self.invites.put(group.invite, group.id)
        if group.kind == "direct":
            self.directs.put(":".join(sorted(group.memberIds)), group.id)

    def save_state(self):
        with self.lock:
            # W3 calls this inside PATCH. Let the surrounding transaction commit once.
            if not self._writing:
                raw = self._encode()
                if raw != self._committed:
                    self.storage.write(raw)
                    self._committed = raw

    @contextmanager
    def transaction(self):
        with self.lock:
            if self._writing:
                raise RuntimeError("Nested transactions are not supported")
            self._writing = True
            try:
                yield
                self._writing = False
                self.save_state()
                self.flush()
            except StateMoved as moved:
                # Carry on from what the other server saved, and have every phone reload.
                self._restore(json.loads(moved.latest))
                self._committed = moved.latest
                for uid in self.hub.everyone():
                    self.hub.push(uid, {"type": "ready"})
                raise
            except Exception:
                # Restore both W2 and W3, including earlier operations of a failed PATCH.
                self._restore(json.loads(self._committed))
                raise
            finally:
                self._writing = False

    def check_home(self, node):
        if node not in self.engine.homes:
            raise InvalidInputError("Choose a node of kind home from the current /map")

    def check_username(self, username):
        if username.casefold() in self.names:
            raise ConflictError("Username already taken", code="duplicate_username")

    def signup(self, username, home, password_hash):
        self.check_home(home)
        self.check_username(username)
        user = User(f"u{len(self.users) + 1}", username, home)
        self.users.put(user.id, user)
        self.names.put(username.casefold(), user.id)
        self.passwords.put(user.id, password_hash)
        return user, self.sign_in(user.id)

    def sign_in(self, uid):
        token = secrets.token_urlsafe(32)
        self.tokens.put(identity(token), uid)
        return token

    def create_group(self, uid, name):
        group = Group(f"g{len(self.groups) + 1}", name, uid)
        self.enter(group, uid)
        group.admins.add(uid)
        self.groups.put(group.id, group)
        return group

    def member_group(self, gid, uid):
        group = self.groups.get(gid)
        if group is None or not group.memberIds:
            raise NotFoundError("Group not found", code="group_not_found")
        if uid not in group.memberIds:
            raise Forbidden("Only group members have access")
        return group

    def add_member(self, group, username):
        uid = self.names.get(username.casefold())
        if uid is None:
            raise NotFoundError("Unknown username", code="unknown_username")
        if uid in group.memberIds:
            raise ConflictError("Already in the group", code="duplicate_member")
        self.needs_group(group)
        self.enter(group, uid)
        seq = self.last_seq(group)
        for table in (group.joined, group.read, group.delivered):
            table.put(uid, seq)
        self.clear_asks(group, uid)
        return uid

    def active(self, group):
        # An older poll can be the open one, after its organiser reopened it.
        for pid in reversed(group.pollIds):
            if self.polls[pid].status == "open":
                return self.polls[pid]
        return None

    def leave(self, group, uid):
        poll = self.active(group)
        group.memberIds.remove(uid)
        self.memberships[uid].remove(group.id)
        for table in (group.admins, group.muted, group.pinned, group.archived):
            table.remove(uid)
        if group.memberIds and group.createdBy == uid:
            group.createdBy = min(group.memberIds, key=lambda x: int(x[1:]))
        if group.memberIds and not len(group.admins):
            group.admins.add(group.createdBy)
        if poll:
            poll.responses.remove(uid)
            if not group.memberIds:
                poll.status = "cancelled"
            elif poll.createdBy == uid:
                poll.createdBy = group.createdBy

    def settle(self, poll):
        """Draft the plans. With only one, there is nothing to vote on."""
        poll.options = self.draft_plans(poll)
        if len(poll.options) > 1:
            self.use_plan(poll, 0)
        elif poll.options:
            self.choose_plan(poll, 0)
        else:
            self.settle_for_all(poll)

    def settle_for_all(self, poll):
        """What everyone shares, or the busiest half-hour, to explain a missing plan."""
        poll.date, poll.common, poll.fallback, poll.duration = schedule(
            poll.responses, poll.dates
        )

    def start(self, group, uid, days):
        if self.active(group):
            raise ConflictError("One open poll per group", code="open_poll_exists")
        poll = Poll(f"p{len(self.polls) + 1}", group.id, uid, days[0])
        poll.dates = list(days)
        self.polls.put(poll.id, poll)
        group.pollIds.append(poll.id)
        self.send(group, uid, "", kind="hangout", pollId=poll.id)
        self.poll_changed(poll)
        return poll

    def get_poll(self, poll_id):
        return self.polls.get(str(poll_id))

    def common_slots(self, poll):
        return windows_of(poll)

    def access(self, pid, uid, *, closed=False, final=False):
        poll = self.get_poll(pid)
        if poll is None:
            raise NotFoundError("Poll not found", code="poll_not_found")
        self.member_group(poll.groupId, uid)
        if not self.sees(poll, uid):
            raise Forbidden("This poll predates your membership")
        if closed and poll.status != "closed":
            raise ConflictError("Close the poll first", code="poll_not_closed")
        if final and poll.voting:
            raise ConflictError("The group is still choosing a plan", code="still_voting")
        return poll

    def sees(self, poll, uid):
        """Someone who joined after a plan was made doesn't see that plan."""
        return poll.status == "open" or uid in poll.responses or uid in poll.skipped

    def respond(self, poll, uid, answer):
        if poll.status != "open":
            raise ConflictError("Poll has closed", code="poll_closed")
        if answer.homeNodeId is None:
            answer = answer.model_copy(
                update={"homeNodeId": self.users[uid].homeNodeId}
            )
        self.check_home(answer.homeNodeId)
        if answer.days is None:
            answer = answer.model_copy(update={"days": list(poll.dates)})
        elif any(day not in poll.dates for day in answer.days):
            raise InvalidInputError("Choose days from the ones the poll offers")
        poll.responses.put(uid, answer)
        self.poll_changed(poll)

    def close(self, poll, uid, without_pending=False):
        if uid != poll.createdBy:
            raise Forbidden("Only the poll creator can close it")
        if poll.status != "open":
            raise ConflictError("Poll already closed", code="poll_closed")
        group = self.groups[poll.groupId]
        missing = sorted(u for u in group.memberIds if u not in poll.responses)
        if missing and not (without_pending and len(poll.responses)):
            raise ConflictError(
                "Waiting for every member to answer", code="missing_responses"
            )
        poll.skipped = missing
        self.settle(poll)
        poll.status = "closed"
        self.send(group, uid, "", kind="plan", pollId=poll.id)
        self.poll_changed(poll)

    def reopen(self, poll, uid):
        """The organiser lets everyone change their answers. The old plan is dropped."""
        if uid != self.editor(poll):
            raise Forbidden("Only the organiser can reopen this poll")
        group = self.groups[poll.groupId]
        if self.active(group):
            raise ConflictError("One open poll per group", code="open_poll_exists")
        for u in list(poll.responses):
            if u not in group.memberIds:
                poll.responses.remove(u)
        self.engine.forget(poll.id)
        poll.status, poll.createdBy, poll.date = "open", uid, poll.dates[0]
        poll.common, poll.window, poll.fallback, poll.duration = [], None, None, None
        poll.skipped, poll.leftOut, poll.rsvps = [], [], HashMap()
        poll.options, poll.votes, poll.chosen = [], HashMap(), None
        self.note(
            group, uid, f"{self.users[uid].username} reopened the poll so answers can change"
        )
        self.poll_changed(poll)

    def cancel(self, poll, uid):
        group = self.groups[poll.groupId]
        if uid != poll.createdBy and uid not in group.admins:
            raise Forbidden("Only the poll creator can cancel it")
        if poll.status != "open":
            raise ConflictError("Poll already closed", code="poll_closed")
        poll.status = "cancelled"
        # Everyone who saw the poll should see that it is off.
        poll.skipped = sorted(u for u in group.memberIds if u not in poll.responses)
        self.note(group, uid, f"{self.users[uid].username} cancelled the hangout poll")
        self.poll_changed(poll)

    def rsvp(self, poll, uid, status):
        if self.stops(poll) is None:
            raise ConflictError("There's no plan to reply to yet", code="no_plan")
        poll.rsvps.put(uid, status)
        self.poll_changed(poll)

    def stops(self, poll):
        """The itinerary, or None if this poll has not produced one."""
        if poll.status != "closed" or poll.voting:
            return None
        try:
            return self.engine.itinerary(poll)
        except ApiError:
            return None

    def hangouts(self, uid):
        """Every hangout this person can see, newest first."""
        return [
            {**self.poll_view(p, uid), "groupName": self.group_view(g, uid)["name"]}
            for g in self.groups_of(uid)
            for p in (self.polls[k] for k in reversed(g.pollIds))
            if self.sees(p, uid)
        ]

    def editor(self, poll):
        # Keep the original poll record when the creator leaves after closing.
        members = self.groups[poll.groupId].memberIds
        if poll.createdBy in members:
            return poll.createdBy
        return min(
            (u for u in poll.responses if u in members),
            key=lambda u: int(u[1:]),
            default=None,
        )

    def poll_view(self, p, uid):
        waiting = (
            sorted(u for u in self.groups[p.groupId].memberIds if u not in p.responses)
            if p.status == "open"
            else []
        )
        mine = p.responses.get(uid)
        return {
            "id": p.id,
            "groupId": p.groupId,
            "createdBy": p.createdBy,
            "date": p.date,
            "dates": p.dates,
            "durationSlots": p.duration,
            "status": p.status,
            "answeredIds": sorted(p.responses),
            "pendingIds": waiting,
            "editorId": self.editor(p),
            "myResponse": mine.model_dump() if mine else None,
            "commonSlots": p.common,
            "fallback": p.fallback,
            "timeZone": "Asia/Kolkata",
            "skippedIds": p.skipped if p.status == "closed" else [],
            "leftOutIds": p.leftOut,
            "planWindow": p.window,
            "rsvps": dict(sorted(p.rsvps.items())),
            "plan": self.stops(p),
            "voting": p.voting,
            "options": p.options,
            "chosen": p.chosen,
            "votes": dict(sorted(p.votes.items())),
            "voterIds": self.voters(p) if p.voting else [],
        }
