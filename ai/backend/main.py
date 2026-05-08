"""HERE:O AI 모듈 FastAPI 진입점.

라우터·예외 핸들러·lifespan 등록.
4-3에서 lifespan에 Registry 모델 로드 + dummy forward 워밍업 추가 예정.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from .api.v1 import floorplan, predict
from .errors import register_exception_handlers


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 4-3: Registry 모델 로드 + dummy forward 3회.
    yield


app = FastAPI(title="HERE:O AI 모듈", version="0.2.0", lifespan=lifespan)
register_exception_handlers(app)
app.include_router(predict.router)
app.include_router(floorplan.router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
