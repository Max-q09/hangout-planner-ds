"""Single-process repository with one atomic JSON commit per successful mutation."""

from __future__ import annotations

import json
import os
import secrets
from contextlib import contextmanager
from dataclasses import asdict
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from threading import RLock

from .engines import ROOT, Engine, selected_mode
from .errors import ApiError, ConflictError, InvalidInputError, NotFoundError
from .models import Answer, Group, Message, Poll, User
from .storage import SnapshotFile
from .structures import HashMap, HashSet, plan_windows, schedule


class Forbidden(ApiError):
    code, http_status = "forbidden", 403


def identity(token):
    return sha256(token.encode("utf8")).hexdigest()


def default_path(mode):
    return Path(os.getenv("W2_STATE", ROOT / "w2" / "local" / f"{mode}.json"))


class Repository:
    def __init__(self, path, mode=None):
        mode = mode or selected_mode()
        self.path = Path(path)
        self.storage = SnapshotFile(self.path)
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
        self.groups, self.polls = HashMap(), HashMap()

    def _encode(self):
        # Hash chains reorder on restore. Sort keys so rollback cannot turn into
        # a spurious write on shutdown. Preserve message, poll and stop order.
        state = {
            "version": 1,
            "engine": self.engine.mode,
            "cityId": self.engine.city_id,
            "users": [asdict(self.users[k]) for k in sorted(self.users)],
            "sessions": sorted(self.tokens.items()),
            "groups": [
                {
                    "id": g.id,
                    "name": g.name,
                    "createdBy": g.createdBy,
                    "memberIds": sorted(g.memberIds),
                    "pollIds": g.pollIds,
                    "messages": [asdict(m) for m in g.chat],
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
                    "responses": [
                        (uid, a.model_dump()) for uid, a in sorted(p.responses.items())
                    ],
                }
                for _, p in sorted(self.polls.items())
            ],
            "itineraries": self.engine.dump(),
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
        for row in state["groups"]:
            group = Group(
                row["id"],
                row["name"],
                row["createdBy"],
                HashSet(row["memberIds"]),
                pollIds=row["pollIds"],
            )
            for msg in row["messages"]:
                group.chat.append(Message(**msg))
            self.groups.put(group.id, group)
        for row in state["polls"]:
            poll = Poll(
                row["id"], row["groupId"], row["createdBy"], row["date"], row["status"]
            )
            # Older saves hold one day per poll.
            poll.dates = row.get("dates") or [row["date"]]
            for uid, answer in row["responses"]:
                poll.responses.put(uid, Answer.model_validate(answer))
            if poll.status == "closed":
                self.settle(poll)
            self.polls.put(poll.id, poll)
        self.engine.load(state["itineraries"])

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
            except Exception:
                # Restore both W2 and W3, including earlier operations of a failed PATCH.
                self._restore(json.loads(self._committed))
                raise
            finally:
                self._writing = False

    def check_home(self, node):
        if node not in self.engine.homes:
            raise InvalidInputError("Choose a node of kind home from the current /map")

    def signup(self, username, home):
        self.check_home(home)
        name = username.casefold()
        if name in self.names:
            raise ConflictError("Username already taken", code="duplicate_username")
        user = User(f"u{len(self.users) + 1}", username, home)
        token = secrets.token_urlsafe(32)
        self.users.put(user.id, user)
        self.names.put(name, user.id)
        self.tokens.put(identity(token), user.id)
        return user, token

    def create_group(self, uid, name):
        group = Group(f"g{len(self.groups) + 1}", name, uid, HashSet([uid]))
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
        group.memberIds.add(uid)

    def active(self, group):
        if group.pollIds:
            poll = self.polls[group.pollIds[-1]]
            if poll.status == "open":
                return poll
        return None

    def leave(self, group, uid):
        poll = self.active(group)
        group.memberIds.remove(uid)
        if group.memberIds and group.createdBy == uid:
            group.createdBy = min(group.memberIds, key=lambda x: int(x[1:]))
        if poll:
            poll.responses.remove(uid)
            if not group.memberIds:
                poll.status = "cancelled"
            elif poll.createdBy == uid:
                poll.createdBy = group.createdBy

    def send(self, group, uid, text):
        message = Message(
            f"{group.id}-m{len(group.chat.index) + 1}",
            group.id,
            uid,
            text,
            datetime.now(UTC).isoformat(),
        )
        group.chat.append(message)
        return message

    def settle(self, poll):
        """Fix the day, the shared runs and the planned length from the answers."""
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
        return poll

    def get_poll(self, poll_id):
        return self.polls.get(str(poll_id))

    def common_slots(self, poll):
        # W3 plans inside these windows, so they stop at the length the group asked for.
        return plan_windows(poll.common, poll.duration)

    def access(self, pid, uid, *, closed=False):
        poll = self.get_poll(pid)
        if poll is None:
            raise NotFoundError("Poll not found", code="poll_not_found")
        self.member_group(poll.groupId, uid)
        if poll.status == "closed" and uid not in poll.responses:
            raise Forbidden("This poll predates your membership")
        if closed and poll.status != "closed":
            raise ConflictError("Close the poll first", code="poll_not_closed")
        return poll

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

    def close(self, poll, uid):
        if uid != poll.createdBy:
            raise Forbidden("Only the poll creator can close it")
        if poll.status != "open":
            raise ConflictError("Poll already closed", code="poll_closed")
        if any(
            member not in poll.responses
            for member in self.groups[poll.groupId].memberIds
        ):
            raise ConflictError(
                "Waiting for every member to answer", code="missing_responses"
            )
        self.settle(poll)
        poll.status = "closed"
        self.engine.prepare(poll)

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

    def group_view(self, g):
        active = self.active(g)
        members = sorted(g.memberIds)
        return {
            "id": g.id,
            "name": g.name,
            "createdBy": g.createdBy,
            "memberIds": members,
            "members": [{"id": u, "username": self.users[u].username} for u in members],
            "openPollId": active.id if active else None,
        }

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
        }
