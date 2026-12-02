"""DB 테이블 정의. 기획서 6장 데이터 초안과 같은 구조."""
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from sqlmodel import JSON, Column, Field, SQLModel, UniqueConstraint


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class RequestType(str, Enum):
    need = "need"  # 부족해요
    want = "want"  # 먹고싶어요


class RequestStatus(str, Enum):
    open = "open"        # 요청됨
    claimed = "claimed"  # 누군가 "내가 살게"
    done = "done"        # 샀어요


class RetroResult(str, Enum):
    ok = "ok"      # 달성
    half = "half"  # 절반
    next = "next"  # 다음 달에


class Member(SQLModel, table=True):
    id: str = Field(primary_key=True)  # dad, mom, me, sib
    name: str
    color: str  # 프론트 CSS 변수 이름 (예: --m-dad)
    sort_order: int = 0


class Location(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(unique=True)
    sort_order: int = 0


class ShoppingRequest(SQLModel, table=True):
    __tablename__ = "requests"

    id: Optional[int] = Field(default=None, primary_key=True)
    item: str
    location_id: int = Field(foreign_key="location.id")
    type: RequestType
    status: RequestStatus = RequestStatus.open
    requester_id: str = Field(foreign_key="member.id")
    assignee_id: Optional[str] = Field(default=None, foreign_key="member.id")
    created_at: datetime = Field(default_factory=utcnow)
    completed_at: Optional[datetime] = None


class Goal(SQLModel, table=True):
    """month가 None이면 연간 목표, 숫자면 그 달 목표. 월간 목표는 parent_id로 연간 목표를 가리킴."""

    id: Optional[int] = Field(default=None, primary_key=True)
    member_id: str = Field(foreign_key="member.id")
    year: int
    month: Optional[int] = None
    parent_id: Optional[int] = Field(default=None, foreign_key="goal.id")
    title: str
    progress: int = 0  # 0~100
    memo: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class Cheer(SQLModel, table=True):
    goal_id: int = Field(foreign_key="goal.id", primary_key=True)
    member_id: str = Field(foreign_key="member.id", primary_key=True)
    created_at: datetime = Field(default_factory=utcnow)


class RetroEntry(SQLModel, table=True):
    """월말 회고 한 사람분. (연, 월, 사람)당 하나."""

    __table_args__ = (UniqueConstraint("year", "month", "member_id"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    year: int
    month: int
    member_id: str = Field(foreign_key="member.id")
    goal_id: Optional[int] = Field(default=None, foreign_key="goal.id")
    goal_title: str = ""  # 목표가 나중에 바뀌어도 회고 당시 제목을 남김
    result: RetroResult
    comment: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class Event(SQLModel, table=True):
    """모든 상태 변화의 기록. 알림 워커는 이 테이블만 보고 알림을 보냄."""

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True)  # 예: request.created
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
