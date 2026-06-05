from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict, Field

from chain import run_chain, warmup_llm
from config import DEFAULT_TOP_K, LLM_MODEL, LLM_NUM_CTX, USE_RAG

app = FastAPI(title="충봇 RAG Server", version="2.0.0")


@app.on_event("startup")
async def startup_event() -> None:
    import asyncio
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, warmup_llm)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(..., min_length=1)
    top_k: int = Field(DEFAULT_TOP_K, ge=1, le=20)
    use_rag: bool = Field(USE_RAG, description="RAG 사전 주입 사용 여부")


class Source(BaseModel):
    title: str
    url: str


class ToolCallRecord(BaseModel):
    tool_name: str
    tool_args: dict[str, Any]
    result_text: str
    iteration: int


class ChatResponse(BaseModel):
    answer: str
    sources: list[Source]
    reasoning: str = ""
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    ctx_size: int = 0


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "model": LLM_MODEL}


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    result = run_chain(request.question, request.top_k, request.use_rag)
    return ChatResponse(
        answer=result["answer"],
        sources=[Source(**s) for s in result["sources"]],
        tool_calls=[ToolCallRecord(**tc) for tc in result.get("tool_calls", [])],
        ctx_size=LLM_NUM_CTX,
    )
