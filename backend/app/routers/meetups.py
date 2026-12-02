from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlmodel import Session, select

from ..auth import current_member, require_family
from ..db import get_session
from ..events import emit
from ..models import Join, Meetup, MeetupStatus, Member, Schedule
from ..schemas import MeetupConfirm, MeetupCreate, MeetupOut

router = APIRouter(prefix="/api/meetups", tags=["모이자"])


def _joined(session: Session, meetup_id: int) -> list[str]:
    return list(session.exec(select(Join.member_id).where(Join.meetup_id == meetup_id)).all())


def _out(meetup: Meetup, session: Session) -> MeetupOut:
    return MeetupOut(
        id=meetup.id,
        title=meetup.title,
        memo=meetup.memo,
        proposed_date=meetup.proposed_date,
        status=meetup.status,
        proposer_id=meetup.proposer_id,
        joined=_joined(session, meetup.id),
    )


def _get(session: Session, meetup_id: int) -> Meetup:
    meetup = session.get(Meetup, meetup_id)
    if meetup is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "모임을 찾을 수 없어요.")
    return meetup


@router.get("", response_model=list[MeetupOut], dependencies=[Depends(require_family)])
def list_meetups(
    state: Literal["active", "done", "all"] = "active",
    session: Session = Depends(get_session),
):
    q = select(Meetup)
    if state == "active":
        q = q.where(Meetup.status != MeetupStatus.done).order_by(Meetup.created_at.desc())
    elif state == "done":
        q = q.where(Meetup.status == MeetupStatus.done).order_by(Meetup.created_at.desc()).limit(30)
    else:
        q = q.order_by(Meetup.created_at.desc())
    meetups = session.exec(q).all()
    return [_out(m, session) for m in meetups]


@router.post("", response_model=MeetupOut, status_code=status.HTTP_201_CREATED)
def propose_meetup(
    body: MeetupCreate,
    response: Response,
    me: Member = Depends(current_member),
    session: Session = Depends(get_session),
):
    meetup = Meetup(
        title=body.title.strip(),
        memo=body.memo.strip(),
        proposed_date=body.proposed_date,
        proposer_id=me.id,
    )
    session.add(meetup)
    session.flush()  # id 받기
    emit(session, "meetup.proposed", me.id, {"meetup_id": meetup.id, "title": meetup.title}, response)
    session.commit()
    session.refresh(meetup)
    return _out(meetup, session)


@router.post("/{meetup_id}/join", response_model=MeetupOut)
def toggle_join(
    meetup_id: int,
    response: Response,
    me: Member = Depends(current_member),
    session: Session = Depends(get_session),
):
    """나도 갈래요 / 취소 토글. 참여할 때만 제안자에게 알림."""
    meetup = _get(session, meetup_id)
    if meetup.status == MeetupStatus.done:
        raise HTTPException(status.HTTP_409_CONFLICT, "끝난 모임이에요.")
    existing = session.get(Join, (meetup.id, me.id))
    if existing:
        session.delete(existing)
    else:
        session.add(Join(meetup_id=meetup.id, member_id=me.id))
        emit(
            session,
            "meetup.joined",
            me.id,
            {"meetup_id": meetup.id, "title": meetup.title, "proposer_id": meetup.proposer_id},
            response,
        )
    session.commit()
    session.refresh(meetup)
    return _out(meetup, session)


@router.post("/{meetup_id}/confirm", response_model=MeetupOut)
def confirm_meetup(
    meetup_id: int,
    body: MeetupConfirm,
    response: Response,
    me: Member = Depends(current_member),
    session: Session = Depends(get_session),
):
    """날짜를 확정하고 캘린더에 일정을 만든다. 제안자만 확정할 수 있음."""
    meetup = _get(session, meetup_id)
    if meetup.proposer_id != me.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "제안한 사람만 확정할 수 있어요.")
    if meetup.status == MeetupStatus.confirmed:
        raise HTTPException(status.HTTP_409_CONFLICT, "이미 확정된 모임이에요.")

    meetup.proposed_date = body.proposed_date
    meetup.status = MeetupStatus.confirmed
    session.add(meetup)

    schedule = Schedule(
        title=meetup.title,
        date=body.proposed_date,
        member_id=None,  # 전체 일정
        created_by=me.id,
        meetup_id=meetup.id,
    )
    session.add(schedule)

    joined = _joined(session, meetup.id)
    emit(
        session,
        "meetup.confirmed",
        me.id,
        {"meetup_id": meetup.id, "title": meetup.title, "proposed_date": str(body.proposed_date), "joined": joined},
        response,
    )
    session.commit()
    session.refresh(meetup)
    return _out(meetup, session)


@router.delete("/{meetup_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_meetup(
    meetup_id: int,
    me: Member = Depends(current_member),
    session: Session = Depends(get_session),
):
    meetup = _get(session, meetup_id)
    if meetup.proposer_id != me.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "제안한 사람만 지울 수 있어요.")
    session.delete(meetup)
    session.commit()
