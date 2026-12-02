"""API 입력/출력 형식."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_serializer

from .models import RequestStatus, RequestType, RetroResult


class UTCModel(BaseModel):
    """DB의 naive UTC 시간을 'Z'를 붙여 내보냄 → 브라우저가 한국 시간으로 바꿔 보여줌."""

    @field_serializer("*", when_used="json", check_fields=False)
    def _utc(self, v):
        if isinstance(v, datetime) and v.tzinfo is None:
            return v.isoformat() + "Z"
        return v


# ---- 공통 ----
class MemberOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    color: str


class LocationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str


class Bootstrap(BaseModel):
    members: list[MemberOut]
    locations: list[LocationOut]
    push_public_key: str


# ---- 장보기 ----
class RequestCreate(BaseModel):
    item: str = Field(min_length=1, max_length=60)
    location_id: int
    type: RequestType


class RequestOut(UTCModel):
    id: int
    item: str
    location_id: int
    type: RequestType
    status: RequestStatus
    requester_id: str
    assignee_id: Optional[str]
    created_at: datetime
    completed_at: Optional[datetime]


# ---- 목표 ----
class GoalCreate(BaseModel):
    year: int = Field(ge=2000, le=2100)
    month: int = Field(ge=1, le=12)
    title: str = Field(min_length=1, max_length=80)
    yearly_title: str = Field(default="", max_length=80)


class GoalUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=80)
    progress: Optional[int] = Field(default=None, ge=0, le=100)
    memo: Optional[str] = Field(default=None, max_length=120)


class GoalOut(BaseModel):
    id: int
    member_id: str
    year: int
    month: int
    title: str
    yearly_title: str
    progress: int
    memo: str
    cheers: list[str]


class CheerOut(BaseModel):
    cheered: bool
    count: int


# ---- 회고 ----
class RetroStart(BaseModel):
    year: int
    month: int = Field(ge=1, le=12)


class RetroEntryIn(BaseModel):
    member_id: str
    result: RetroResult
    comment: str = Field(default="", max_length=120)


class RetroSave(BaseModel):
    year: int
    month: int = Field(ge=1, le=12)
    entries: list[RetroEntryIn] = Field(min_length=1)


class RetroEntryOut(BaseModel):
    member_id: str
    goal_title: str
    result: RetroResult
    comment: str


class RetroMonthOut(BaseModel):
    year: int
    month: int
    entries: list[RetroEntryOut]


# ---- 이벤트 ----
class EventOut(UTCModel):
    id: int
    name: str
    actor_id: str
    payload: dict
    recipients: list[str]
    created_at: datetime
    delivered_at: Optional[datetime]


# ---- 푸시 ----
class PushKeys(BaseModel):
    p256dh: str
    auth: str


class PushSubscribeIn(BaseModel):
    endpoint: str
    keys: PushKeys
