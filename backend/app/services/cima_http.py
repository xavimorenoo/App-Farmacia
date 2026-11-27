import asyncio

import httpx


async def retry_official_get(operation):
    """Retry a transient GET once, without ignoring a long Retry-After."""
    for attempt in range(2):
        try:
            return await operation()
        except httpx.HTTPStatusError as exc:
            if attempt or exc.response.status_code not in {429, 502, 503, 504}:
                raise
            raw_delay = exc.response.headers.get("Retry-After")
            try:
                delay = float(raw_delay) if raw_delay is not None else 0.25
            except ValueError:
                raise exc
            if not 0 <= delay <= 1:
                raise
        except (httpx.TimeoutException, httpx.NetworkError):
            if attempt:
                raise
            delay = 0.25
        await asyncio.sleep(delay)
