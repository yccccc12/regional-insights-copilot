import logging
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, status
from pydantic import BaseModel, Field

from app.agent import AgentResult, ask
from app.auth import CurrentUser, get_current_user
from app.ratelimit import RateLimiter

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI(title="Regional Insights Copilot")
chat_limiter = RateLimiter(max_calls=10, window_seconds=60)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)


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
    return {"role": user.role, "region_id": user.region_id}


@app.post("/chat")
def chat(request: ChatRequest, user: Annotated[CurrentUser, Depends(get_chat_user)]) -> AgentResult:
    logger.info("chat user=%s region=%s question_chars=%d", user.user_id, user.region_id, len(request.question))
    
    return ask(request.question, region_id=user.region_id)
