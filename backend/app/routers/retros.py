from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlmodel import Session, select

from ..auth import current_member, require_family
from ..db import get_session
from ..events import emit
from ..models import Join, Meetup, MeetupStatus, Member, RetroEntry
from ..schemas import RetroEntryIn, RetroMeetupOut

router = APIRouter(prefix="/api/retros", tags=["모임 소감"])


def _out(session: Session, meetup: Meetup) -> RetroMeetupOut:
    rows = session.exec(select(RetroEntry).where(RetroEntry.meetup_id == meetup.id)).all()
    return RetroMeetupOut(
        meetup_id=meetup.id,
        meetup_title=meetup.title,
        entries=[{"member_id": e.member_id, "result": e.result, "comment": e.comment} for e in rows],
    )


@router.get("", response_model=list[RetroMeetupOut], dependencies=[Depends(require_family)])
def list_retros(session: Session = Depends(get_session)):
    """소감이 하나라도 달린 모임 목록, 최근 모임부터."""
    meetup_ids = session.exec(select(RetroEntry.meetup_id).distinct()).all()
    meetups = session.exec(select(Meetup).where(Meetup.id.in_(meetup_ids)).order_by(Meetup.id.desc())).all()
    return [_out(session, m) for m in meetups]


@router.post("/{meetup_id}/start", status_code=status.HTTP_204_NO_CONTENT)
def start_retro(
    meetup_id: int,
    response: Response,
    me: Member = Depends(current_member),
    session: Session = Depends(get_session),
):
    """모임이 끝난 뒤 소감 남기기 시작 → 참여자들에게 알림."""
    meetup = session.get(Meetup, meetup_id)
    if meetup is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "모임을 찾을 수 없어요.")
    meetup.status = MeetupStatus.done
    session.add(meetup)
    joined = list(session.exec(select(Join.member_id).where(Join.meetup_id == meetup_id)).all())
    emit(session, "retro.started", me.id, {"meetup_id": meetup_id, "title": meetup.title, "joined": joined}, response)
    session.commit()


@router.post("/{meetup_id}", response_model=RetroMeetupOut)
def save_retro(
    meetup_id: int,
    body: RetroEntryIn,
    response: Response,
    me: Member = Depends(current_member),
    session: Session = Depends(get_session),
):
    """내 소감 저장. 다시 저장하면 덮어씀."""
    meetup = session.get(Meetup, meetup_id)
    if meetup is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "모임을 찾을 수 없어요.")

    row = session.exec(
        select(RetroEntry).where(RetroEntry.meetup_id == meetup_id, RetroEntry.member_id == me.id)
    ).first() or RetroEntry(meetup_id=meetup_id, member_id=me.id, result=body.result)
    row.result = body.result
    row.comment = body.comment.strip()
    session.add(row)

    emit(session, "retro.completed", me.id, {"meetup_id": meetup_id, "title": meetup.title}, response)
    session.commit()
    return _out(session, meetup)
