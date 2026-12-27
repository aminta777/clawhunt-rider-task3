"""FastAPI app entrypoint — ClawHunt 1806 task 3/5 MVP."""
from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .database import init_db
from .routers import (
    bookings,
    candidates,
    events,
    health,
    leads,
    me,
    schedule,
    stations,
    vault,
)

app = FastAPI(
    title="ClawHunt MVP — Rider Recruitment Workbench API (task 3/5)",
    version="0.1.0",
)

# CORS open for local dev.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(HTTPException)
@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    code = {
        400: "bad_request",
        401: "unauthorized",
        404: "not_found",
        409: "conflict",
    }.get(exc.status_code, "internal")
    message = exc.detail if isinstance(exc.detail, str) else code
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": code, "message": message},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=400,
        content={"code": "bad_request", "message": "invalid request parameters"},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={"code": "internal", "message": "internal server error"},
    )


@app.on_event("startup")
def _startup() -> None:
    init_db()


app.include_router(health.router)
app.include_router(candidates.router)
app.include_router(leads.router)
app.include_router(stations.router)
app.include_router(bookings.router)
app.include_router(schedule.router)
app.include_router(vault.router)
app.include_router(events.router)
app.include_router(me.router)
