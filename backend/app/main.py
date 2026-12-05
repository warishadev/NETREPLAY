from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import compare, runs, topologies
from app.core import config
from app.database.init_db import init_db
from app.services.run_manager import mark_interrupted_runs


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    mark_interrupted_runs()
    yield


app = FastAPI(title="NETREPLAY API", version="0.4.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(topologies.router)
app.include_router(runs.router)
app.include_router(compare.router)


@app.get("/health")
def health():
    return {"status": "ok", "runner": config.RUNNER_MODE}
