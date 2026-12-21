import asyncio
import json
import logging
import threading
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Annotated, Literal

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

from app import tracing
from app.agent import MAX_HISTORY_TURNS, AgentResult, HistoryTurn, ask
from app.auth import CurrentUser, get_current_user
from app.config import get_settings
from app.db import run_query
from app.progress import RequestCancelled
from app.ratelimit import RateLimiter, RunLimiter

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Lets FastAPI use it to run setup, then cleanup."""
    yield
    tracing.shutdown()  # send traces still buffered before the process exits


app = FastAPI(title="Regional Insights Copilot", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().frontend_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)
chat_limiter = RateLimiter(max_calls=10, window_seconds=60)
feedback_limiter = RateLimiter(max_calls=30, window_seconds=60)
run_limiter = RunLimiter(get_settings().max_concurrent_runs)
DISCONNECT_CHECK_SECONDS = 0.5
CLIENT_CLOSED_REQUEST = 499  # nobody is listening, so the status is only for the logs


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


def get_feedback_user(user: Annotated[CurrentUser, Depends(get_current_user)]) -> CurrentUser:
    """A logged-in regional manager who is within the feedback limit."""
    if user.role != "regional_manager" or user.region_id is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Feedback is available to regional managers only")

    if not feedback_limiter.allow(user.user_id):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too much feedback sent. Please wait a minute and try again.",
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


def take_run_slot() -> None:
    """Reserve one of the agent's slots, or refuse at once so requests never pile up."""
    if not run_limiter.try_acquire():
        logger.warning("agent busy: all %d run slots are in use", get_settings().max_concurrent_runs)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "The assistant is busy. Please try again in a moment.",
            headers={"Retry-After": "10"},
        )


async def ask_unless_browser_leaves(
    request: ChatRequest, user: CurrentUser, http_request: Request
) -> AgentResult | None:
    """Run the agent in a thread. If the browser goes away, stop it at its next step and return None."""
    cancelled = threading.Event()

    def report_step(_text: str) -> None:
        if cancelled.is_set():
            raise RequestCancelled

    run = asyncio.ensure_future(
        asyncio.to_thread(
            ask,
            request.question,
            region_id=user.region_id,
            history=request.history,
            on_step=report_step,
            user_id=user.user_id,
        )
    )
    try:
        while not run.done():
            await asyncio.wait({run}, timeout=DISCONNECT_CHECK_SECONDS)
            if not run.done() and await http_request.is_disconnected():
                cancelled.set()
                break
        return await run
    except RequestCancelled:
        logger.info("chat stopped: browser disconnected user=%s", user.user_id)
        return None
    finally:
        cancelled.set()  # also covers the request itself being cancelled


class FeedbackRequest(BaseModel):
    trace_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    rating: Literal["up", "down"]
    comment: str = Field(default="", max_length=500)


@app.post("/feedback", status_code=status.HTTP_204_NO_CONTENT)
def feedback(request: FeedbackRequest, user: Annotated[CurrentUser, Depends(get_feedback_user)]) -> Response:
    """Record a thumbs up or down on an answer. Does nothing when tracing is off."""
    logger.info("feedback user=%s rating=%s comment_chars=%d", user.user_id, request.rating, len(request.comment))
    tracing.record_feedback(request.trace_id, positive=request.rating == "up", comment=request.comment.strip())
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.post("/chat", response_model=AgentResult)
async def chat(
    request: ChatRequest, http_request: Request, user: Annotated[CurrentUser, Depends(get_chat_user)]
) -> AgentResult | Response:
    logger.info(
        "chat user=%s region=%s question_chars=%d history_turns=%d",
        user.user_id, user.region_id, len(request.question), len(request.history),
    )
    take_run_slot()
    try:
        result = await ask_unless_browser_leaves(request, user, http_request)
    finally:
        run_limiter.release()  # after the run has finished or been stopped

    return result if result is not None else Response(status_code=CLIENT_CLOSED_REQUEST)


@app.post("/chat/stream")
async def chat_stream(request: ChatRequest, user: Annotated[CurrentUser, Depends(get_chat_user)]) -> StreamingResponse:
    """Same answer as /chat, sent as newline-delimited JSON: step events, then one result or error.

    If the browser disconnects, the agent stops at its next step instead of running on.
    """
    logger.info("chat stream user=%s region=%s question_chars=%d", user.user_id, user.region_id, len(request.question))
    take_run_slot()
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
            result = ask(
                request.question,
                region_id=user.region_id,
                history=request.history,
                on_step=report_step,
                user_id=user.user_id,
            )
            send({"type": "result", "result": result.model_dump(mode="json")})
        except RequestCancelled:
            logger.info("chat stream stopped: browser disconnected user=%s", user.user_id)
        except Exception:
            logger.exception("chat stream failed")
            send({"type": "error", "message": "Something went wrong on our side. Try again."})
        finally:
            run_limiter.release()  # the thread is about to end, so the slot is free again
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
