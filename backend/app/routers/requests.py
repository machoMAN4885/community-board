from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlmodel import Session, select

from ..auth import current_member, require_family
from ..db import get_session
from ..events import emit
from ..models import Location, Member, RequestStatus, ShoppingRequest, utcnow
from ..schemas import RequestCreate, RequestOut

router = APIRouter(prefix="/api/requests", tags=["장보기"])


def _get(session: Session, request_id: int) -> ShoppingRequest:
    req = session.get(ShoppingRequest, request_id)
    if req is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "요청을 찾을 수 없어요.")
    return req


def _payload(req: ShoppingRequest, session: Session) -> dict:
    loc = session.get(Location, req.location_id)
    return {
        "request_id": req.id,
        "item": req.item,
        "location": loc.name if loc else "",
        "type": req.type.value,
        "requester_id": req.requester_id,
        "assignee_id": req.assignee_id,
    }


@router.get("", response_model=list[RequestOut], dependencies=[Depends(require_family)])
def list_requests(
    state: Literal["active", "done", "all"] = "active",
    session: Session = Depends(get_session),
):
    q = select(ShoppingRequest)
    if state == "active":
        q = q.where(ShoppingRequest.status != RequestStatus.done).order_by(ShoppingRequest.created_at)
    elif state == "done":
        q = q.where(ShoppingRequest.status == RequestStatus.done).order_by(ShoppingRequest.completed_at.desc()).limit(30)
    else:
        q = q.order_by(ShoppingRequest.created_at.desc())
    return session.exec(q).all()


@router.post("", response_model=RequestOut, status_code=status.HTTP_201_CREATED)
def create_request(
    body: RequestCreate,
    response: Response,
    me: Member = Depends(current_member),
    session: Session = Depends(get_session),
):
    if session.get(Location, body.location_id) is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "없는 위치예요.")
    req = ShoppingRequest(item=body.item.strip(), location_id=body.location_id, type=body.type, requester_id=me.id)
    session.add(req)
    session.flush()  # id 받기
    emit(session, "request.created", me.id, _payload(req, session), response)
    session.commit()
    session.refresh(req)
    return req


@router.post("/{request_id}/claim", response_model=RequestOut)
def claim_request(
    request_id: int,
    response: Response,
    me: Member = Depends(current_member),
    session: Session = Depends(get_session),
):
    req = _get(session, request_id)
    if req.status != RequestStatus.open:
        raise HTTPException(status.HTTP_409_CONFLICT, "이미 누군가 사기로 했어요.")
    req.status = RequestStatus.claimed
    req.assignee_id = me.id
    emit(session, "request.claimed", me.id, _payload(req, session), response)
    session.commit()
    session.refresh(req)
    return req


@router.post("/{request_id}/unclaim", response_model=RequestOut)
def unclaim_request(
    request_id: int,
    me: Member = Depends(current_member),
    session: Session = Depends(get_session),
):
    """"내가 살게"를 잘못 눌렀을 때 되돌리기. 알림 없음."""
    req = _get(session, request_id)
    if req.status != RequestStatus.claimed or req.assignee_id != me.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "내가 맡은 요청만 취소할 수 있어요.")
    req.status = RequestStatus.open
    req.assignee_id = None
    session.commit()
    session.refresh(req)
    return req


@router.post("/{request_id}/complete", response_model=RequestOut)
def complete_request(
    request_id: int,
    response: Response,
    me: Member = Depends(current_member),
    session: Session = Depends(get_session),
):
    """샀어요. 맡은 사람이 없는 요청은 누구나 바로 완료할 수 있음."""
    req = _get(session, request_id)
    if req.status == RequestStatus.done:
        raise HTTPException(status.HTTP_409_CONFLICT, "이미 완료된 요청이에요.")
    if req.status == RequestStatus.claimed and req.assignee_id != me.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "다른 가족이 사기로 한 요청이에요.")
    req.status = RequestStatus.done
    req.assignee_id = me.id
    req.completed_at = utcnow()
    emit(session, "request.completed", me.id, _payload(req, session), response)
    session.commit()
    session.refresh(req)
    return req


@router.delete("/{request_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_request(
    request_id: int,
    me: Member = Depends(current_member),
    session: Session = Depends(get_session),
):
    req = _get(session, request_id)
    if req.requester_id != me.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "올린 사람만 지울 수 있어요.")
    emit(session, "request.deleted", me.id, _payload(req, session))
    session.delete(req)
    session.commit()
