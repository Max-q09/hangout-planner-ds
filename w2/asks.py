"""Invitations to one person, by username. Repository mixes this in.

Nobody lands in a chat or a group without saying yes. An invite link is separate: the
person who opens one has already chosen to join.
"""

import secrets

from structures import HashSet

from .errors import ConflictError, InvalidInputError, NotFoundError


class Asks:
    # ---------- Index: user or group ID to the invitations that involve it ----------

    def keep_ask(self, ask):
        self.asks.put(ask["id"], ask)
        for key in (ask["fromId"], ask["toId"], ask["groupId"]):
            if key:
                if key not in self.asked:
                    self.asked.put(key, HashSet())
                self.asked[key].add(ask["id"])

    def drop_ask(self, ask):
        self.asks.remove(ask["id"])
        for key in (ask["fromId"], ask["toId"], ask["groupId"]):
            if key:
                self.asked[key].remove(ask["id"])

    def asks_with(self, key):
        found = [self.asks[i] for i in self.asked.get(key, ())]
        return sorted(found, key=lambda a: (a["sentAt"], a["id"]))

    # ---------- Changes ----------

    def ask(self, uid, username, gid, at):
        """Invite someone. Returns the chat instead if there is nothing to wait for."""
        other = self.names.get(username.casefold())
        if other is None:
            raise NotFoundError("Unknown username", code="unknown_username")
        if other == uid:
            raise InvalidInputError("Type someone else's username")
        if gid is None:
            chat = self.direct_with(uid, other)
            if chat:
                return chat
            theirs = next((a for a in self.asks_with(uid) if self.asks_same(a, other, uid, None)), None)
            if theirs:
                return self.accept_ask(uid, theirs["id"])
        else:
            group = self.member_group(gid, uid)
            self.needs_group(group)
            if other in group.memberIds:
                raise ConflictError("Already in the group", code="duplicate_member")
        for a in self.asks_with(other):
            # One invitation to a group is enough, whoever sent it.
            if self.asks_same(a, a["fromId"] if gid else uid, other, gid):
                raise ConflictError("Already invited", code="already_invited")
        ask = {
            "id": "i" + secrets.token_hex(6),
            "fromId": uid,
            "toId": other,
            "groupId": gid,
            "sentAt": at,
        }
        self.keep_ask(ask)
        self.asks_changed(ask)
        return None

    @staticmethod
    def asks_same(ask, sender, to, gid):
        return ask["fromId"] == sender and ask["toId"] == to and ask["groupId"] == gid

    def find_ask(self, ask_id):
        ask = self.asks.get(ask_id)
        if ask is None:
            raise NotFoundError("That invite is no longer open", code="ask_not_found")
        return ask

    def accept_ask(self, uid, ask_id):
        ask = self.find_ask(ask_id)
        if ask["toId"] != uid:
            raise NotFoundError("That invite is no longer open", code="ask_not_found")
        self.drop_ask(ask)
        self.asks_changed(ask)
        if ask["groupId"] is None:
            return self.direct(ask["fromId"], uid)
        group, me, host = self.groups[ask["groupId"]], self.users[uid], self.users[ask["fromId"]]
        self.add_member(group, me.username)
        self.welcome(group, uid, f"{me.username} joined. {host.username} invited them")
        return group

    def decline_ask(self, uid, ask_id):
        """The person invited says no, or the sender takes it back."""
        ask = self.find_ask(ask_id)
        if uid not in (ask["fromId"], ask["toId"]):
            raise NotFoundError("That invite is no longer open", code="ask_not_found")
        self.drop_ask(ask)
        self.asks_changed(ask)

    def clear_asks(self, group, uid):
        """Someone joined or left, so invitations to them or from them are out of date."""
        for ask in self.asks_with(group.id):
            if uid in (ask["fromId"], ask["toId"]) or not group.memberIds:
                self.drop_ask(ask)
                self.asks_changed(ask)

    # ---------- Views ----------

    def asks_changed(self, ask):
        self.emit(
            [ask["fromId"], ask["toId"]],
            lambda u: {"type": "asks", "asks": self.asks_view(u)},
        )
        group = self.groups.get(ask["groupId"])
        if group and group.memberIds:
            self.chat_changed(group)

    def asks_view(self, uid):
        return [self.ask_view(a) for a in self.asks_with(uid)]

    def ask_view(self, ask):
        group = self.groups.get(ask["groupId"])
        return {
            **ask,
            "fromName": self.users[ask["fromId"]].username,
            "toName": self.users[ask["toId"]].username,
            "groupName": group.name if group else None,
        }
