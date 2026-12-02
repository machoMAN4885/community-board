from datetime import date as date_type

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlmodel import Session, select

from ..auth import current_member, require_family
from ..db import get_session
from ..events import emit
from ..models import Member, Schedule
from ..schemas import ScheduleCreate, ScheduleOut

router = APIRouter(prefix="/api/schedules", tags=["캘린더"])


@router.get("", response_model=list[ScheduleOut], dependencies=[Depends(require_family)])
def list_schedules(
    year: int,
    month: int,
    session: Session = Depends(get_session),
):
    """해당 월의 일정 전체 (확정된 모이자가 만든 일정 포함)."""
    start = date_type(year, month, 1)
    end = date_type(year + 1, 1, 1) if month == 12 else date_type(year, month + 1, 1)
    q = select(Schedule).where(Schedule.date >= start, Schedule.date < end).order_by(Schedule.date, Schedule.id)
    return session.exec(q).all()


@router.post("", response_model=ScheduleOut, status_code=status.HTTP_201_CREATED)
def create_schedule(
    body: ScheduleCreate,
    response: Response,
    me: Member = Depends(current_member),
    session: Session = Depends(get_session),
):
    if body.member_id is not None and session.get(Member, body.member_id) is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "없는 멤버예요.")
    schedule = Schedule(
        title=body.title.strip(),
        date=body.date,
        time=body.time,
        member_id=body.member_id,
        created_by=me.id,
    )
    session.add(schedule)
    session.flush()
    emit(session, "schedule.created", me.id, {"schedule_id": schedule.id, "title": schedule.title}, response)
    session.commit()
    session.refresh(schedule)
    return schedule


@router.delete("/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_schedule(
    schedule_id: int,
    me: Member = Depends(current_member),
    session: Session = Depends(get_session),
):
    schedule = session.get(Schedule, schedule_id)
    if schedule is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "일정을 찾을 수 없어요.")
    if schedule.meetup_id is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "모이자로 확정된 일정은 모이자에서 지워주세요.")
    if schedule.created_by != me.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "등록한 사람만 지울 수 있어요.")
    emit(session, "schedule.deleted", me.id, {"schedule_id": schedule.id, "title": schedule.title})
    session.delete(schedule)
    session.commit()
