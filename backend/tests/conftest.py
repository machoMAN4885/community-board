import os

os.environ["NOTIFY_INTERVAL_SEC"] = "0"  # 테스트에서는 워커 끔
os.environ["FAMILY_TOKEN"] = "test-token"
os.environ.setdefault("VAPID_PUBLIC_KEY", "")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app import db
from app.main import app
from app.seed import seed


@pytest.fixture()
def engine():
    # 기본은 메모리 SQLite. TEST_DATABASE_URL을 주면 그 DB(예: Postgres)로 같은 테스트를 돌림
    url = os.getenv("TEST_DATABASE_URL")
    if url:
        eng = db.make_engine(url)
        SQLModel.metadata.drop_all(eng)
    else:
        eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    db.init_db(eng)
    with Session(eng) as s:
        seed(s)
    yield eng
    SQLModel.metadata.drop_all(eng)


@pytest.fixture()
def session(engine):
    with Session(engine) as s:
        yield s


@pytest.fixture()
def client(engine, monkeypatch):
    def _get_session():
        with Session(engine) as s:
            yield s

    app.dependency_overrides[db.get_session] = _get_session
    monkeypatch.setattr(db, "engine", engine)
    import app.main as main_mod

    monkeypatch.setattr(main_mod, "engine", engine)
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def as_(member: str) -> dict:
    return {"X-Family-Token": "test-token", "X-Member-Id": member}
