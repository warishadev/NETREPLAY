import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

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

log = logging.getLogger("netreplay")


# Every error reaches the frontend as {"detail": {"message", "problems": [{field, message}]}}
# (or a plain string for simple 404/409s), so the app can always show something readable.
@app.exception_handler(RequestValidationError)
async def request_validation_error(request: Request, exc: RequestValidationError):
    problems = [{"field": ".".join(str(p) for p in e["loc"] if p not in ("body", "query", "path")),
                 "message": e["msg"]} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": {"message": "invalid request", "problems": problems}})


@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception):
    log.exception("unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": {
        "message": f"internal error ({type(exc).__name__}); see the uvicorn terminal for details",
        "problems": []}})


app.include_router(topologies.router)
app.include_router(runs.router)
app.include_router(compare.router)


@app.get("/health")
def health(request: Request):
    # public: true when reached through the public server's nginx (app/core/access.py)
    return {"status": "ok", "runner": config.RUNNER_MODE,
            "public": request.headers.get("x-netreplay-public") == "1"}
