"""이벤트 → 알림 문구."""
from .models import Event

RESULT_LABEL = {"good": "좋았어요", "meh": "그냥그랬어요", "again": "다음에 또"}


def iga(name: str) -> str:
    """받침 있으면 '이', 없으면 '가' (새열이 / 엄마가)."""
    c = ord(name[-1]) if name else 0
    return "이" if 0xAC00 <= c <= 0xD7A3 and (c - 0xAC00) % 28 else "가"


def render(event: Event, names: dict[str, str]) -> tuple[str, str]:
    p = event.payload or {}
    who = names.get(event.actor_id, "누군가")
    n = event.name
    if n == "meetup.proposed":
        return "📣 모이자 제안", f"{who}: \"{p.get('title', '')}\""
    if n == "meetup.joined":
        return "🙋 참여 의사", f"{who}{iga(who)} \"{p.get('title', '')}\" 모임에 간대요"
    if n == "meetup.confirmed":
        date = p.get("proposed_date", "")
        return "✅ 모임 확정", f"\"{p.get('title', '')}\" {date}로 확정됐어요"
    if n == "schedule.created":
        return "🗓️ 새 일정", f"{who}{iga(who)} 일정을 등록했어요: {p.get('title', '')}"
    if n == "retro.started":
        return "💬 모임 소감", f"{who}{iga(who)} \"{p.get('title', '')}\" 소감을 남겨달래요"
    return "우리 모임 보드", n
