from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlmodel import Session, select

from ..auth import current_member, require_family
from ..db import get_session
from ..events import emit
from ..models import Goal, Member, RetroEntry
from ..schemas import RetroMonthOut, RetroSave, RetroStart

router = APIRouter(prefix="/api/retros", tags=["회고"])


def _month_out(session: Session, year: int, month: int) -> RetroMonthOut:
    rows = session.exec(
        select(RetroEntry, Member)
        .join(Member, Member.id == RetroEntry.member_id)
        .where(RetroEntry.year == year, RetroEntry.month == month)
        .order_by(Member.sort_order)
    ).all()
    return RetroMonthOut(
        year=year,
        month=month,
        entries=[
            {"member_id": e.member_id, "goal_title": e.goal_title, "result": e.result, "comment": e.comment}
            for e, _ in rows
        ],
    )


@router.get("", response_model=list[RetroMonthOut], dependencies=[Depends(require_family)])
def list_retros(session: Session = Depends(get_session)):
    """지난 회고 아카이브, 최근 달부터."""
    months = session.exec(
        select(RetroEntry.year, RetroEntry.month).distinct().order_by(RetroEntry.year.desc(), RetroEntry.month.desc())
    ).all()
    return [_month_out(session, y, m) for y, m in months]


@router.post("/start", status_code=status.HTTP_204_NO_CONTENT)
def start_retro(
    body: RetroStart,
    response: Response,
    me: Member = Depends(current_member),
    session: Session = Depends(get_session),
):
    """외식 자리에서 회고 시작 → 다른 가족에게 알림."""
    emit(session, "retro.started", me.id, {"year": body.year, "month": body.month}, response)
    session.commit()


@router.post("", response_model=RetroMonthOut)
def save_retro(
    body: RetroSave,
    response: Response,
    me: Member = Depends(current_member),
    session: Session = Depends(get_session),
):
    """회고 결과 저장. 같은 달을 다시 저장하면 덮어씀."""
    for entry in body.entries:
        if session.get(Member, entry.member_id) is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"없는 가족이에요: {entry.member_id}")
        goal = session.exec(
            select(Goal).where(Goal.member_id == entry.member_id, Goal.year == body.year, Goal.month == body.month)
        ).first()
        row = session.exec(
            select(RetroEntry).where(
                RetroEntry.year == body.year, RetroEntry.month == body.month, RetroEntry.member_id == entry.member_id
            )
        ).first() or RetroEntry(year=body.year, month=body.month, member_id=entry.member_id, result=entry.result)
        row.goal_id = goal.id if goal else None
        row.goal_title = goal.title if goal else ""
        row.result = entry.result
        row.comment = entry.comment.strip()
        session.add(row)

    achieved = sum(1 for e in body.entries if e.result.value == "ok")
    emit(
        session,
        "retro.completed",
        me.id,
        {"year": body.year, "month": body.month, "achieved": achieved, "total": len(body.entries)},
        response,
    )
    session.commit()
    return _month_out(session, body.year, body.month)
