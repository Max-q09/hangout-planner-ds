"""Combined W2 + W3 application. Run from the repo root with uvicorn w2.api:app."""

import os
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path

from fastapi import Depends, FastAPI, Query, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import ValidationError

from .chat_api import add_chat_routes
from .engines import selected_mode
from .errors import ApiError, InvalidInputError
from .models import (
    AlternateEdit,
    Answer,
    CloseOptions,
    Edit,
    Login,
    NewGroup,
    PlanChoice,
    PlanVote,
    Rsvp,
    Send,
    Signup,
    Start,
)
from .passwords import Guesses, WrongLogin, hash_password, matches
from .repository import Forbidden, Repository, default_path, identity
from .storage import StateMoved


class Unauthorized(ApiError):
    code, http_status = "unauthorized", 401


def open_repository(path, mode):
    """An explicit path always means a local file. Otherwise use Supabase if it is set up."""
    from . import supabase

    found = None if path else supabase.configured()
    path = path or default_path(mode)
    if not found:
        return Repository(path, mode)
    print("Saving to Supabase", flush=True)
    link = supabase.Supabase(*found)
    return Repository(
        path, mode, supabase.SupabaseState(link), supabase.SupabaseMedia(Path(path), link)
    )


def create_app(path=None, mode=None):
    mode = mode or selected_mode()

    @asynccontextmanager
    async def lifespan(app):
        app.state.repo = open_repository(path, mode)
        try:
            yield
        finally:
            try:
                app.state.repo.save_state()
            except StateMoved:
                pass  # The new server has taken over. Only last-seen times were unsaved.

    app = FastAPI(
        title="Bengaluru Hangout Planner",
        version="1.0.0",
        lifespan=lifespan,
        description="Synthetic city. Sign up via POST /users or sign in via POST /sessions, then paste token into Authorize.",
    )
    origins = os.getenv("W2_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in origins.split(",")],
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    if mode == "planner":
        from planner.errors import PlannerError
        from planner.service import error_response

        @app.exception_handler(PlannerError)
        async def planner_error(_, exc):
            status, payload = error_response(exc)
            return JSONResponse(payload, status_code=status)

    @app.exception_handler(ApiError)
    async def domain_error(_, exc):
        status = exc.http_status
        payload = {"error": {"code": exc.code, "message": str(exc)}}
        return JSONResponse(
            payload,
            status_code=status,
            headers={"WWW-Authenticate": "Bearer"} if status == 401 else None,
        )

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_, exc):
        issue = exc.errors()[0]
        field = ".".join(str(i) for i in issue["loc"])
        return await domain_error(None, InvalidInputError(f"{field} – {issue['msg']}"))

    @app.exception_handler(OSError)
    async def save_error(_, exc):
        return JSONResponse(
            {
                "error": {
                    "code": "storage_unavailable",
                    "message": "State could not be saved. Retry later.",
                }
            },
            503,
        )

    bearer = HTTPBearer(auto_error=False)

    token_dependency = Depends(bearer)

    def current(credentials: HTTPAuthorizationCredentials | None = token_dependency):
        db = app.state.repo
        with db.lock:
            uid = (
                db.tokens.get(identity(credentials.credentials))
                if credentials
                else None
            )
        if not uid:
            raise Unauthorized("Sign in first")
        return uid

    @app.get("/health", tags=["Setup"])
    def health():
        return {"status": "ok", "engine": mode, "city": "Bengaluru", "synthetic": True}

    @app.get("/map", tags=["W3"])
    def city_map():
        return app.state.repo.engine.map

    @app.get("/spots", tags=["W3"])
    def spots(tag: str | None = None):
        engine = app.state.repo.engine
        if tag is None:
            return engine.map["spots"]
        if tag not in engine.tags:
            raise InvalidInputError("Unknown activity")
        return [engine.spots[i] for i in sorted(engine.tags[tag])]

    @app.get("/routes", tags=["W3"])
    def route(source: int = Query(alias="from", ge=0), to: int = Query(ge=0)):
        return app.state.repo.engine.route(source, to)

    @app.post("/users", status_code=201, tags=["Setup"])
    def signup(body: Signup, response: Response):
        db = app.state.repo
        with db.lock:
            db.check_home(body.homeNodeId)
            db.check_username(body.username)
        # Hashing is slow on purpose, so nobody else should have to wait for it.
        hashed = hash_password(body.password)
        with db.transaction():
            user, token = db.signup(body.username, body.homeNodeId, hashed)
            response.headers["Cache-Control"] = "no-store"
            return {**asdict(user), "token": token}

    guesses = Guesses()

    @app.post("/sessions", status_code=201, tags=["Setup"])
    def sign_in(body: Login, response: Response):
        db = app.state.repo
        with db.lock:
            uid = db.names.get(body.username.casefold())
            saved = db.passwords.get(uid) if uid else None
        if saved:
            guesses.start(uid)
        if not saved or not matches(body.password, saved):
            raise WrongLogin("Wrong username or password")
        guesses.right(uid)
        with db.transaction():
            response.headers["Cache-Control"] = "no-store"
            return {**asdict(db.users[uid]), "token": db.sign_in(uid)}

    @app.delete("/sessions", status_code=204, tags=["Setup"])
    def sign_out(
        uid: str = Depends(current),
        credentials: HTTPAuthorizationCredentials = token_dependency,
    ):
        db = app.state.repo
        with db.transaction():
            db.tokens.remove(identity(credentials.credentials))

    @app.get("/users/me", tags=["Setup"])
    def me(uid: str = Depends(current)):
        db = app.state.repo
        with db.lock:
            return asdict(db.users[uid])

    @app.get("/groups", tags=["Groups"])
    def groups(uid: str = Depends(current)):
        db = app.state.repo
        with db.lock:
            return [db.group_view(g, uid) for g in db.groups_of(uid)]

    @app.post("/groups", status_code=201, tags=["Groups"])
    def create_group(body: NewGroup, uid: str = Depends(current)):
        db = app.state.repo
        with db.transaction():
            g = db.create_group(uid, body.name)
            db.note(g, uid, f"{db.users[uid].username} created the group")
            return db.group_view(g, uid)

    @app.get("/groups/{gid}", tags=["Groups"])
    def group(gid: str, uid: str = Depends(current)):
        db = app.state.repo
        with db.lock:
            return db.group_view(db.member_group(gid, uid), uid)

    @app.delete("/groups/{gid}/members/me", status_code=204, tags=["Groups"])
    def leave(gid: str, uid: str = Depends(current)):
        db = app.state.repo
        with db.transaction():
            db.depart(db.member_group(gid, uid), uid, uid)
        return Response(status_code=204)

    @app.get("/groups/{gid}/messages", tags=["Chat"])
    def history(gid: str, before: str | None = None, uid: str = Depends(current)):
        db = app.state.repo
        with db.lock:
            g = db.member_group(gid, uid)
            try:
                rows, cursor = db.history(g, uid, before)
            except KeyError as exc:
                raise InvalidInputError("Unknown message cursor in this group") from exc
            return {"messages": rows, "nextBefore": cursor}

    @app.post("/groups/{gid}/messages", status_code=201, tags=["Chat"])
    def send(gid: str, body: Send, uid: str = Depends(current)):
        db = app.state.repo
        with db.transaction():
            return db.message_view(db.compose(db.member_group(gid, uid), uid, body), uid)

    @app.get("/groups/{gid}/polls", tags=["Polls"])
    def polls(gid: str, uid: str = Depends(current)):
        db = app.state.repo
        with db.lock:
            g = db.member_group(gid, uid)
            return [
                db.poll_view(p, uid)
                for p in (db.polls[k] for k in reversed(g.pollIds))
                if db.sees(p, uid)
            ]

    @app.post("/groups/{gid}/polls", status_code=201, tags=["Polls"])
    def start(gid: str, body: Start, uid: str = Depends(current)):
        db = app.state.repo
        with db.transaction():
            g = db.member_group(gid, uid)
            return db.poll_view(db.start(g, uid, body.days()), uid)

    @app.get("/polls/{pid}", tags=["Polls"])
    def status(pid: str, uid: str = Depends(current)):
        db = app.state.repo
        with db.lock:
            return db.poll_view(db.access(pid, uid), uid)

    @app.post("/polls/{pid}/responses", tags=["Polls"])
    def respond(pid: str, body: Answer, uid: str = Depends(current)):
        db = app.state.repo
        with db.transaction():
            p = db.access(pid, uid)
            db.respond(p, uid, body)
            return db.poll_view(p, uid)

    @app.post("/polls/{pid}/close", tags=["Polls"])
    def close(pid: str, body: CloseOptions | None = None, uid: str = Depends(current)):
        db = app.state.repo
        with db.transaction():
            p = db.access(pid, uid)
            db.close(p, uid, bool(body and body.withoutPending))
            return db.poll_view(p, uid)

    @app.post("/polls/{pid}/reopen", tags=["Polls"])
    def reopen(pid: str, uid: str = Depends(current)):
        db = app.state.repo
        with db.transaction():
            p = db.access(pid, uid, closed=True)
            db.reopen(p, uid)
            return db.poll_view(p, uid)

    @app.post("/polls/{pid}/cancel", tags=["Polls"])
    def cancel(pid: str, uid: str = Depends(current)):
        db = app.state.repo
        with db.transaction():
            p = db.access(pid, uid)
            db.cancel(p, uid)
            return db.poll_view(p, uid)

    @app.put("/polls/{pid}/vote", tags=["Polls"])
    def vote_plan(pid: str, body: PlanVote, uid: str = Depends(current)):
        db = app.state.repo
        with db.transaction():
            p = db.access(pid, uid, closed=True)
            db.vote_plan(p, uid, body.option)
            return db.poll_view(p, uid)

    @app.post("/polls/{pid}/finalize", tags=["Polls"])
    def finalize(pid: str, body: PlanChoice | None = None, uid: str = Depends(current)):
        db = app.state.repo
        with db.transaction():
            p = db.access(pid, uid, closed=True)
            db.finalize(p, uid, body.option if body else None)
            return db.poll_view(p, uid)

    @app.put("/polls/{pid}/rsvp", tags=["Polls"])
    def rsvp(pid: str, body: Rsvp, uid: str = Depends(current)):
        db = app.state.repo
        with db.transaction():
            p = db.access(pid, uid, closed=True, final=True)
            db.rsvp(p, uid, body.status)
            return db.poll_view(p, uid)

    @app.get("/hangouts", tags=["Polls"])
    def hangouts(uid: str = Depends(current)):
        db = app.state.repo
        with db.lock:
            return db.hangouts(uid)

    @app.get("/polls/{pid}/recommendations", tags=["Polls"])
    def results(pid: str, uid: str = Depends(current)):
        db = app.state.repo
        with db.lock:
            p = db.access(pid, uid, closed=True)
            return {
                "pollId": pid,
                "commonSlots": p.common,
                "fallback": p.fallback,
                **db.engine.rank(p),
            }

    @app.get("/polls/{pid}/itinerary", tags=["W3"])
    def itinerary(pid: str, uid: str = Depends(current)):
        db = app.state.repo
        with db.lock:
            return db.engine.itinerary(db.access(pid, uid, closed=True, final=True))

    @app.patch("/polls/{pid}/itinerary", tags=["W3"])
    def edit(pid: str, body: Edit | AlternateEdit, uid: str = Depends(current)):
        db = app.state.repo
        with db.transaction():
            p = db.access(pid, uid, closed=True, final=True)
            if db.editor(p) != uid:
                raise Forbidden("Only the designated editor may edit this itinerary")
            try:
                ops = body.ops if isinstance(body, Edit) else [body.canonical()]
            except ValidationError as exc:
                raise InvalidInputError("Invalid itinerary operation") from exc
            plan = db.engine.edit(p, [op.model_dump() for op in ops])
            db.poll_changed(p)
            return plan

    add_chat_routes(app, current)
    return app


app = create_app()
