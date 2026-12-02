from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from .. import config
from ..auth import require_family
from ..db import get_session
from ..models import Event, Location, Member
from ..schemas import Bootstrap, EventOut

router = APIRouter(prefix="/api", tags=["공통"])


@router.get("/bootstrap", response_model=Bootstrap, dependencies=[Depends(require_family)])
def bootstrap(session: Session = Depends(get_session)):
    """앱을 처음 열 때 필요한 것: 가족 목록, 위치 목록, 푸시 공개키."""
    return Bootstrap(
        members=session.exec(select(Member).order_by(Member.sort_order)).all(),
        locations=session.exec(select(Location).order_by(Location.sort_order)).all(),
        push_public_key=config.VAPID_PUBLIC_KEY,
    )


@router.get("/events", response_model=list[EventOut], dependencies=[Depends(require_family)])
def list_events(limit: int = 50, session: Session = Depends(get_session)):
    limit = max(1, min(limit, 200))
    return session.exec(select(Event).order_by(Event.id.desc()).limit(limit)).all()
