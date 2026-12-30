"""Input validation, stored records and shared W2/W3 contracts."""

from dataclasses import dataclass, field
from datetime import date as CalendarDate
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StringConstraints,
    field_validator,
    model_validator,
)

from structures import HashMap, HashSet, Slots

from .chat_history import ChatHistory

NodeId = Annotated[StrictInt, Field(ge=0)]
Activity = Literal["cafe", "movie", "park", "gaming", "food", "shopping"]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, frozen=True)


class Member(Body):
    username: str = Field(pattern=r"^[A-Za-z0-9_]{1,32}$")


# Spaces in a password count, so they are kept.
Password = Annotated[
    str, StringConstraints(min_length=8, max_length=128, strip_whitespace=False)
]


class Signup(Member):
    homeNodeId: NodeId
    password: Password


class Login(Member):
    password: Annotated[str, StringConstraints(max_length=128, strip_whitespace=False)]


class NewGroup(Body):
    name: str = Field(min_length=1, max_length=80)


class Question(Body):
    """A quick one-question vote inside a chat. Hangout polls are separate."""

    text: str = Field(min_length=1, max_length=200)
    options: list[Annotated[str, Field(min_length=1, max_length=80)]] = Field(
        min_length=2, max_length=8
    )
    multi: bool = False

    @field_validator("options")
    @classmethod
    def distinct(cls, options):
        if len(HashSet(o.casefold() for o in options)) != len(options):
            raise ValueError("Write each option only once")
        return options


class Send(Body):
    """One message. text is the whole message, or a caption for what is attached."""

    text: str = Field(default="", max_length=2000)
    # Chosen by the sender's device. Resending the same one returns the first message.
    clientId: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{8,64}$")
    replyTo: str | None = Field(default=None, max_length=40)
    forwardOf: str | None = Field(default=None, max_length=40)
    mediaId: str | None = Field(default=None, max_length=64)
    fileName: str | None = Field(default=None, max_length=160)
    width: StrictInt | None = Field(default=None, ge=1, le=20000)
    height: StrictInt | None = Field(default=None, ge=1, le=20000)
    seconds: StrictInt | None = Field(default=None, ge=0, le=3600)
    spotId: NodeId | None = None
    question: Question | None = None

    @model_validator(mode="after")
    def one_thing(self):
        parts = [self.forwardOf, self.mediaId, self.spotId, self.question]
        attached = sum(p is not None for p in parts)
        if attached > 1:
            raise ValueError("Attach one thing per message")
        if not attached and not self.text:
            raise ValueError("Write a message or attach something")
        return self


class EditText(Body):
    text: str = Field(min_length=1, max_length=2000)


class React(Body):
    emoji: str | None = Field(default=None, min_length=1, max_length=16)


class Star(Body):
    starred: bool


class Vote(Body):
    options: list[Annotated[StrictInt, Field(ge=0, le=7)]] = Field(max_length=8)


class ReadUpTo(Body):
    messageId: str | None = Field(default=None, max_length=40)


class Profile(Body):
    about: str | None = Field(default=None, max_length=140)
    photoId: str | None = Field(default=None, max_length=64)
    homeNodeId: NodeId | None = None


class GroupEdit(Body):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    photoId: str | None = Field(default=None, max_length=64)


class Admin(Body):
    admin: bool


class ChatPrefs(Body):
    muted: bool | None = None
    pinned: bool | None = None
    archived: bool | None = None


class PlanVote(Body):
    # Position in the poll's options, or null to take a vote back.
    option: Annotated[StrictInt, Field(ge=0, le=9)] | None


class PlanChoice(Body):
    # Only needed when several plans share the lead.
    option: Annotated[StrictInt, Field(ge=0, le=9)] | None = None


class Ask(Member):
    """Ask someone to chat, or to join a group."""

    groupId: str | None = Field(default=None, max_length=20)


class CloseOptions(Body):
    # Plan with the people who answered, leaving out everyone still pending.
    withoutPending: bool = False


class Rsvp(Body):
    status: Literal["going", "maybe", "no"]


def strict_day(value):
    if (
        not isinstance(value, str)
        or len(value) != 10
        or value[4] != "-"
        or value[7] != "-"
    ):
        raise ValueError("Use YYYY-MM-DD")
    return value


class Start(Body):
    """One day (date) or several candidate days (dates, at most a week of them)."""

    date: CalendarDate | None = None
    dates: list[CalendarDate] | None = Field(default=None, min_length=1, max_length=7)

    @field_validator("date", mode="before")
    @classmethod
    def iso_date(cls, value):
        return value if value is None else strict_day(value)

    @field_validator("dates", mode="before")
    @classmethod
    def iso_dates(cls, values):
        if values is None:
            return values
        if not isinstance(values, list):
            raise ValueError("Use a list of YYYY-MM-DD days")
        return [strict_day(v) for v in values]

    @model_validator(mode="after")
    def one_form(self):
        if (self.date is None) == (self.dates is None):
            raise ValueError("Send either date or dates")
        return self

    def days(self):
        found = sorted({d.isoformat() for d in (self.dates or [self.date])})
        return found


