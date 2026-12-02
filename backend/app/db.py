from sqlmodel import SQLModel, Session, create_engine

from . import config

# check_same_thread=False: FastAPI가 요청마다 다른 스레드를 쓸 수 있어서 필요
engine = create_engine(config.DATABASE_URL, connect_args={"check_same_thread": False})


def init_db(eng=None) -> None:
    from . import models  # noqa: F401  테이블 등록용 import

    SQLModel.metadata.create_all(eng or engine)


def get_session():
    with Session(engine) as session:
        yield session
