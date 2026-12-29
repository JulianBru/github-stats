"""Small async client for the GitHub GraphQL and REST APIs.

Workflow logs of a public repository are public, so nothing here may log or
raise a message that contains a URL, a repository name or a response body.
"""

import asyncio
import logging
from typing import Any

import httpx

log = logging.getLogger(__name__)

API = "https://api.github.com"
MAX_ATTEMPTS = 8
MAX_DELAY = 30.0


class GitHubError(Exception):
    """GitHub did not give a usable answer."""


class NotReadyError(GitHubError):
    """GitHub is still computing the requested statistics."""


class GitHubClient:
    def __init__(
        self,
        token: str,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        max_connections: int = 8,
        base_delay: float = 1.0,
    ):
        self._http = httpx.AsyncClient(
            base_url=API,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
            },
            timeout=30,
            follow_redirects=True,
            transport=transport,
        )
        self._semaphore = asyncio.Semaphore(max_connections)
        self._base_delay = base_delay

    async def __aenter__(self) -> "GitHubClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        await self._http.aclose()

    async def graphql(self, query: str, **variables: Any) -> dict[str, Any]:
        """Run a query and return its data. Partial data is accepted."""
        response = await self._request(
            "POST", "/graphql", json={"query": query, "variables": variables}
        )
        if response.status_code == 401:
            raise GitHubError("GitHub rejected ACCESS_TOKEN. It may have expired.")
        if response.status_code != 200:
            raise GitHubError(f"GraphQL query failed with status {response.status_code}")
        body = response.json()
        if not body.get("data"):
            kinds = sorted({str(e.get("type", "unknown")) for e in body.get("errors") or []})
            raise GitHubError(f"GraphQL query returned no data ({', '.join(kinds) or 'unknown'})")
        return body["data"]

    async def rest(self, path: str) -> Any | None:
        """Get a REST resource, or None if it is empty or not accessible."""
        response = await self._request("GET", path)
        if response.status_code == 202:
            raise NotReadyError("GitHub is still computing these statistics")
        if response.status_code == 200:
            return response.json()
        if response.status_code not in (204, 403, 404):
            log.warning("A request failed with status %d", response.status_code)
        return None

    async def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        """Send a request. Retry network errors, 202, rate limits and server errors."""
        response: httpx.Response | None = None
        for attempt in range(MAX_ATTEMPTS):
            if attempt:
                await asyncio.sleep(self._delay(attempt, response))
            try:
                async with self._semaphore:
                    response = await self._http.request(method, path, **kwargs)
            except httpx.TransportError:
                response = None
                continue
            if not _should_retry(response):
                return response
        if response is None:
            raise GitHubError("Could not reach GitHub")
        return response

    def _delay(self, attempt: int, response: httpx.Response | None) -> float:
        backoff = self._base_delay * 2 ** (attempt - 1)
        retry_after = response.headers.get("retry-after", "") if response is not None else ""
        if retry_after.isdigit():
            backoff = max(backoff, float(retry_after))
        return min(backoff, MAX_DELAY)


def _should_retry(response: httpx.Response) -> bool:
    status = response.status_code
    return (
        status in (202, 429)
        or status >= 500
        or (status == 403 and "retry-after" in response.headers)
    )