class Answer(Body):
    slots: StrictInt = Field(ge=0, le=Slots.FULL)
    activities: list[Activity] = Field(min_length=1, max_length=6)
    budgetMax: StrictInt = Field(ge=0, le=2**31 - 1)
    homeNodeId: NodeId | None = None
    # Days the member can make, chosen from the poll's days. Missing means every day.
    days: list[str] | None = Field(default=None, max_length=7)
    # How long the member wants to hang out, in half-hours (4 = 2 hours). Missing means no preference.
    durationSlots: StrictInt | None = Field(default=None, ge=4, le=16)

    @field_validator("days")
    @classmethod
    def valid_days(cls, days):
        if days is None:
            return days
        for day in days:
            CalendarDate.fromisoformat(strict_day(day))
        if len(set(days)) != len(days):
            raise ValueError("Choose each day only once")
        return sorted(days)

    @field_validator("activities")
    @classmethod
    def unique_tags(cls, tags):
        if len(HashSet(tags)) != len(tags):
            raise ValueError("Choose each activity only once")
        return tags


class Op(Body):
    op: Literal["move", "remove"]
    spotId: NodeId
    beforeSpotId: NodeId | None = None

    @model_validator(mode="after")
    def valid_target(self):
        if self.op == "remove" and self.beforeSpotId is not None:
            raise ValueError("Remove does not take a target")
        return self


class Edit(Body):
    ops: list[Op] = Field(min_length=1, max_length=20)


class AlternateEdit(Body):
    op: Literal["move_before", "remove"]
    spotId: NodeId
    before: NodeId | None = None

    def canonical(self):
        return Op(
            op="move" if self.op == "move_before" else "remove",
            spotId=self.spotId,
            beforeSpotId=self.before,
        )


@dataclass(frozen=True)
class User:
    id: str
    username: str
    homeNodeId: int
    about: str = ""
    photoId: str | None = None


def small_map():
    return HashMap(2)


@dataclass
class Message:
    id: str
    groupId: str
    senderId: str
    text: str
    sentAt: str
    # text, image, audio, file, spot, poll, hangout, plan or system
    kind: str = "text"
    clientId: str | None = None
    replyTo: str | None = None
    media: dict | None = None
    spotId: int | None = None
    pollId: str | None = None
    question: dict | None = None
    forwarded: bool = False
    editedAt: str | None = None
    deleted: bool = False
    reactions: HashMap = field(default_factory=small_map)
    votes: HashMap = field(default_factory=small_map)
    stars: HashMap = field(default_factory=small_map)
    hidden: HashMap = field(default_factory=small_map)

    @property
    def seq(self):
        """Position in the chat, from 1. Receipts are stored as the last one reached."""
        return int(self.id.rsplit("-m", 1)[1])


@dataclass
class Group:
    """Any chat. A direct chat is a group of exactly two with no name of its own."""

    id: str
    name: str
    createdBy: str
    memberIds: HashSet = field(default_factory=HashSet)
    chat: ChatHistory = field(default_factory=ChatHistory)
    pollIds: list = field(default_factory=list)
    kind: str = "group"
    description: str = ""
    photoId: str | None = None
    invite: str | None = None
    admins: HashSet = field(default_factory=HashSet)
    # userId to message position
    joined: HashMap = field(default_factory=HashMap)
    read: HashMap = field(default_factory=HashMap)
    delivered: HashMap = field(default_factory=HashMap)
    cleared: HashMap = field(default_factory=HashMap)
    muted: HashSet = field(default_factory=HashSet)
    pinned: HashSet = field(default_factory=HashSet)
    archived: HashSet = field(default_factory=HashSet)


@dataclass
class Poll:
    id: str
    groupId: str
    createdBy: str
    date: str
    status: str = "open"
    responses: HashMap = field(default_factory=HashMap)
    common: list = field(default_factory=list)
    fallback: dict | None = None
    # Every day the creator offered. date is the first until the poll closes, then the day picked.
    dates: list = field(default_factory=list)
    # Shortest hangout anyone asked for, in half-hours. None if nobody said.
    duration: int | None = None
    # Members left out because the creator planned without waiting for them.
    skipped: list = field(default_factory=list)
    # userId to going, maybe or no, once there is a plan.
    rsvps: HashMap = field(default_factory=HashMap)
    # The half-hours the plan uses, or None if there is no plan.
    window: tuple | None = None
    # Members who answered, but whose answers the majority's plan can't fit.
    leftOut: list = field(default_factory=list)
    # The plans to choose from. Until one is chosen, the fields above describe the first.
    options: list = field(default_factory=list)
    # userId to the position of the plan they voted for.
    votes: HashMap = field(default_factory=HashMap)
    # Position of the plan the group chose, or None.
    chosen: int | None = None

    @property
    def coming(self):
        """The answers the plan is made from."""
        return answers_without(self.responses, self.leftOut)

    @property
    def voting(self):
        return self.status == "closed" and len(self.options) > 1 and self.chosen is None


def answers_without(responses, people):
    kept = HashMap()
    for uid, answer in responses.items():
        if uid not in people:
            kept.put(uid, answer)
    return kept
