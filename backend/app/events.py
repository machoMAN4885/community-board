"""이벤트 발행과 알림 규칙.

API는 데이터를 바꾼 뒤 emit()으로 이벤트를 남기기만 한다.
누구에게 알릴지는 아래 RULES가 정하고, 실제 전송은 notifier 워커가 한다.
알림 규칙을 바꾸고 싶으면 RULES만 고치면 된다.
"""
from typing import Callable

from fastapi import Response
from sqlmodel import Session, select

from .models import Event, Member

# (actor_id, payload, 가족 전체 id 목록) -> 알림 받을 사람 id 목록
Rule = Callable[[str, dict, list[str]], list[str]]


def everyone_else(actor: str, payload: dict, members: list[str]) -> list[str]:
    return [m for m in members if m != actor]


def to_field(field: str) -> Rule:
    """payload[field]에 적힌 사람에게만. 본인이면 안 보냄."""

    def rule(actor: str, payload: dict, members: list[str]) -> list[str]:
        target = payload.get(field)
        return [target] if target and target != actor else []

    return rule


def nobody(actor: str, payload: dict, members: list[str]) -> list[str]:
    return []


RULES: dict[str, Rule] = {
    "request.created": everyone_else,
    "request.claimed": to_field("requester_id"),
    "request.completed": to_field("requester_id"),
    "request.deleted": nobody,
    "goal.created": nobody,
    "goal.updated": nobody,
    "goal.cheered": to_field("owner_id"),
    "retro.started": everyone_else,
    "retro.completed": nobody,
}


def emit(
    session: Session,
    name: str,
    actor_id: str,
    payload: dict,
    response: Response | None = None,
) -> Event:
    """이벤트를 기록한다. commit은 호출한 쪽의 데이터 변경과 함께 한 번에 한다."""
    member_ids = list(session.exec(select(Member.id)).all())
    rule = RULES.get(name, nobody)
    recipients = rule(actor_id, payload, member_ids)
    event = Event(name=name, actor_id=actor_id, payload=payload, recipients=recipients)
    session.add(event)
    if response is not None:
        # 프론트가 "OO에게 알림" 토스트를 띄울 수 있게 헤더로 알려줌
        response.headers["X-Notified"] = ",".join(recipients)
    return event
