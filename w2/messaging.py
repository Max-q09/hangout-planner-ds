"""Everything a chat does beyond storing text. Repository mixes this in.

Every change runs inside Repository.transaction(). Events queued with emit() reach
people's devices only after the change is saved.
"""

import secrets
from dataclasses import fields, replace
from datetime import UTC, datetime

from structures import HashMap, HashSet, TopK

from .errors import ApiError, ConflictError, InvalidInputError, NotFoundError
from .media import kind_of
from .models import Group, Message

FORWARDABLE = ("text", "image", "audio", "file", "spot")
MAPS = ("reactions", "votes", "stars", "hidden")


class Forbidden(ApiError):
    code, http_status = "forbidden", 403


def now():
    return datetime.now(UTC).isoformat()


def message_row(m):
    """Saved form. Leaves out defaults, so plain text stays as small as before."""
    row = {}
    for f in fields(m):
        value = getattr(m, f.name)
        if f.name in MAPS:
            if len(value):
                row[f.name] = sorted(value.items())
        elif f.name in ("id", "groupId", "senderId", "text", "sentAt"):
            row[f.name] = value
        elif value != f.default:
            row[f.name] = value
    return row


def message_from(row):
    row = dict(row)
    for name in MAPS:
        table = HashMap(2)
        for key, value in row.get(name, ()):
            table.put(key, value)
        row[name] = table
    return Message(**row)


