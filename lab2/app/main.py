import os
import tempfile
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field
from app.utils import parse_literal_value
from app.scanner import fetch_external_status

app = FastAPI(title="FastAPI SAST Demo (Hardened)")

TEMP_LOG_PATH = os.path.join(tempfile.gettempdir(), "fastapi_sast.log")
API_SECRET = os.getenv("API_SECRET", "")
REQUEST_COUNTER = 0


class CalcRequest(BaseModel):
    expression: str = Field(..., min_length=1, max_length=100)


@app.get("/")
async def root():
    global REQUEST_COUNTER
    REQUEST_COUNTER += 1
    return {"message": "FastAPI SAST Lab", "requests": REQUEST_COUNTER}


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.get("/cpu")
async def cpu_load(n: int = Query(default=100000, gt=0, le=1_000_000)):
    total = sum(i * i for i in range(n))
    return {"status": "loaded", "total": total}


@app.get("/metrics")
async def metrics():
    return {"http_requests_total": REQUEST_COUNTER}


@app.post("/calc")
async def calc(payload: CalcRequest):
    try:
        return {"result": parse_literal_value(payload.expression)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/check")
async def check_external(url: str = "https://example.com"):
    try:
        return {"status_code": fetch_external_status(url)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
