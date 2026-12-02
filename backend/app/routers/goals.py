from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlmodel import Session, select

from ..auth import current_member, require_family
from ..db import get_session
from ..events import emit
from ..models import Cheer, Goal, Member
from ..schemas import CheerOut, GoalCreate, GoalOut, GoalUpdate

router = APIRouter(prefix="/api/goals", tags=["목표"])


def _out(goal: Goal, session: Session) -> GoalOut:
    parent = session.get(Goal, goal.parent_id) if goal.parent_id else None
    cheers = session.exec(select(Cheer.member_id).where(Cheer.goal_id == goal.id)).all()
    return GoalOut(
        id=goal.id,
        member_id=goal.member_id,
        year=goal.year,
        month=goal.month,
        title=goal.title,
        yearly_title=parent.title if parent else "",
        progress=goal.progress,
        memo=goal.memo,
        cheers=list(cheers),
    )


def _get(session: Session, goal_id: int) -> Goal:
    goal = session.get(Goal, goal_id)
    if goal is None or goal.month is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "목표를 찾을 수 없어요.")
    return goal


@router.get("", response_model=list[GoalOut], dependencies=[Depends(require_family)])
def list_goals(year: int, month: int, session: Session = Depends(get_session)):
    goals = session.exec(select(Goal).where(Goal.year == year, Goal.month == month).order_by(Goal.id)).all()
    return [_out(g, session) for g in goals]


@router.post("", response_model=GoalOut, status_code=status.HTTP_201_CREATED)
def create_goal(
    body: GoalCreate,
    response: Response,
    me: Member = Depends(current_member),
    session: Session = Depends(get_session),
):
    exists = session.exec(
        select(Goal).where(Goal.member_id == me.id, Goal.year == body.year, Goal.month == body.month)
    ).first()
    if exists:
        raise HTTPException(status.HTTP_409_CONFLICT, "이번 달 목표가 이미 있어요. 수정해서 써주세요.")

    parent_id = None
    yearly = body.yearly_title.strip()
    if yearly:
        parent = session.exec(
            select(Goal).where(Goal.member_id == me.id, Goal.year == body.year, Goal.month == None, Goal.title == yearly)  # noqa: E711
        ).first()
        if parent is None:
            parent = Goal(member_id=me.id, year=body.year, month=None, title=yearly)
            session.add(parent)
            session.flush()
        parent_id = parent.id

    goal = Goal(member_id=me.id, year=body.year, month=body.month, title=body.title.strip(), parent_id=parent_id)
    session.add(goal)
    session.flush()
    emit(session, "goal.created", me.id, {"goal_id": goal.id, "title": goal.title, "owner_id": me.id}, response)
    session.commit()
    return _out(goal, session)


@router.patch("/{goal_id}", response_model=GoalOut)
def update_goal(
    goal_id: int,
    body: GoalUpdate,
    response: Response,
    me: Member = Depends(current_member),
    session: Session = Depends(get_session),
):
    goal = _get(session, goal_id)
    if goal.member_id != me.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "내 목표만 수정할 수 있어요.")
    changes = body.model_dump(exclude_unset=True)
    if "title" in changes:
        changes["title"] = changes["title"].strip()
    if "memo" in changes:
        changes["memo"] = changes["memo"].strip()
    for k, v in changes.items():
        setattr(goal, k, v)
    emit(session, "goal.updated", me.id, {"goal_id": goal.id, "title": goal.title, "owner_id": me.id, "changes": changes}, response)
    session.commit()
    session.refresh(goal)
    return _out(goal, session)


@router.post("/{goal_id}/cheer", response_model=CheerOut)
def toggle_cheer(
    goal_id: int,
    response: Response,
    me: Member = Depends(current_member),
    session: Session = Depends(get_session),
):
    """응원 누르기/취소. 누를 때만 목표 주인에게 알림."""
    goal = _get(session, goal_id)
    if goal.member_id == me.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "내 목표는 응원할 수 없어요.")
    existing = session.get(Cheer, (goal.id, me.id))
    if existing:
        session.delete(existing)
        cheered = False
    else:
        session.add(Cheer(goal_id=goal.id, member_id=me.id))
        emit(session, "goal.cheered", me.id, {"goal_id": goal.id, "title": goal.title, "owner_id": goal.member_id}, response)
        cheered = True
    session.commit()
    count = len(session.exec(select(Cheer).where(Cheer.goal_id == goal.id)).all())
    return CheerOut(cheered=cheered, count=count)
