"""로그인 대신: 가족 공유 토큰 + 누가 눌렀는지(X-Member-Id).

토큰이 짧은 숫자여도 대입 공격을 못 하게, 같은 곳에서 여러 번 틀리면 잠시 막는다.
"""
import time

from fastapi import Depends, Header, HTTPException, Request, status
from sqlmodel import Session

from . import config
from .db import get_session
from .models import Member

MAX_FAILS = 10        # 이만큼 틀리면
LOCK_SECONDS = 600    # 10분 동안 막음

# {접속 위치: (틀린 횟수, 막힘 해제 시각)}  서버를 다시 켜면 초기화됨
_fails: dict[str, tuple[int, float]] = {}


def _client_key(request: Request) -> str:
    # Cloudflare 터널을 거치면 모든 접속이 127.0.0.1로 보이므로 실제 주소 헤더를 우선 사용
    return request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "unknown")


def require_family(request: Request, x_family_token: str = Header(default="")) -> None:
    key = _client_key(request)
    count, locked_until = _fails.get(key, (0, 0.0))
    now = time.time()

    if locked_until > now:
        minutes = int((locked_until - now) // 60) + 1
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, f"비밀번호를 여러 번 틀렸어요. {minutes}분 뒤에 다시 시도해 주세요.")

    if x_family_token != config.FAMILY_TOKEN:
        count += 1
        _fails[key] = (count, now + LOCK_SECONDS if count >= MAX_FAILS else 0.0)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "가족 비밀번호가 맞지 않아요. 단톡방 링크로 다시 들어오거나 비밀번호를 입력해 주세요.")

    if key in _fails:
        del _fails[key]  # 맞히면 기록 초기화


def current_member(
    _: None = Depends(require_family),
    x_member_id: str = Header(default=""),
    session: Session = Depends(get_session),
) -> Member:
    member = session.get(Member, x_member_id)
    if member is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "누가 사용하는지 먼저 골라주세요.")
    return member
