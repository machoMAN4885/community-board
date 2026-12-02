"""실행: (backend 폴더에서) uvicorn app.main:app --reload
→ http://localhost:8000/?t=dev-token  (API 문서: /docs)
"""
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session

from . import config
from .db import engine, init_db
from .notifier import run_worker
from .routers import common, meetups, push, retros, schedules
from .seed import seed

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
log = logging.getLogger("app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with Session(engine) as session:
        seed(session)
    if config.FAMILY_TOKEN == "dev-token":
        log.warning("FAMILY_TOKEN이 기본값(dev-token)이에요. 배포 전에 꼭 바꾸세요.")

    stop = asyncio.Event()
    task = None
    if config.NOTIFY_INTERVAL_SEC > 0:
        task = asyncio.create_task(run_worker(engine, stop))
    yield
    stop.set()
    if task:
        await task


app = FastAPI(title="우리 모임 보드 API", lifespan=lifespan)

for r in (common.router, schedules.router, meetups.router, retros.router, push.router):
    app.include_router(r)

# 프론트(frontend/)를 같은 서버에서 제공 → CORS 설정 불필요
if config.FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=config.FRONTEND_DIR, html=True), name="frontend")
