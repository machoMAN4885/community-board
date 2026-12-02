from tests.conftest import as_


def make(client, who="mom", item="휴지"):
    r = client.post("/api/requests", json={"item": item, "location_id": 3, "type": "need"}, headers=as_(who))
    assert r.status_code == 201, r.text
    return r


def test_token_required(client):
    assert client.get("/api/requests").status_code == 401
    assert client.get("/api/requests", headers={"X-Family-Token": "wrong"}).status_code == 401


def test_member_required_for_writes(client):
    r = client.post("/api/requests", json={"item": "휴지", "location_id": 1, "type": "need"},
                    headers={"X-Family-Token": "test-token"})
    assert r.status_code == 400


def test_create_notifies_everyone_else(client):
    r = make(client, "mom")
    assert set(r.headers["X-Notified"].split(",")) == {"dad", "me", "sib"}
    assert r.json()["status"] == "open"
    assert r.json()["created_at"].endswith("Z")


def test_claim_then_complete_notifies_requester(client):
    rid = make(client, "mom").json()["id"]
    r = client.post(f"/api/requests/{rid}/claim", headers=as_("dad"))
    assert r.json()["assignee_id"] == "dad" and r.headers["X-Notified"] == "mom"

    # 다른 사람은 가로채기 불가
    assert client.post(f"/api/requests/{rid}/claim", headers=as_("sib")).status_code == 409
    assert client.post(f"/api/requests/{rid}/complete", headers=as_("sib")).status_code == 403

    r = client.post(f"/api/requests/{rid}/complete", headers=as_("dad"))
    assert r.json()["status"] == "done" and r.headers["X-Notified"] == "mom"

    active = client.get("/api/requests", headers=as_("me")).json()
    done = client.get("/api/requests?state=done", headers=as_("me")).json()
    assert active == [] and done[0]["id"] == rid


def test_complete_open_request_directly(client):
    rid = make(client, "mom").json()["id"]
    r = client.post(f"/api/requests/{rid}/complete", headers=as_("me"))
    assert r.json()["assignee_id"] == "me"


def test_own_request_claim_sends_no_notification(client):
    rid = make(client, "me").json()["id"]
    r = client.post(f"/api/requests/{rid}/claim", headers=as_("me"))
    assert r.headers["X-Notified"] == ""


def test_unclaim_and_delete(client):
    rid = make(client, "mom").json()["id"]
    client.post(f"/api/requests/{rid}/claim", headers=as_("dad"))
    assert client.post(f"/api/requests/{rid}/unclaim", headers=as_("me")).status_code == 409
    assert client.post(f"/api/requests/{rid}/unclaim", headers=as_("dad")).json()["status"] == "open"
    assert client.delete(f"/api/requests/{rid}", headers=as_("dad")).status_code == 403
    assert client.delete(f"/api/requests/{rid}", headers=as_("mom")).status_code == 204


def test_bad_location(client):
    r = client.post("/api/requests", json={"item": "x", "location_id": 999, "type": "need"}, headers=as_("mom"))
    assert r.status_code == 400


def test_bootstrap(client):
    b = client.get("/api/bootstrap", headers=as_("me")).json()
    assert [m["name"] for m in b["members"]] == ["아빠", "엄마", "새열", "동생"]
    assert b["locations"][0]["name"] == "주방"


def test_lockout_after_many_wrong_tokens(client):
    from app import auth
    auth._fails.clear()
    bad = {"X-Family-Token": "0000"}
    for _ in range(auth.MAX_FAILS):
        assert client.get("/api/bootstrap", headers=bad).status_code == 401
    # 막힌 뒤에는 맞는 비밀번호도 잠시 거부
    assert client.get("/api/bootstrap", headers=as_("me")).status_code == 429
    # 다른 곳에서 오는 접속은 영향 없음
    assert client.get("/api/bootstrap", headers={**as_("me"), "CF-Connecting-IP": "1.2.3.4"}).status_code == 200
    auth._fails.clear()


def test_correct_token_resets_fail_count(client):
    from app import auth
    auth._fails.clear()
    for _ in range(auth.MAX_FAILS - 1):
        client.get("/api/bootstrap", headers={"X-Family-Token": "0000"})
    assert client.get("/api/bootstrap", headers=as_("me")).status_code == 200
    assert client.get("/api/bootstrap", headers={"X-Family-Token": "0000"}).status_code == 401
    assert client.get("/api/bootstrap", headers=as_("me")).status_code == 200
