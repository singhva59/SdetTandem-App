from __future__ import annotations

import time
from typing import Any

import httpx


class CloudflareQuotaError(RuntimeError):
    """Raised on non-retriable Cloudflare Workers AI daily quota exhaustion (e.g. code 3036)."""


def _sanitize_error_body(raw_text: str, account_id: str) -> str:
    text = (raw_text or "").strip().replace("\n", " ")
    if account_id:
        text = text.replace(account_id, "***")
    return text[:400]


def _retry_delay_sec(resp: Any, attempt: int) -> float:
    headers = getattr(resp, "headers", None) or {}
    retry_after = headers.get("retry-after") or headers.get("Retry-After")
    if retry_after is not None:
        try:
            return min(10.0, max(0.5, float(retry_after)))
        except (TypeError, ValueError):
            pass
    return 2.5 * (attempt + 1)


def cloudflare_ai_post(
    url: str,
    api_token: str,
    payload: dict[str, Any],
    *,
    account_id: str = "",
    timeout: float = 60.0,
    max_attempts: int = 3,
    post_fn: Any = httpx.post,
) -> dict[str, Any]:
    """POST to Cloudflare Workers AI with response-body error logging and 429/5xx backoff."""
    for attempt in range(max_attempts):
        resp = post_fn(
            url,
            headers={"Authorization": f"Bearer {api_token}"},
            json=payload,
            timeout=timeout,
        )
        status = getattr(resp, "status_code", 200)
        if status >= 400:
            body = _sanitize_error_body(getattr(resp, "text", ""), account_id)
            if "3036" in body or "used up your daily free allocation" in body.lower():
                raise CloudflareQuotaError(f"Cloudflare Workers AI HTTP {status} (daily quota exhausted): {body}")
            if (status == 429 or status >= 500) and attempt < max_attempts - 1:
                delay = _retry_delay_sec(resp, attempt)
                print(f"[WARN] Cloudflare Workers AI HTTP {status} ({body[:160]}); retrying in {delay:.1f}s.")
                time.sleep(delay)
                continue
            raise RuntimeError(f"Cloudflare Workers AI HTTP {status}: {body}")

        resp.raise_for_status()
        data = resp.json()
        if not data.get("success", True):
            raise RuntimeError(f"Cloudflare Workers AI error: {data.get('errors')}")
        return data

    raise RuntimeError("Cloudflare Workers AI failed after retries.")