class Messaging:
    # ---------- Events ----------

    def emit(self, uids, event):
        """event is a dict, or a function that builds one for each recipient."""
        self.outbox.append((list(uids), event))

    def flush(self):
        queued, self.outbox = self.outbox, []
        for uids, event in queued:
            for uid in uids:
                if self.hub.online(uid):
                    self.hub.push(uid, event(uid) if callable(event) else event)
        trash, self.trash = self.trash, []
        for media_id in trash:
            self.files.remove(media_id)

    def chat_changed(self, group):
        self.emit(
            group.memberIds,
            lambda u: {"type": "chat", "chat": self.group_view(group, u)},
        )

    def message_changed(self, group, message, only=None):
        self.emit(
            only or [u for u in group.memberIds if u not in message.hidden],
            lambda u: {"type": "message", "message": self.message_view(message, u)},
        )

    def poll_changed(self, poll):
        members = self.groups[poll.groupId].memberIds
        self.emit(
            [u for u in members if self.sees(poll, u)],
            lambda u: {"type": "hangout", "poll": self.poll_view(poll, u)},
        )

    # ---------- People ----------

    def groups_of(self, uid):
        return [self.groups[k] for k in sorted(self.memberships.get(uid, ()))]

    def enter(self, group, uid):
        group.memberIds.add(uid)
        if uid not in self.memberships:
            self.memberships.put(uid, HashSet())
        self.memberships[uid].add(group.id)

    def common_groups(self, uid, other):
        """Groups both people are in: one hash set intersection."""
        shared = self.memberships[uid].intersection(self.memberships.get(other, HashSet()))
        return [
            {"id": g.id, "name": g.name, "photoId": g.photoId, "memberIds": sorted(g.memberIds)}
            for g in (self.groups[k] for k in sorted(shared))
            if g.kind == "group"
        ]

    def contacts(self, uid):
        found = HashSet()
        for g in self.groups_of(uid):
            for other in g.memberIds:
                if other != uid:
                    found.add(other)
        return found

    def person(self, uid):
        user = self.users[uid]
        online = self.hub.online(uid)
        return {
            "id": uid,
            "username": user.username,
            "about": user.about,
            "photoId": user.photoId,
            "online": online,
            "lastSeen": None if online else self.seen.get(uid),
        }

    def came_online(self, uid):
        with self.transaction():
            for g in self.groups_of(uid):
                if g.delivered.get(uid, 0) < self.last_seq(g):
                    g.delivered.put(uid, self.last_seq(g))
                    self.receipts_changed(g, uid)
            self.announce(uid)

    def went_offline(self, uid):
        with self.lock:
            # A reload opens a new stream before the old one is noticed as closed.
            if self.hub.online(uid):
                return
            self.seen.put(uid, now())
            self.announce(uid)
            self.flush()

    def announce(self, uid):
        self.emit(self.contacts(uid), {"type": "person", "person": self.person(uid)})

    def edit_profile(self, uid, body):
        changes = body.model_dump(exclude_unset=True)
        if changes.get("homeNodeId") is not None:
            self.check_home(changes["homeNodeId"])
        else:
            changes.pop("homeNodeId", None)
        if "about" in changes:
            changes["about"] = changes["about"] or ""
        if "photoId" in changes:
            self.use_photo(uid, changes["photoId"], self.users[uid].photoId)
        user = replace(self.users[uid], **changes)
        self.users.put(uid, user)
        self.announce(uid)
        for g in self.groups_of(uid):
            if g.kind == "direct":
                self.chat_changed(g)
        return user

    def find_people(self, uid, query):
        query = query.strip().casefold()
        found = [
            k
            for k in sorted(self.users, key=lambda x: self.users[x].username.casefold())
            if k != uid and query in self.users[k].username.casefold()
        ]
        # Names that start with the search come first.
        found.sort(key=lambda k: not self.users[k].username.casefold().startswith(query))
        return [self.person(k) for k in found[:30]]

    # ---------- Media ----------

    def add_media(self, uid, media_id, mime, size):
        self.media.put(
            media_id,
            {"id": media_id, "type": mime, "size": size, "ownerId": uid,
             "messages": [], "photo": False},
        )
        return {"id": media_id, "type": mime, "size": size}

    def get_media(self, uid, media_id):
        record = self.media.get(media_id)
        allowed = record and (
            record["ownerId"] == uid
            or record["photo"]
            or any(
                uid in self.groups[mid.rsplit("-m", 1)[0]].memberIds
                for mid in record["messages"]
            )
        )
        if not allowed:
            raise NotFoundError("File not found", code="media_not_found")
        return record

    def use_photo(self, uid, media_id, previous):
        if media_id is not None:
            record = self.get_media(uid, media_id)
            if kind_of(record["type"]) != "image":
                raise InvalidInputError("Choose a photo")
            self.media.put(media_id, {**record, "photo": True})
        if previous and previous != media_id:
            old = self.media.get(previous)
            if old and not old["messages"]:
                self.drop_media(previous)

    def drop_media(self, media_id):
        self.media.remove(media_id)
        self.trash.append(media_id)

    # ---------- Messages ----------

    @staticmethod
    def last_seq(group):
        return len(group.chat)

    def floor(self, group, uid):
        return group.cleared.get(uid, 0)

    def visible(self, group, message, uid):
        return uid not in message.hidden and message.seq > self.floor(group, uid)

    def find(self, group, message_id, uid):
        message = group.chat.get(message_id)
        if message is None or not self.visible(group, message, uid):
            raise NotFoundError("Message not found", code="message_not_found")
        return message

    def send(self, group, uid, text, **extra):
        seq = self.last_seq(group) + 1
        message = Message(f"{group.id}-m{seq}", group.id, uid, text, now(), **extra)
        group.chat.append(message)
        for member in group.memberIds:
            if member == uid or self.hub.online(member):
                group.delivered.put(member, seq)
        if message.kind != "system":
            group.read.put(uid, seq)
        self.message_changed(group, message)
        self.chat_changed(group)
        return message

    def note(self, group, uid, text):
        """A line in the chat about the chat itself, such as someone joining."""
        return self.send(group, uid, text, kind="system")

    def compose(self, group, uid, body):
        if body.clientId:
            # A retry after a lost reply must not post twice.
            for i, m in enumerate(group.chat.newest()):
                if m.clientId == body.clientId and m.senderId == uid:
                    return m
                if i == 60:
                    break
        text, extra = body.text, {"clientId": body.clientId}
        if body.replyTo:
            target = self.find(group, body.replyTo, uid)
            if target.kind == "system" or target.deleted:
                raise InvalidInputError("You can't reply to that message")
            extra["replyTo"] = target.id
        if body.forwardOf:
            source_group = self.member_group(body.forwardOf.rsplit("-m", 1)[0], uid)
            source = self.find(source_group, body.forwardOf, uid)
            if source.deleted or source.kind not in FORWARDABLE:
                raise InvalidInputError("That message can't be forwarded")
            text = source.text
            extra.update(
                kind=source.kind, media=source.media, spotId=source.spotId, forwarded=True
            )
        elif body.mediaId:
            record = self.get_media(uid, body.mediaId)
            media = {k: record[k] for k in ("id", "type", "size")}
            media["name"] = body.fileName
            for key in ("width", "height", "seconds"):
                media[key] = getattr(body, key)
            extra.update(kind=kind_of(record["type"]), media=media)
        elif body.spotId is not None:
            if body.spotId not in self.engine.spots:
                raise InvalidInputError("Unknown spot")
            extra.update(kind="spot", spotId=body.spotId)
        elif body.question:
            extra.update(kind="poll", question=body.question.model_dump())
        message = self.send(group, uid, text, **extra)
        if message.media:
            record = self.media[message.media["id"]]
            self.media.put(
                record["id"], {**record, "messages": [*record["messages"], message.id]}
            )
        return message

    def edit_message(self, group, uid, message_id, text):
        m = self.find(group, message_id, uid)
        if m.senderId != uid or m.deleted or m.kind not in ("text", "image", "file"):
            raise Forbidden("You can only edit your own messages")
        if m.forwarded:
            raise Forbidden("Forwarded messages can't be edited")
        if m.text != text:
            m.text, m.editedAt = text, now()
            self.message_changed(group, m)
            self.chat_changed(group)
        return m

    def delete_message(self, group, uid, message_id, everyone):
        m = self.find(group, message_id, uid)
        if not everyone:
            m.hidden.put(uid, True)
            self.emit([uid], {"type": "messageGone", "groupId": group.id, "id": m.id})
            self.chat_changed(group)
            return
        if m.kind in ("system", "hangout", "plan"):
            raise Forbidden("Hangouts and chat notices can't be deleted for everyone")
        if m.senderId != uid and not (group.kind == "group" and uid in group.admins):
            raise Forbidden("Only the sender or a group admin can delete this")
        if m.media:
            record = self.media.get(m.media["id"])
            if record:
                rest = [x for x in record["messages"] if x != m.id]
                self.media.put(record["id"], {**record, "messages": rest})
                if not rest and not record["photo"]:
                    self.drop_media(record["id"])
        m.deleted, m.text, m.editedAt = True, "", None
        m.kind, m.media, m.spotId, m.question = "text", None, None, None
        m.reactions, m.votes, m.stars = HashMap(2), HashMap(2), HashMap(2)
        self.message_changed(group, m)
        self.chat_changed(group)

    def react(self, group, uid, message_id, emoji):
        m = self.find(group, message_id, uid)
        if m.kind == "system" or m.deleted:
            raise InvalidInputError("You can't react to that message")
        if emoji:
            m.reactions.put(uid, emoji)
        else:
            m.reactions.remove(uid)
        self.message_changed(group, m)
        return m

    def star(self, group, uid, message_id, starred):
        m = self.find(group, message_id, uid)
        if starred and not m.deleted and m.kind != "system":
            m.stars.put(uid, True)
        else:
            m.stars.remove(uid)
        self.message_changed(group, m, only=[uid])
        return m

    def vote(self, group, uid, message_id, options):
        m = self.find(group, message_id, uid)
        if not m.question:
            raise InvalidInputError("That message has no vote")
        picked = sorted(HashSet(options))
        if any(i >= len(m.question["options"]) for i in picked):
            raise InvalidInputError("Unknown option")
        if len(picked) > 1 and not m.question["multi"]:
            raise InvalidInputError("Pick one option")
        if picked:
            m.votes.put(uid, picked)
        else:
            m.votes.remove(uid)
        self.message_changed(group, m)
        return m

    def mark_read(self, group, uid, message_id=None):
        seq = self.last_seq(group)
        if message_id is not None:
            message = group.chat.get(message_id)
            if message is None:
                raise NotFoundError("Message not found", code="message_not_found")
            seq = message.seq
        if seq <= group.read.get(uid, 0):
            return
        group.read.put(uid, seq)
        group.delivered.put(uid, max(seq, group.delivered.get(uid, 0)))
        self.receipts_changed(group, uid)
        self.emit([uid], lambda u: {"type": "chat", "chat": self.group_view(group, u)})

    def receipts_changed(self, group, uid):
        self.emit(
            [u for u in group.memberIds if u != uid],
            {"type": "receipt", "groupId": group.id, "userId": uid,
             "receipt": self.receipt(group, uid)},
        )

    def receipt(self, group, uid):
        return {
            "read": group.read.get(uid, 0),
            "delivered": group.delivered.get(uid, 0),
            "joined": group.joined.get(uid, 0),
        }

    def search(self, uid, query, starred=False, limit=50):
        query = query.strip().casefold()
        # Chats are read newest first, and the heap keeps the newest matches overall.
        best = TopK(limit)
        for g in self.groups_of(uid):
            for m in g.chat.newest():
                if m.seq <= self.floor(g, uid):
                    break
                if m.deleted or m.kind == "system" or uid in m.hidden:
                    continue
                if starred:
                    hit = uid in m.stars
                else:
                    words = m.text + " " + ((m.question or {}).get("text") or "")
                    hit = query in words.casefold()
                # Once a match is too old to keep, so is the rest of this chat.
                if hit and not best.offer(m.sentAt, m):
                    break
        return [self.message_view(m, uid) for _, m in best.results_desc()]

    def shared_media(self, group, uid):
        return [
            self.message_view(m, uid)
            for m in group.chat.newest()
            if m.media and self.visible(group, m, uid)
        ][:200]

    # ---------- Chats ----------

    def direct_with(self, uid, other):
        """The chat between two people, or None."""
        return self.groups.get(self.directs.get(":".join(sorted((uid, other)))))

    def direct(self, uid, other):
        """Open the chat between two people who both want one."""
        group = self.direct_with(uid, other)
        if group is None:
            group = Group(f"g{len(self.groups) + 1}", "", uid, kind="direct")
            self.groups.put(group.id, group)
            self.directs.put(":".join(sorted((uid, other))), group.id)
            self.enter(group, uid)
            self.enter(group, other)
            self.chat_changed(group)
        return group

    def needs_group(self, group):
        if group.kind == "direct":
            raise ConflictError("A direct chat is just the two of you", code="direct_chat")

    def needs_admin(self, group, uid):
        self.needs_group(group)
        if uid not in group.admins:
            raise Forbidden("Only group admins can do that")

    def edit_group(self, group, uid, body):
        self.needs_group(group)
        who = self.users[uid].username
        changes = body.model_dump(exclude_unset=True)
        if changes.get("name") and changes["name"] != group.name:
            group.name = changes["name"]
            self.note(group, uid, f"{who} renamed the group to “{group.name}”")
        if "description" in changes and (changes["description"] or "") != group.description:
            group.description = changes["description"] or ""
            self.note(group, uid, f"{who} changed the group description")
        if "photoId" in changes and changes["photoId"] != group.photoId:
            self.use_photo(uid, changes["photoId"], group.photoId)
            group.photoId = changes["photoId"]
            self.note(group, uid, f"{who} changed the group photo")

    def set_admin(self, group, uid, target, admin):
        self.needs_admin(group, uid)
        if target not in group.memberIds:
            raise NotFoundError("They aren't in this group", code="unknown_username")
        if admin:
            group.admins.add(target)
        elif len(group.admins) == 1 and target in group.admins:
            raise ConflictError("A group needs at least one admin", code="last_admin")
        else:
            group.admins.remove(target)
        self.chat_changed(group)

    def depart(self, group, uid, target):
        """Leave, or be removed by an admin."""
        self.needs_group(group)
        if target != uid:
            self.needs_admin(group, uid)
            if target not in group.memberIds:
                raise NotFoundError("They aren't in this group", code="unknown_username")
        poll = self.active(group)
        self.leave(group, target)
        self.emit([target], {"type": "chatGone", "groupId": group.id})
        name = self.users[target].username
        self.note(
            group,
            uid,
            f"{name} left" if target == uid else f"{self.users[uid].username} removed {name}",
        )
        if poll:
            self.poll_changed(poll)
        self.clear_asks(group, target)
        if group.memberIds:
            self.drop_votes(group, target)

    def welcome(self, group, uid, text):
        self.note(group, uid, text)
        poll = self.active(group)
        if poll:
            self.poll_changed(poll)

    def invite(self, group, uid, reset=False):
        self.needs_group(group)
        if reset:
            self.needs_admin(group, uid)
        if reset or not group.invite:
            if group.invite:
                self.invites.remove(group.invite)
            group.invite = secrets.token_urlsafe(9)
            self.invites.put(group.invite, group.id)
        return group.invite

    def by_invite(self, code):
        group = self.groups.get(self.invites.get(code))
        if group and group.memberIds:
            return group
        raise NotFoundError("That invite no longer works", code="invite_not_found")

    def join(self, uid, code):
        group = self.by_invite(code)
        if uid not in group.memberIds:
            self.add_member(group, self.users[uid].username)
            self.welcome(group, uid, f"{self.users[uid].username} joined with the invite link")
        return group

    def set_prefs(self, group, uid, body):
        for name in ("muted", "pinned", "archived"):
            wanted, table = getattr(body, name), getattr(group, name)
            if wanted is True:
                table.add(uid)
            elif wanted is False:
                table.remove(uid)
        self.emit([uid], lambda u: {"type": "chat", "chat": self.group_view(group, u)})

    def clear(self, group, uid):
        group.cleared.put(uid, self.last_seq(group))
        self.mark_read(group, uid)
        self.emit([uid], {"type": "chatCleared", "groupId": group.id})
        self.emit([uid], lambda u: {"type": "chat", "chat": self.group_view(group, u)})

    # ---------- What people see ----------

    def message_view(self, m, uid):
        group = self.groups[m.groupId]
        r = group.chat.get(m.replyTo) if m.replyTo else None
        view = {
            "id": m.id,
            "seq": m.seq,
            "groupId": m.groupId,
            "senderId": m.senderId,
            "senderName": self.users[m.senderId].username,
            "text": m.text,
            "sentAt": m.sentAt,
            "kind": m.kind,
            "clientId": m.clientId,
            "media": m.media,
            "spotId": m.spotId,
            "pollId": m.pollId,
            "question": m.question,
            "votes": dict(m.votes.items()),
            "forwarded": m.forwarded,
            "editedAt": m.editedAt,
            "deleted": m.deleted,
            "reactions": dict(sorted(m.reactions.items())),
            "starred": uid in m.stars,
            "replyTo": None,
        }
        if r:
            view["replyTo"] = {
                "id": r.id,
                "senderId": r.senderId,
                "senderName": self.users[r.senderId].username,
                "text": r.text or (r.question or {}).get("text", ""),
                "kind": r.kind,
                "deleted": r.deleted,
                "spotId": r.spotId,
            }
        return view

    def history(self, group, uid, before=None):
        rows, cursor = group.chat.page(before)
        shown = [self.message_view(m, uid) for m in rows if self.visible(group, m, uid)]
        if rows and rows[0].seq <= self.floor(group, uid) + 1:
            cursor = None
        return shown, cursor

    def group_view(self, g, uid):
        active = self.active(g)
        members = sorted(g.memberIds, key=lambda u: int(u[1:]))
        last, unread = None, 0
        read = g.read.get(uid, 0)
        for m in g.chat.newest():
            if m.seq <= self.floor(g, uid) or (last and m.seq <= read):
                break
            if uid in m.hidden:
                continue
            last = last or m
            if m.seq > read and m.senderId != uid and m.kind != "system" and not m.deleted:
                unread += 1
        view = {
            "id": g.id,
            "kind": g.kind,
            "name": g.name,
            "description": g.description,
            "photoId": g.photoId,
            "createdBy": g.createdBy,
            "adminIds": sorted(g.admins),
            "memberIds": members,
            "members": [self.person(u) for u in members],
            "openPollId": active.id if active else None,
            "invite": g.invite,
            "receipts": {u: self.receipt(g, u) for u in members},
            "lastMessage": self.message_view(last, uid) if last else None,
            "unread": unread,
            "invited": [
                {"id": a["id"], "username": self.users[a["toId"]].username, "fromId": a["fromId"]}
                for a in self.asks_with(g.id)
            ],
            "muted": uid in g.muted,
            "pinned": uid in g.pinned,
            "archived": uid in g.archived,
        }
        if g.kind == "direct":
            other = self.users[next(u for u in members if u != uid)]
            view.update(name=other.username, photoId=other.photoId, peerId=other.id)
        return view
