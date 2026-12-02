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
