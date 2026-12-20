"""Input validation, stored records and shared W2/W3 contracts."""

from dataclasses import dataclass, field
from datetime import date as CalendarDate
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    field_validator,
    model_validator,
)

from .structures import ChatHistory, HashMap, HashSet, Slots

NodeId = Annotated[StrictInt, Field(ge=0)]
Activity = Literal["cafe", "movie", "park", "gaming", "food", "shopping"]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, frozen=True)


class Member(Body):
    username: str = Field(pattern=r"^[A-Za-z0-9_]{1,32}$")


class Signup(Member):
    homeNodeId: NodeId


class NewGroup(Body):
    name: str = Field(min_length=1, max_length=80)


class Send(Body):
    text: str = Field(min_length=1, max_length=2000)


class Start(Body):
    date: CalendarDate

    @field_validator("date", mode="before")
    @classmethod
    def iso_date(cls, value):
        if (
            not isinstance(value, str)
            or len(value) != 10
            or value[4] != "-"
            or value[7] != "-"
        ):
            raise ValueError("Use YYYY-MM-DD")
        return value


class Answer(Body):
    slots: StrictInt = Field(ge=0, le=Slots.FULL)
    activities: list[Activity] = Field(min_length=1, max_length=6)
    budgetMax: StrictInt = Field(ge=0, le=2**31 - 1)
    homeNodeId: NodeId | None = None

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


@dataclass(frozen=True)
class Message:
    id: str
    groupId: str
    senderId: str
    text: str
    sentAt: str


@dataclass
class Group:
    id: str
    name: str
    createdBy: str
    memberIds: HashSet = field(default_factory=HashSet)
    chat: ChatHistory = field(default_factory=ChatHistory)
    pollIds: list = field(default_factory=list)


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
