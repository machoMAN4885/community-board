from sqlmodel import select

from app.models import Event
from app.notifier import deliver_pending
from tests.conftest import as_


class FakeSender:
    def __init__(self):
        self.sent = []

    def send(self, session, member, title, body):
        self.sent.append((member.id, title, body))


def test_worker_delivers_once(client, session):
    client.post("/api/meetups", json={"title": "치킨 먹자"}, headers=as_("m1"))
    sender = FakeSender()
    assert deliver_pending(session, sender) == 1
    assert sorted(s[0] for s in sender.sent) == ["m2", "m3", "m4", "m5"]
    assert "치킨 먹자" in sender.sent[0][2]
    # 두 번 보내지 않음
    assert deliver_pending(session, FakeSender()) == 0
    ev = session.exec(select(Event)).one()
    assert ev.delivered_at is not None


def test_events_endpoint(client):
    client.post("/api/meetups", json={"title": "치킨 먹자"}, headers=as_("m1"))
    evs = client.get("/api/events", headers=as_("m2")).json()
    assert evs[0]["name"] == "meetup.proposed" and evs[0]["actor_id"] == "m1"
