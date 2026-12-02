"""처음 실행할 때 멤버를 넣음. 이름/색은 여기서 바꾸면 됨. 최대 5명."""
from sqlmodel import Session, select

from .models import Member

MEMBERS = [
    ("m1", "멤버1", "--m-1"),
    ("m2", "멤버2", "--m-2"),
    ("m3", "멤버3", "--m-3"),
    ("m4", "멤버4", "--m-4"),
    ("m5", "멤버5", "--m-5"),
]


def seed(session: Session) -> None:
    if session.exec(select(Member)).first() is None:
        for i, (mid, name, color) in enumerate(MEMBERS):
            session.add(Member(id=mid, name=name, color=color, sort_order=i))
    session.commit()
