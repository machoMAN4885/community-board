from tests.conftest import as_


def make_done_meetup(client, proposer="m1", joiners=("m2", "m3")):
    m = client.post("/api/meetups", json={"title": "치킨 먹자"}, headers=as_(proposer)).json()
    for j in joiners:
        client.post(f"/api/meetups/{m['id']}/join", headers=as_(j))
    client.post(f"/api/meetups/{m['id']}/confirm", json={"proposed_date": "2026-12-20"}, headers=as_(proposer))
    return m


def test_start_notifies_joined_members(client):
    m = make_done_meetup(client)
    r = client.post(f"/api/retros/{m['id']}/start", headers=as_("m1"))
    assert r.status_code == 204
    assert set(r.headers["X-Notified"].split(",")) == {"m2", "m3"}
    meetups = client.get("/api/meetups?state=done", headers=as_("m1")).json()
    assert [x["id"] for x in meetups] == [m["id"]]


def test_save_and_overwrite_entry(client):
    m = make_done_meetup(client)
    client.post(f"/api/retros/{m['id']}/start", headers=as_("m1"))

    r = client.post(f"/api/retros/{m['id']}", json={"result": "good", "comment": "재밌었다"}, headers=as_("m2"))
    assert r.status_code == 200
    out = r.json()
    assert out["meetup_title"] == "치킨 먹자"
    assert [e["result"] for e in out["entries"]] == ["good"]

    # 다시 저장하면 덮어씀 (중복 행 생기지 않음)
    r = client.post(f"/api/retros/{m['id']}", json={"result": "again", "comment": ""}, headers=as_("m2"))
    assert [e["result"] for e in r.json()["entries"]] == ["again"]

    archive = client.get("/api/retros", headers=as_("m3")).json()
    assert len(archive) == 1 and len(archive[0]["entries"]) == 1
