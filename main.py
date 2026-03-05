from __future__ import annotations

import os
import threading
from typing import Any, Dict, Optional

import ollama
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool


class GenerateRequest(BaseModel):
    """Request body for text generation."""

    prompt: str = Field(..., min_length=1, description="User prompt for the LLM.")


class APIKeyCreditStore:
    """
    In-memory API key credits store.

    Notes:
    - This is process-local and resets on restart.
    - A lock is used to keep credit accounting correct under concurrency.
    """

    def __init__(self, initial_credits_by_key: Optional[Dict[str, int]] = None) -> None:
        self._credits_by_key: Dict[str, int] = dict(initial_credits_by_key or {})
        self._lock = threading.Lock()

    def has_credits(self, api_key: str) -> bool:
        with self._lock:
            return self._credits_by_key.get(api_key, 0) > 0

    def consume_one(self, api_key: str) -> None:
        """Atomically consume one credit or raise if unavailable."""
        with self._lock:
            credits = self._credits_by_key.get(api_key, 0)
            if credits <= 0:
                raise KeyError("no_credits")
            self._credits_by_key[api_key] = credits - 1

    def refund_one(self, api_key: str) -> None:
        """Best-effort refund used when generation fails."""
        with self._lock:
            if api_key in self._credits_by_key:
                self._credits_by_key[api_key] += 1


def create_app(
    *,
    api_key: Optional[str] = None,
    initial_credits: int = 5,
    model: Optional[str] = None,
) -> FastAPI:
    """
    Create the FastAPI app.

    `api_key`/`model` default to environment variables to make local usage easy,
    but are injectable for tests.
    """

    load_dotenv()

    configured_key = api_key if api_key is not None else os.getenv("API_KEY")
    configured_model = model if model is not None else os.getenv("OLLAMA_MODEL", "mistral")

    # If API_KEY is not configured, we intentionally deny all requests rather than
    # accidentally granting credits to a missing header (None key bug).
    initial_map: dict[str, int] = (
        {configured_key: int(initial_credits)} if configured_key else {}
    )

    app = FastAPI()
    app.state.credit_store = APIKeyCreditStore(initial_map)
    app.state.ollama_model = configured_model

    def verify_api_key(x_api_key: Optional[str] = Header(default=None)) -> str:
        """
        Verify an API key and ensure it still has credits.

        We return the key so endpoints can use it (e.g., to decrement credits).
        """

        if not x_api_key:
            raise HTTPException(status_code=401, detail="Missing API Key")

        store: APIKeyCreditStore = app.state.credit_store
        if not store.has_credits(x_api_key):
            raise HTTPException(status_code=401, detail="Invalid API Key, or no credits")

        return x_api_key

    @app.post("/generate")
    async def generate(payload: GenerateRequest, x_api_key: str = Depends(verify_api_key)) -> dict[str, str]:
        """
        Generate a response from the configured Ollama model.

        Credits are consumed per request. If the downstream LLM call fails, the credit is refunded.
        """

        store: APIKeyCreditStore = app.state.credit_store
        try:
            store.consume_one(x_api_key)
        except KeyError:
            raise HTTPException(status_code=401, detail="Invalid API Key, or no credits")

        try:
            # `ollama.chat` is typically blocking; offload it so we don't block the event loop.
            response: Any = await run_in_threadpool(
                ollama.chat,
                model=app.state.ollama_model,
                messages=[{"role": "user", "content": payload.prompt}],
            )
        except Exception as e:
            store.refund_one(x_api_key)
            raise HTTPException(status_code=502, detail=f"Upstream LLM error: {e.__class__.__name__}")

        try:
            content = response["message"]["content"]
        except Exception:
            store.refund_one(x_api_key)
            raise HTTPException(status_code=502, detail="Upstream LLM returned unexpected payload")

        return {"response": content}

    return app


# Uvicorn entrypoint: `uvicorn main:app --reload`
app = create_app()
