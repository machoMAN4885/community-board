"""API 입력/출력 형식."""
from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_serializer

from .models import MeetupStatus, RetroResult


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


class Bootstrap(BaseModel):
    members: list[MemberOut]
    push_public_key: str


# ---- 캘린더 ----
class ScheduleCreate(BaseModel):
    title: str = Field(min_length=1, max_length=60)
    date: date
    time: Optional[str] = Field(default=None, max_length=5)  # "HH:MM"
    member_id: Optional[str] = None  # None이면 전체 일정


class ScheduleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    date: date
    time: Optional[str]
    member_id: Optional[str]
    created_by: str
    meetup_id: Optional[int]


# ---- 모이자 ----
class MeetupCreate(BaseModel):
    title: str = Field(min_length=1, max_length=60)
    memo: str = Field(default="", max_length=200)
    proposed_date: Optional[date] = None


class MeetupConfirm(BaseModel):
    proposed_date: date


class MeetupOut(BaseModel):
    id: int
    title: str
    memo: str
    proposed_date: Optional[date]
    status: MeetupStatus
    proposer_id: str
    joined: list[str]


# ---- 모임 소감 ----
class RetroEntryIn(BaseModel):
    result: RetroResult
    comment: str = Field(default="", max_length=120)


class RetroEntryOut(BaseModel):
    member_id: str
    result: RetroResult
    comment: str


class RetroMeetupOut(BaseModel):
    meetup_id: int
    meetup_title: str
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
