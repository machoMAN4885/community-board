"""이벤트 → 알림 문구."""
from .models import Event

TYPE_LABEL = {"need": "떨어졌어요", "want": "먹고 싶어요"}


def iga(name: str) -> str:
    """받침 있으면 '이', 없으면 '가' (새열이 / 엄마가)."""
    c = ord(name[-1]) if name else 0
    return "이" if 0xAC00 <= c <= 0xD7A3 and (c - 0xAC00) % 28 else "가"


def render(event: Event, names: dict[str, str]) -> tuple[str, str]:
    p = event.payload or {}
    who = names.get(event.actor_id, "가족")
    n = event.name
    if n == "request.created":
        return "🧺 장보기 요청", f"{who}: {p.get('location', '')} {p.get('item', '')} {TYPE_LABEL.get(p.get('type'), '')}".strip()
    if n == "request.claimed":
        return "🛒 내가 살게", f"{who}{iga(who)} {p.get('item', '')} 사기로 했어요"
    if n == "request.completed":
        return "✅ 샀어요", f"{who}{iga(who)} {p.get('item', '')} 샀어요"
    if n == "goal.cheered":
        return "👏 응원", f"{who}{iga(who)} \"{p.get('title', '')}\" 목표를 응원해요"
    if n == "retro.started":
        return "🍽️ 월말 회고", f"{who}{iga(who)} {p.get('month', '')}월 회고를 시작했어요"
    return "우리집 보드", n
