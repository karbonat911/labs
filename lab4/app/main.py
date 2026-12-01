import json
import logging
import random
from datetime import datetime, timezone
from typing import Dict

from fastapi import FastAPI, HTTPException, Request
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel


class JSONFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        log_record = {
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "level": record.levelname,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }
        for key in ("method", "path", "status_code", "duration", "client_ip", "user_agent"):
            val = getattr(record, key, None)
            if val is not None:
                log_record[key] = val
        return json.dumps(log_record)


logger = logging.getLogger("fastapi_app")
logger.setLevel(logging.INFO)
logger.handlers.clear()
handler = logging.StreamHandler()
handler.setFormatter(JSONFormatter())
logger.addHandler(handler)
logger.propagate = False

app = FastAPI(title="FastAPI Cloud Observability App", version="1.0.0")
Instrumentator().instrument(app).expose(app, endpoint="/metrics")


class ItemCreate(BaseModel):
    name: str
    owner: str
    secret_note: str = "confidential"


items_db: Dict[int, dict] = {
    1: {"id": 1, "name": "Alice Report", "owner": "alice", "secret_note": "salary=200k"},
    2: {"id": 2, "name": "Bob Report", "owner": "bob", "secret_note": "token=bob-secret"},
}


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start_time = datetime.now(timezone.utc)
    response = await call_next(request)
    duration = (datetime.now(timezone.utc) - start_time).total_seconds()
    log_fn = logger.error if response.status_code >= 500 else logger.info
    log_fn(
        "Request completed",
        extra={
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "duration": round(duration, 4),
            "client_ip": request.client.host if request.client else "unknown",
            "user_agent": request.headers.get("user-agent", ""),
        },
    )
    return response


@app.get("/")
async def root():
    logger.info("Root endpoint called", extra={"path": "/"})
    return {"message": "Hello from FastAPI in Kubernetes"}


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.get("/cpu")
async def cpu_load():
    logger.info("CPU load endpoint called", extra={"path": "/cpu"})
    total = 0
    for i in range(5_000_000):
        total += i
    return {"status": "loaded", "checksum": total}


@app.get("/crash")
async def crash_endpoint():
    if random.random() < 0.30:
        logger.error("Simulated crash triggered on /crash", extra={"path": "/crash", "status_code": 500})
        raise HTTPException(status_code=500, detail="Simulated random service crash (30%)")
    logger.info("Crash endpoint succeeded", extra={"path": "/crash", "status_code": 200})
    return {"status": "ok"}


@app.post("/items/", status_code=201)
async def create_item(item: ItemCreate):
    new_id = max(items_db.keys(), default=0) + 1
    record = {"id": new_id, **item.model_dump()}
    items_db[new_id] = record
    return record


@app.get("/items/{item_id}")
async def get_item(item_id: int):
    if item_id not in items_db:
        raise HTTPException(status_code=404, detail="Item not found")
    return items_db[item_id]


@app.get("/internal/debug", include_in_schema=False)
async def hidden_debug():
    return {"debug": True, "items_count": len(items_db)}
