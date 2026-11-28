import threading
import time

import requests

from .base import LLMProvider, LLMResult

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


class RateLimiter:
    """Simple min-interval limiter. Tune requests_per_minute to your current Groq tier."""

    def __init__(self, requests_per_minute: int = 25):
        self.interval = 60.0 / requests_per_minute
        self._last = 0.0
        self._lock = threading.Lock()

    def wait(self) -> None:
        with self._lock:
            delta = time.monotonic() - self._last
            if delta < self.interval:
                time.sleep(self.interval - delta)
            self._last = time.monotonic()


class GroqProvider(LLMProvider):
    name = "groq"

    def __init__(self, api_key: str, requests_per_minute: int = 25, max_retries: int = 5):
        if not api_key:
            raise RuntimeError("GROQ_API_KEY is not set. Add it to .env")
        self.api_key = api_key
        self.limiter = RateLimiter(requests_per_minute)
        self.max_retries = max_retries

    def complete(self, prompt, *, model, system=None, temperature=0.2,
                 max_tokens=1024, json_mode=False) -> LLMResult:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        body = {"model": model, "messages": messages,
                "temperature": temperature, "max_tokens": max_tokens}
        if json_mode:
            body["response_format"] = {"type": "json_object"}

        delay = 2.0
        for attempt in range(self.max_retries):
            self.limiter.wait()
            try:
                r = requests.post(
                    GROQ_URL, json=body, timeout=60,
                    headers={"Authorization": f"Bearer {self.api_key}"},
                )
            except requests.RequestException:
                r = None
            if r is not None and r.status_code == 200:
                data = r.json()
                usage = data.get("usage", {})
                return LLMResult(
                    text=data["choices"][0]["message"]["content"],
                    model=model,
                    prompt_tokens=usage.get("prompt_tokens", 0),
                    completion_tokens=usage.get("completion_tokens", 0),
                )
            retryable = r is None or r.status_code in (429, 500, 502, 503)
            if not retryable:
                raise RuntimeError(f"Groq error {r.status_code}: {r.text[:300]}")
            wait = delay
            if r is not None and r.headers.get("retry-after"):
                try:
                    wait = max(wait, float(r.headers["retry-after"]))
                except ValueError:
                    pass
            time.sleep(wait)
            delay = min(delay * 2, 60)
        raise RuntimeError("Groq request failed after retries")
