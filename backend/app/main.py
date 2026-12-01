import logging
from typing import Annotated

from fastapi import Depends, FastAPI
from pydantic import BaseModel, Field

from app.agent import AgentResult, ask

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(title="Regional Insights Copilot")


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)


def get_region_id() -> int:
    """Temporary fixed region. Replaced by the Supabase JWT lookup."""
    return 1


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/chat")
def chat(request: ChatRequest, region_id: Annotated[int, Depends(get_region_id)]) -> AgentResult:
    return ask(request.question, region_id=region_id)
