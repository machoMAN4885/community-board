from sqlmodel import SQLModel, Session, create_engine

from . import config


def make_engine(url: str):
    """DB 주소에 맞게 엔진을 만든다.

    - SQLite(로컬 개발/테스트): FastAPI가 요청마다 다른 스레드를 쓸 수 있어서 check_same_thread=False 필요
    - Postgres(배포, Neon): 쉬는 동안 연결이 끊길 수 있어서 쓰기 전에 살아있는지 확인(pool_pre_ping)
    """
    if url.startswith("sqlite"):
        return create_engine(url, connect_args={"check_same_thread": False})
    # Neon이 주는 postgresql:// (또는 postgres://) 주소를 psycopg 3 드라이버로 고정
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            url = "postgresql+psycopg://" + url[len(prefix):]
            break
    return create_engine(url, pool_pre_ping=True, pool_recycle=300)


engine = make_engine(config.DATABASE_URL)


def init_db(eng=None) -> None:
    from . import models  # noqa: F401  테이블 등록용 import

    SQLModel.metadata.create_all(eng or engine)


def get_session():
    with Session(engine) as session:
        yield session
