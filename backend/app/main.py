import asyncio
import json
import logging
import threading
from typing import Annotated

import psycopg
from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

from app.agent import MAX_HISTORY_TURNS, AgentResult, HistoryTurn, ask
from app.auth import CurrentUser, get_current_user
from app.config import get_settings
from app.db import run_query
from app.progress import RequestCancelled
from app.ratelimit import RateLimiter

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI(title="Regional Insights Copilot")
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().frontend_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)
chat_limiter = RateLimiter(max_calls=10, window_seconds=60)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    history: list[HistoryTurn] = Field(default_factory=list, max_length=MAX_HISTORY_TURNS)


def get_chat_user(user: Annotated[CurrentUser, Depends(get_current_user)]) -> CurrentUser:
    """A logged-in regional manager who is within the question limit."""
    if user.role != "regional_manager" or user.region_id is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Chat is available to regional managers only")
    
    if not chat_limiter.allow(user.user_id):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many questions. Please wait a minute and try again.",
            headers={"Retry-After": "60"},
        )
    
    return user


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/me")
def me(user: Annotated[CurrentUser, Depends(get_current_user)]) -> dict:
    region_name = None
    if user.region_id is not None:
        try:
            rows = run_query("SELECT name FROM regions", region_id=user.region_id)
        except psycopg.Error as error:
            logger.error("region lookup failed: %s", error)
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Service unavailable") from error
        region_name = rows[0]["name"] if rows else None
    return {"role": user.role, "region_id": user.region_id, "region_name": region_name}


@app.post("/chat")
def chat(request: ChatRequest, user: Annotated[CurrentUser, Depends(get_chat_user)]) -> AgentResult:
    logger.info(
        "chat user=%s region=%s question_chars=%d history_turns=%d",
        user.user_id, user.region_id, len(request.question), len(request.history),
    )
    
    return ask(request.question, region_id=user.region_id, history=request.history)


@app.post("/chat/stream")
async def chat_stream(request: ChatRequest, user: Annotated[CurrentUser, Depends(get_chat_user)]) -> StreamingResponse:
    """Same answer as /chat, sent as newline-delimited JSON: step events, then one result or error.

    If the browser disconnects, the agent stops at its next step instead of running on.
    """
    logger.info("chat stream user=%s region=%s question_chars=%d", user.user_id, user.region_id, len(request.question))
    loop = asyncio.get_running_loop()
    events: asyncio.Queue[dict | None] = asyncio.Queue()
    disconnected = threading.Event()

    def send(event: dict | None) -> None:
        try:
            loop.call_soon_threadsafe(events.put_nowait, event)
        except RuntimeError:  # the event loop is already closed, for example at shutdown
            pass

    def report_step(text: str) -> None:
        if disconnected.is_set():
            raise RequestCancelled
        send({"type": "step", "text": text})

    def work() -> None:
        try:
            result = ask(request.question, region_id=user.region_id, history=request.history, on_step=report_step)
            send({"type": "result", "result": result.model_dump(mode="json")})
        except RequestCancelled:
            logger.info("chat stream stopped: browser disconnected user=%s", user.user_id)
        except Exception:
            logger.exception("chat stream failed")
            send({"type": "error", "message": "Something went wrong on our side. Try again."})
        finally:
            send(None)

    threading.Thread(target=work, daemon=True).start()

    async def lines():
        try:
            while (event := await events.get()) is not None:
                yield json.dumps(event) + "\n"
        finally:
            disconnected.set()  # runs when the stream ends or the browser goes away

    return StreamingResponse(
        lines(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        # Also runs if the browser leaves before the body is ever read.
        background=BackgroundTask(disconnected.set),
    )
