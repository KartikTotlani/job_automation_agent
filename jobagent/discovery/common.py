import html
import re
import time
from datetime import datetime, timezone

import requests

HEADERS = {"User-Agent": "KartikJobAgent/0.1 (personal job search; reads public ATS job boards)"}


class FetchError(Exception):
    pass


class BoardNotFound(FetchError):
    pass


DEFAULT_RETRIES = 3


def get_json(url: str, params: dict | None = None, retries: int | None = None):
    retries = retries or DEFAULT_RETRIES
    delay = 1.5
    last = None
    for _ in range(retries):
        try:
            r = requests.get(url, params=params, headers=HEADERS, timeout=(6, 25))
        except requests.RequestException as e:
            last = e
            time.sleep(delay)
            delay *= 2
            continue
        if r.status_code == 200:
            try:
                return r.json()
            except ValueError as e:
                raise FetchError(f"Invalid JSON from {url}") from e
        if r.status_code == 404:
            raise BoardNotFound(url)
        if r.status_code in (429, 500, 502, 503):
            time.sleep(delay)
            delay *= 2
            continue
        raise FetchError(f"HTTP {r.status_code} for {url}")
    raise FetchError(f"Failed after retries: {url} ({last})")


def post_json(url: str, payload: dict, retries: int | None = None):
    retries = retries or DEFAULT_RETRIES
    delay = 1.5
    last = None
    for _ in range(retries):
        try:
            r = requests.post(url, json=payload, timeout=(6, 25),
                              headers={**HEADERS, "Content-Type": "application/json", "Accept": "application/json"})
        except requests.RequestException as e:
            last = e
            time.sleep(delay)
            delay *= 2
            continue
        if r.status_code == 200:
            try:
                return r.json()
            except ValueError as e:
                raise FetchError(f"Invalid JSON from {url}") from e
        if r.status_code in (404, 422):      # Workday answers 422 for an unknown site
            raise BoardNotFound(url)
        if r.status_code in (429, 500, 502, 503):
            time.sleep(delay)
            delay *= 2
            continue
        raise FetchError(f"HTTP {r.status_code} for {url}")
    raise FetchError(f"Failed after retries: {url} ({last})")


def strip_html(s: str | None) -> str:
    s = html.unescape(s or "")
    s = re.sub(r"<(br|/p|/li|/div|/h\d|/ul|/ol)[^>]*>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t\u00a0]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n\n", s)
    return s.strip()


def parse_iso(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc)
