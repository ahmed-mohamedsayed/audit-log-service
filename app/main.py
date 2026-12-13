"""Append-only audit log API.

There is no update route and no delete route, on purpose. The only way to change
an entry is to edit the database behind the service's back, and `/verify` exists
to catch exactly that.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query

from . import log
from .db import init_db
from .schemas import EventRequest


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Audit log service",
    version="1.0.0",
    description="Append-only, hash-chained audit log with cursor pagination and integrity verification.",
    lifespan=lifespan,
)


@app.get("/health")
def health():
    return {"status": "ok", "head": log.head()}


@app.post("/events", status_code=201)
def record_event(payload: EventRequest):
    return log.append(payload.actor, payload.action, payload.target, payload.metadata)


@app.get("/events")
def read_events(
    after: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=500),
    actor: str | None = None,
    action: str | None = None,
):
    events = log.list_events(after=after, limit=limit, actor=actor, action=action)
    next_cursor = events[-1]["seq"] if events else after
    return {"events": events, "next_cursor": next_cursor, "count": len(events)}


@app.get("/events/{seq}")
def read_event(seq: int):
    event = log.get(seq)
    if event is None:
        raise HTTPException(status_code=404, detail="no such event")
    return event


@app.get("/verify")
def verify_chain():
    return log.verify()
