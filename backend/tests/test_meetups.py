from tests.conftest import as_


def propose(client, who="m1", title="치킨 먹자", memo=""):
    r = client.post("/api/meetups", json={"title": title, "memo": memo}, headers=as_(who))
    assert r.status_code == 201, r.text
    return r.json()


def test_propose_and_list(client):
    m = propose(client)
    assert m["status"] == "proposing" and m["joined"] == []
    out = client.get("/api/meetups", headers=as_("m2")).json()
    assert [x["id"] for x in out] == [m["id"]]


def test_join_toggle_notifies_proposer(client):
    m = propose(client, "m1")
    r = client.post(f"/api/meetups/{m['id']}/join", headers=as_("m2"))
    assert r.json()["joined"] == ["m2"]
    assert r.headers["X-Notified"] == "m1"
    # 본인이 다시 누르면 취소
    r = client.post(f"/api/meetups/{m['id']}/join", headers=as_("m2"))
    assert r.json()["joined"] == []


def test_only_proposer_confirms_and_schedule_created(client):
    m = propose(client, "m1")
    client.post(f"/api/meetups/{m['id']}/join", headers=as_("m2"))
    client.post(f"/api/meetups/{m['id']}/join", headers=as_("m3"))

    assert client.post(
        f"/api/meetups/{m['id']}/confirm", json={"proposed_date": "2026-12-20"}, headers=as_("m2")
    ).status_code == 403

    r = client.post(f"/api/meetups/{m['id']}/confirm", json={"proposed_date": "2026-12-20"}, headers=as_("m1"))
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "confirmed" and body["proposed_date"] == "2026-12-20"
    assert set(r.headers["X-Notified"].split(",")) == {"m2", "m3"}

    sched = client.get("/api/schedules?year=2026&month=12", headers=as_("m1")).json()
    assert any(s["title"] == "치킨 먹자" and s["meetup_id"] == m["id"] for s in sched)


def test_only_proposer_deletes(client):
    m = propose(client, "m1")
    assert client.delete(f"/api/meetups/{m['id']}", headers=as_("m2")).status_code == 403
    assert client.delete(f"/api/meetups/{m['id']}", headers=as_("m1")).status_code == 204
