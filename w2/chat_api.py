"""Chat routes: people, direct chats, message actions, media and the live event stream."""

import asyncio
from dataclasses import asdict

from fastapi import Depends, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, StreamingResponse

from .errors import ApiError, InvalidInputError
from .media import FILE, MAX_BYTES, TooLarge, sniff
from .messaging import now
from .models import (
    Admin,
    Ask,
    ChatPrefs,
    EditText,
    GroupEdit,
    Profile,
    React,
    ReadUpTo,
    Star,
    Vote,
)

HEARTBEAT = 15


def add_chat_routes(app, current):
    who = Depends(current)

    def repo():
        return app.state.repo

    # ---------- Live updates ----------

    @app.get("/events", tags=["Live"])
    async def events(uid: str = who):
        """Server-sent events. Each data line is one JSON event for this user."""
        db = repo()

        async def body():
            loop = asyncio.get_running_loop()
            stream = db.hub.open(uid)
            try:
                try:
                    await run_in_threadpool(db.came_online, uid)
                except (ApiError, OSError):
                    pass  # Receipts could not be saved. Messages can still flow.
                yield 'data: {"type":"ready"}\n\n'
                while True:
                    try:
                        data = await asyncio.wait_for(stream.queue.get(), HEARTBEAT)
                    except TimeoutError:
                        yield ": still here\n\n"
                        continue
                    if data is None:
                        return
                    yield f"data: {data}\n\n"
            finally:
                if db.hub.close(uid, stream):
                    # This task may be cancelled already, so hand the rest to a thread.
                    loop.run_in_executor(None, db.went_offline, uid)

        return StreamingResponse(
            body(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    @app.post("/groups/{gid}/typing", status_code=204, tags=["Live"])
    def typing(gid: str, uid: str = who):
        db = repo()
        with db.lock:
            for other in db.member_group(gid, uid).memberIds:
                if other != uid:
                    db.hub.push(other, {"type": "typing", "groupId": gid, "userId": uid})
        return Response(status_code=204)

    # ---------- People ----------

    @app.get("/users", tags=["People"])
    def people(q: str = "", uid: str = who):
        db = repo()
        with db.lock:
            return db.find_people(uid, q)

    @app.patch("/users/me", tags=["People"])
    def edit_me(body: Profile, uid: str = who):
        db = repo()
        with db.transaction():
            return asdict(db.edit_profile(uid, body))

    @app.get("/users/{other}/common-groups", tags=["People"])
    def common(other: str, uid: str = who):
        db = repo()
        with db.lock:
            return db.common_groups(uid, other)

    # ---------- Chats ----------

    @app.get("/asks", tags=["Invites"])
    def asks(uid: str = who):
        """Invites you sent or received that nobody has answered."""
        db = repo()
        with db.lock:
            return db.asks_view(uid)

    @app.post("/asks", tags=["Invites"])
    def ask(body: Ask, uid: str = who):
        """Invite a username to chat, or to a group. chat is set if one is already open."""
        db = repo()
        with db.transaction():
            chat = db.ask(uid, body.username, body.groupId, now())
            return {"chat": db.group_view(chat, uid) if chat else None}

    @app.post("/asks/{ask_id}/accept", tags=["Invites"])
    def accept(ask_id: str, uid: str = who):
        db = repo()
        with db.transaction():
            return db.group_view(db.accept_ask(uid, ask_id), uid)

    @app.delete("/asks/{ask_id}", status_code=204, tags=["Invites"])
    def decline(ask_id: str, uid: str = who):
        db = repo()
        with db.transaction():
            db.decline_ask(uid, ask_id)
        return Response(status_code=204)

    @app.patch("/groups/{gid}", tags=["Groups"])
    def edit_group(gid: str, body: GroupEdit, uid: str = who):
        db = repo()
        with db.transaction():
            g = db.member_group(gid, uid)
            db.edit_group(g, uid, body)
            return db.group_view(g, uid)

    @app.delete("/groups/{gid}/members/{target}", tags=["Groups"])
    def remove_member(gid: str, target: str, uid: str = who):
        db = repo()
        with db.transaction():
            g = db.member_group(gid, uid)
            if target == uid:
                raise InvalidInputError("Leave the group instead")
            db.depart(g, uid, target)
            return db.group_view(g, uid)

    @app.put("/groups/{gid}/admins/{target}", tags=["Groups"])
    def set_admin(gid: str, target: str, body: Admin, uid: str = who):
        db = repo()
        with db.transaction():
            g = db.member_group(gid, uid)
            db.set_admin(g, uid, target, body.admin)
            return db.group_view(g, uid)

    @app.post("/groups/{gid}/invite", tags=["Groups"])
    def invite(gid: str, reset: bool = False, uid: str = who):
        db = repo()
        with db.transaction():
            return {"code": db.invite(db.member_group(gid, uid), uid, reset)}

    @app.get("/invites/{code}", tags=["Groups"])
    def invitation(code: str, uid: str = who):
        db = repo()
        with db.lock:
            g = db.by_invite(code)
            return {
                "id": g.id,
                "name": g.name,
                "members": len(g.memberIds),
                "joined": uid in g.memberIds,
            }

    @app.post("/invites/{code}", tags=["Groups"])
    def join(code: str, uid: str = who):
        db = repo()
        with db.transaction():
            return db.group_view(db.join(uid, code), uid)

    @app.patch("/groups/{gid}/prefs", tags=["Chats"])
    def prefs(gid: str, body: ChatPrefs, uid: str = who):
        db = repo()
        with db.transaction():
            g = db.member_group(gid, uid)
            db.set_prefs(g, uid, body)
            return db.group_view(g, uid)

    @app.post("/groups/{gid}/read", status_code=204, tags=["Chats"])
    def read(gid: str, body: ReadUpTo | None = None, uid: str = who):
        db = repo()
        with db.transaction():
            db.mark_read(db.member_group(gid, uid), uid, body and body.messageId)
        return Response(status_code=204)

    @app.post("/groups/{gid}/clear", status_code=204, tags=["Chats"])
    def clear(gid: str, uid: str = who):
        db = repo()
        with db.transaction():
            db.clear(db.member_group(gid, uid), uid)
        return Response(status_code=204)

    # ---------- Messages ----------

    @app.patch("/groups/{gid}/messages/{mid}", tags=["Messages"])
    def edit_message(gid: str, mid: str, body: EditText, uid: str = who):
        db = repo()
        with db.transaction():
            m = db.edit_message(db.member_group(gid, uid), uid, mid, body.text)
            return db.message_view(m, uid)

    @app.delete("/groups/{gid}/messages/{mid}", status_code=204, tags=["Messages"])
    def delete_message(gid: str, mid: str, everyone: bool = False, uid: str = who):
        db = repo()
        with db.transaction():
            db.delete_message(db.member_group(gid, uid), uid, mid, everyone)
        return Response(status_code=204)

    @app.put("/groups/{gid}/messages/{mid}/reaction", tags=["Messages"])
    def react(gid: str, mid: str, body: React, uid: str = who):
        db = repo()
        with db.transaction():
            m = db.react(db.member_group(gid, uid), uid, mid, body.emoji)
            return db.message_view(m, uid)

    @app.put("/groups/{gid}/messages/{mid}/star", tags=["Messages"])
    def star(gid: str, mid: str, body: Star, uid: str = who):
        db = repo()
        with db.transaction():
            m = db.star(db.member_group(gid, uid), uid, mid, body.starred)
            return db.message_view(m, uid)

    @app.put("/groups/{gid}/messages/{mid}/vote", tags=["Messages"])
    def vote(gid: str, mid: str, body: Vote, uid: str = who):
        db = repo()
        with db.transaction():
            m = db.vote(db.member_group(gid, uid), uid, mid, body.options)
            return db.message_view(m, uid)

    @app.get("/search", tags=["Messages"])
    def search(q: str = "", starred: bool = False, uid: str = who):
        db = repo()
        if not starred and not q.strip():
            return []
        with db.lock:
            return db.search(uid, q, starred)

    # ---------- Media ----------

    @app.get("/groups/{gid}/media", tags=["Media"])
    def gallery(gid: str, uid: str = who):
        db = repo()
        with db.lock:
            return db.shared_media(db.member_group(gid, uid), uid)

    @app.post("/media", status_code=201, tags=["Media"])
    async def upload(request: Request, uid: str = who):
        """The request body is the file itself. Send the message separately with its id."""
        data = bytearray()
        async for chunk in request.stream():
            data += chunk
            if len(data) > MAX_BYTES:
                raise TooLarge("Files can be up to 10 MB")
        if not data:
            raise InvalidInputError("That file is empty")

        def save():
            db = repo()
            media_id = db.files.write(data)
            try:
                with db.transaction():
                    return db.add_media(uid, media_id, sniff(bytes(data[:16])), len(data))
            except Exception:
                db.files.remove(media_id)
                raise

        return await run_in_threadpool(save)

    @app.get("/media/{media_id}", tags=["Media"])
    def download(media_id: str, uid: str = who):
        db = repo()
        with db.lock:
            record = db.get_media(uid, media_id)
        headers = {
            "Cache-Control": "private, max-age=31536000, immutable",
            "X-Content-Type-Options": "nosniff",
        }
        if record["type"] == FILE:
            headers["Content-Disposition"] = "attachment"
        return FileResponse(
            db.files.fetch(media_id), media_type=record["type"], headers=headers
        )
