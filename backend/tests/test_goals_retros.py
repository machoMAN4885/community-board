from tests.conftest import as_


def make_goal(client, who="me", title="정보처리기사 필기", yearly="자격증 2개"):
    r = client.post("/api/goals", json={"year": 2026, "month": 11, "title": title, "yearly_title": yearly}, headers=as_(who))
    assert r.status_code == 201, r.text
    return r.json()


def test_goal_create_and_list(client):
    g = make_goal(client)
    assert g["yearly_title"] == "자격증 2개" and g["progress"] == 0
    # 한 달에 하나
    r = client.post("/api/goals", json={"year": 2026, "month": 11, "title": "또"}, headers=as_("me"))
    assert r.status_code == 409
    goals = client.get("/api/goals?year=2026&month=11", headers=as_("dad")).json()
    assert [x["id"] for x in goals] == [g["id"]]  # 연간 목표는 월 목록에 안 나옴


def test_only_owner_updates(client):
    g = make_goal(client)
    assert client.patch(f"/api/goals/{g['id']}", json={"progress": 50}, headers=as_("dad")).status_code == 403
    r = client.patch(f"/api/goals/{g['id']}", json={"progress": 60, "memo": " 기출 3회 "}, headers=as_("me"))
    assert r.json()["progress"] == 60 and r.json()["memo"] == "기출 3회"
    assert r.headers["X-Notified"] == ""
    assert client.patch(f"/api/goals/{g['id']}", json={"progress": 150}, headers=as_("me")).status_code == 422


def test_cheer_toggle(client):
    g = make_goal(client)
    assert client.post(f"/api/goals/{g['id']}/cheer", headers=as_("me")).status_code == 400
    r = client.post(f"/api/goals/{g['id']}/cheer", headers=as_("dad"))
    assert r.json() == {"cheered": True, "count": 1} and r.headers["X-Notified"] == "me"
    r = client.post(f"/api/goals/{g['id']}/cheer", headers=as_("dad"))
    assert r.json() == {"cheered": False, "count": 0}


def test_retro_flow(client):
    make_goal(client, "me")
    make_goal(client, "dad", "관악산 2번", "등산 12번")
    r = client.post("/api/retros/start", json={"year": 2026, "month": 11}, headers=as_("mom"))
    assert r.status_code == 204 and set(r.headers["X-Notified"].split(",")) == {"dad", "me", "sib"}

    body = {"year": 2026, "month": 11, "entries": [
        {"member_id": "dad", "result": "ok", "comment": "완료"},
        {"member_id": "me", "result": "half"},
    ]}
    out = client.post("/api/retros", json=body, headers=as_("mom")).json()
    assert [e["member_id"] for e in out["entries"]] == ["dad", "me"]
    assert out["entries"][0]["goal_title"] == "관악산 2번"

    # 다시 저장하면 덮어씀
    body["entries"][1]["result"] = "ok"
    client.post("/api/retros", json=body, headers=as_("mom"))
    archive = client.get("/api/retros", headers=as_("sib")).json()
    assert len(archive) == 1 and archive[0]["entries"][1]["result"] == "ok"
