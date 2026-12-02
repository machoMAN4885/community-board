"""DB 테이블 정의. 기획서(v1.0) 6장 데이터 초안과 같은 구조."""
from datetime import date, datetime, timezone
from enum import Enum
from typing import Optional

from sqlmodel import JSON, Column, Field, SQLModel, UniqueConstraint


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class MeetupStatus(str, Enum):
    proposing = "proposing"  # 제안 중 (날짜 미확정 가능)
    confirmed = "confirmed"  # 날짜 확정 → 캘린더에 일정 생성됨
    done = "done"            # 지나간 모임 (소감 남길 수 있음)


class RetroResult(str, Enum):
    good = "good"  # 좋았어요
    meh = "meh"    # 그냥그랬어요
    again = "again"  # 다음에 또


class Member(SQLModel, table=True):
    id: str = Field(primary_key=True)  # 최대 5명
    name: str
    color: str  # 프론트 CSS 변수 이름 (예: --m-1)
    sort_order: int = 0


class Meetup(SQLModel, table=True):
    """모이자: 제안 → 참여표시 → (선택) 날짜 확정."""

    id: Optional[int] = Field(default=None, primary_key=True)
    title: str
    memo: str = ""
    proposed_date: Optional[date] = None  # 처음부터 날짜를 넣었거나, 나중에 확정하며 채움
    status: MeetupStatus = MeetupStatus.proposing
    proposer_id: str = Field(foreign_key="member.id")
    created_at: datetime = Field(default_factory=utcnow)


class Join(SQLModel, table=True):
    """"나도 갈래요" 참여 표시. (구 Cheer)"""

    meetup_id: int = Field(foreign_key="meetup.id", primary_key=True)
    member_id: str = Field(foreign_key="member.id", primary_key=True)
    created_at: datetime = Field(default_factory=utcnow)


class Schedule(SQLModel, table=True):
    """캘린더 일정. 확정된 모이자가 있으면 meetup_id로 연결됨."""

    id: Optional[int] = Field(default=None, primary_key=True)
    title: str
    date: date
    time: Optional[str] = None  # "HH:MM", None이면 하루 종일
    member_id: Optional[str] = Field(default=None, foreign_key="member.id")  # None이면 전체 일정
    created_by: str = Field(foreign_key="member.id")
    meetup_id: Optional[int] = Field(default=None, foreign_key="meetup.id")
    created_at: datetime = Field(default_factory=utcnow)


class RetroEntry(SQLModel, table=True):
    """모임 소감 한 사람분. (모임, 사람)당 하나. (구: 월말 목표 회고)"""

    __table_args__ = (UniqueConstraint("meetup_id", "member_id"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    meetup_id: int = Field(foreign_key="meetup.id")
    member_id: str = Field(foreign_key="member.id")
    result: RetroResult
    comment: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class Event(SQLModel, table=True):
    """모든 상태 변화의 기록. 알림 워커는 이 테이블만 보고 알림을 보냄."""

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True)  # 예: meetup.proposed
    actor_id: str = Field(foreign_key="member.id")
    payload: dict = Field(default_factory=dict, sa_column=Column(JSON))
    recipients: list = Field(default_factory=list, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=utcnow)
    delivered_at: Optional[datetime] = Field(default=None, index=True)


class PushSubscription(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    member_id: str = Field(foreign_key="member.id", index=True)
    endpoint: str = Field(unique=True)
    p256dh: str
    auth: str
    created_at: datetime = Field(default_factory=utcnow)
