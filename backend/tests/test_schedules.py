from tests.conftest import as_


def test_create_and_list_by_month(client):
    r = client.post(
        "/api/schedules",
        json={"title": "치과", "date": "2026-12-05", "time": "14:00", "member_id": "m1"},
        headers=as_("m1"),
    )
    assert r.status_code == 201, r.text
    s = r.json()
    assert s["title"] == "치과" and s["member_id"] == "m1"

    nov = client.get("/api/schedules?year=2026&month=11", headers=as_("m2")).json()
    dec = client.get("/api/schedules?year=2026&month=12", headers=as_("m2")).json()
    assert nov == []
    assert [x["id"] for x in dec] == [s["id"]]


def test_unknown_member_rejected(client):
    r = client.post(
        "/api/schedules", json={"title": "없는사람", "date": "2026-12-05", "member_id": "ghost"}, headers=as_("m1")
    )
    assert r.status_code == 400


def test_delete_own_schedule(client):
    r = client.post("/api/schedules", json={"title": "운동", "date": "2026-12-10"}, headers=as_("m1"))
    sid = r.json()["id"]
    assert client.delete(f"/api/schedules/{sid}", headers=as_("m2")).status_code == 403
    assert client.delete(f"/api/schedules/{sid}", headers=as_("m1")).status_code == 204


def test_meetup_linked_schedule_cannot_be_deleted_directly(client):
    m = client.post("/api/meetups", json={"title": "모여라"}, headers=as_("m1")).json()
    client.post(f"/api/meetups/{m['id']}/confirm", json={"proposed_date": "2026-12-20"}, headers=as_("m1"))
    sched = client.get("/api/schedules?year=2026&month=12", headers=as_("m1")).json()
    linked = next(s for s in sched if s["meetup_id"] == m["id"])
    r = client.delete(f"/api/schedules/{linked['id']}", headers=as_("m1"))
    assert r.status_code == 409
