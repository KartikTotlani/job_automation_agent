import hashlib
from datetime import datetime, timezone

from .. import db
from ..config import settings
from .base import LLMProvider, LLMResult


def get_provider(name: str | None = None) -> LLMProvider:
    name = (name or settings.llm_provider).lower()
    if name == "groq":
        from .groq_provider import GroqProvider
        return GroqProvider(settings.groq_api_key)
    raise NotImplementedError(f"Provider '{name}' not implemented yet (add a subclass of LLMProvider)")


class CachedLLM:
    """Wraps a provider with a SQLite cache so the same job/prompt is never sent twice.

    tier='cheap'  -> classification, extraction, simple scoring
    tier='strong' -> difficult fit analysis, resume tailoring, answer generation
    """

    def __init__(self, provider: LLMProvider | None = None):
        self.provider = provider or get_provider()

    def run(self, task: str, prompt: str, *, tier: str = "cheap", system: str | None = None,
            json_mode: bool = False, max_tokens: int = 1024) -> LLMResult:
        model = settings.cheap_model if tier == "cheap" else settings.strong_model
        key = hashlib.sha256(f"{task}|{model}|{system}|{prompt}".encode()).hexdigest()
        with db.session() as conn:
            row = conn.execute("SELECT response FROM llm_cache WHERE cache_key=?", (key,)).fetchone()
            if row:
                return LLMResult(text=row["response"], model=model, cached=True)
        res = self.provider.complete(prompt, model=model, system=system,
                                     json_mode=json_mode, max_tokens=max_tokens)
        with db.session() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO llm_cache(cache_key, task, response, created_at) VALUES (?,?,?,?)",
                (key, task, res.text, datetime.now(timezone.utc).isoformat()),
            )
        return res
