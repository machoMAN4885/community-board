"""처음 실행할 때 가족 4명과 위치 목록을 넣음. 이름은 여기서 바꾸면 됨."""
from sqlmodel import Session, select

from .models import Location, Member

MEMBERS = [
    ("dad", "아빠", "--m-dad"),
    ("mom", "엄마", "--m-mom"),
    ("me", "새열", "--m-me"),
    ("sib", "동생", "--m-sib"),
]

LOCATIONS = ["주방", "냉장고", "화장실1", "화장실2", "세탁실"]


def seed(session: Session) -> None:
    if session.exec(select(Member)).first() is None:
        for i, (mid, name, color) in enumerate(MEMBERS):
            session.add(Member(id=mid, name=name, color=color, sort_order=i))
    if session.exec(select(Location)).first() is None:
        for i, name in enumerate(LOCATIONS):
            session.add(Location(name=name, sort_order=i))
    session.commit()
