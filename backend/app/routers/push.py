from fastapi import APIRouter, Depends, status
from sqlmodel import Session, select

from ..auth import current_member
from ..db import get_session
from ..models import Member, PushSubscription
from ..schemas import PushSubscribeIn

router = APIRouter(prefix="/api/push", tags=["알림"])


@router.post("/subscribe", status_code=status.HTTP_204_NO_CONTENT)
def subscribe(body: PushSubscribeIn, me: Member = Depends(current_member), session: Session = Depends(get_session)):
    """이 휴대폰에서 알림 받기. 같은 기기를 다른 사람이 쓰면 주인이 바뀜."""
    sub = session.exec(select(PushSubscription).where(PushSubscription.endpoint == body.endpoint)).first()
    if sub is None:
        sub = PushSubscription(member_id=me.id, endpoint=body.endpoint, p256dh=body.keys.p256dh, auth=body.keys.auth)
    else:
        sub.member_id, sub.p256dh, sub.auth = me.id, body.keys.p256dh, body.keys.auth
    session.add(sub)
    session.commit()


@router.post("/unsubscribe", status_code=status.HTTP_204_NO_CONTENT)
def unsubscribe(body: PushSubscribeIn, me: Member = Depends(current_member), session: Session = Depends(get_session)):
    sub = session.exec(select(PushSubscription).where(PushSubscription.endpoint == body.endpoint)).first()
    if sub:
        session.delete(sub)
        session.commit()
