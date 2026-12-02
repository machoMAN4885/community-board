"""알림 워커.

events 테이블에서 아직 안 보낸(delivered_at 없는) 이벤트를 꺼내 recipients에게 보낸다.
- VAPID 키가 있으면 웹 푸시로 전송
- 없으면 서버 로그로만 출력 (개발용)

API와 분리되어 있어서 전송이 실패해도 요청 등록 등은 영향을 받지 않는다.
나중에 이 부분을 Redis/Kafka 소비자로 바꾸면 구조 그대로 확장 가능.
"""
import asyncio
import json
import logging
from typing import Protocol

from sqlmodel import Session, select

from . import config
from .messages import render
from .models import Event, Member, PushSubscription, utcnow

log = logging.getLogger("notifier")


class Sender(Protocol):
    def send(self, session: Session, member: Member, title: str, body: str) -> None: ...


class LogSender:
    def send(self, session: Session, member: Member, title: str, body: str) -> None:
        log.info("[알림 → %s] %s | %s", member.name, title, body)


class WebPushSender:
    def __init__(self) -> None:
        from pywebpush import webpush  # 설치 안 되어 있으면 ImportError

        self._webpush = webpush

    def send(self, session: Session, member: Member, title: str, body: str) -> None:
        from pywebpush import WebPushException

        subs = session.exec(select(PushSubscription).where(PushSubscription.member_id == member.id)).all()
        data = json.dumps({"title": title, "body": body})
        for sub in subs:
            try:
                self._webpush(
                    subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
                    data=data,
                    vapid_private_key=config.VAPID_PRIVATE_KEY,
                    vapid_claims={"sub": config.VAPID_SUBJECT},
                )
            except WebPushException as e:
                status = getattr(e.response, "status_code", None)
                if status in (404, 410):  # 구독 만료 → 정리
                    session.delete(sub)
                else:
                    log.warning("푸시 실패 (%s): %s", member.name, e)


def make_sender() -> Sender:
    if config.VAPID_PUBLIC_KEY and config.VAPID_PRIVATE_KEY:
        try:
            return WebPushSender()
        except ImportError:
            log.warning("pywebpush가 없어 로그 알림으로 대체해요.")
    return LogSender()


def deliver_pending(session: Session, sender: Sender, batch: int = 50) -> int:
    """보낼 이벤트를 처리하고 처리한 개수를 돌려준다."""
    events = session.exec(
        select(Event).where(Event.delivered_at == None).order_by(Event.id).limit(batch)  # noqa: E711
    ).all()
    if not events:
        return 0
    members = {m.id: m for m in session.exec(select(Member)).all()}
    names = {mid: m.name for mid, m in members.items()}
    for event in events:
        if event.recipients:
            title, body = render(event, names)
            for rid in event.recipients:
                if rid in members:
                    sender.send(session, members[rid], title, body)
        event.delivered_at = utcnow()
        session.add(event)
    session.commit()
    return len(events)


async def run_worker(engine, stop: asyncio.Event) -> None:
    sender = make_sender()
    log.info("알림 워커 시작 (%s)", type(sender).__name__)
    while not stop.is_set():
        try:
            with Session(engine) as session:
                deliver_pending(session, sender)
        except Exception:  # 워커가 죽지 않게
            log.exception("알림 처리 중 오류")
        try:
            await asyncio.wait_for(stop.wait(), timeout=config.NOTIFY_INTERVAL_SEC)
        except asyncio.TimeoutError:
            pass
