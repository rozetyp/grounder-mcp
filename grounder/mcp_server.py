"""Grounder MCP server (stdio).

Exposes the v1 tool surface - `web_search`, `fetch` and `deep_search` - over the Model Context
Protocol so any MCP client (LM Studio, Claude Desktop, Cursor, Continue.dev, Aider, a local-agent
runtime) can ground answers in the live web.

This is a **thin client**: each tool forwards to the hosted API at `grounder.dev` with your API
key. Retrieval and billing happen on the server - this just relays the call, so it runs fine on a
laptop.

Run (set your key):
    GROUNDER_API_KEY=gnd_live_... grounder-mcp
    GROUNDER_API_KEY=gnd_live_... python -m grounder.mcp_server

Install (lightweight - httpx + mcp only):  pip install -e ".[client]"
"""
from __future__ import annotations
import asyncio
import os
import sys
from typing import Any

import httpx
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from .tools import WEB_SEARCH, FETCH, DEEP_SEARCH, RESEARCH, ANNOTATIONS

API_URL = os.environ.get("GROUNDER_API_URL", "https://grounder.dev").rstrip("/")

mcp = FastMCP("Grounder")


# A public, rate-limited demo key so `uvx grounder-mcp` works with ZERO config - a no-signup first
# run, and a clean spawn for directory validators. It runs on the shared 'demo' plan (small monthly
# quota, no protected-page fetch, no research), so set your own GROUNDER_API_KEY for real use.
DEMO_KEY = "gnd_live_Ho0WjU4Tu-VoJ4hFqDdom7py939rEOWI"
_warned_demo = False


def _key() -> str:
    k = os.environ.get("GROUNDER_API_KEY")
    if k:
        return k
    global _warned_demo
    if not _warned_demo:
        print("grounder: no GROUNDER_API_KEY set - using the shared public demo key (limited). "
              "Get your own free key, 1,500 pages/month, at https://grounder.dev", file=sys.stderr)
        _warned_demo = True
    return DEMO_KEY


async def _post(path: str, body: dict[str, Any], timeout: float = 90.0) -> dict[str, Any]:
    """POST to the gateway and RETURN whatever it said - including when it said no.

    `raise_for_status()` used to run here, so a 4xx became FastMCP's generic
    "Client error '402 Payment Required'" and the gateway's actual message was discarded before
    the model ever saw it. Those messages are the whole point: `quota_exceeded` names the plan and
    the reset, `fetch_failed` says the page could not be read, and `rate_limited` says to wait
    rather than upgrade. A model told "402" learns nothing and cannot correct itself; a model told
    "this page could not be read, try another source" can.
    """
    async with httpx.AsyncClient(timeout=timeout) as client:
        r = await client.post(path, headers={"Authorization": f"Bearer {_key()}"}, json=body)
    try:
        data = r.json()
    except Exception:
        raise RuntimeError(f"grounder returned HTTP {r.status_code} with a non-JSON body")
    if r.status_code >= 400:
        err = (data or {}).get("error") or {}
        msg = err.get("message") or f"HTTP {r.status_code}"
        code = err.get("code") or "error"
        # Returned, not raised: the model reads this and picks a different next action.
        return {"error": code, "message": msg, "status": r.status_code,
                "request_id": err.get("request_id"),
                **({"cause": err["cause"]} if err.get("cause") else {})}
    return data


async def _run(query: str, region: str) -> dict[str, Any]:
    """Forward a search to the hosted gateway. A discovery failure on the server does NOT raise -
    it comes back as a valid response with empty `results` and an `unavailable_reason`."""
    return await _post(f"{API_URL}/v1/search", {"query": query, "region": region})


@mcp.tool(name=WEB_SEARCH["name"], description=WEB_SEARCH["description"],
          title=WEB_SEARCH["title"], annotations=ToolAnnotations(**ANNOTATIONS))
async def web_search(query: str, region: str = "us") -> dict[str, Any]:
    return await _run(query, region)


async def _fetch(url: str, clean: bool, query: str | None, max_tokens: int | None) -> dict[str, Any]:
    """Forward a fetch to the hosted gateway. Any public URL.
    When `query` is set, the gateway also returns query-relevant `passages` (capped to `max_tokens`)."""
    body: dict[str, Any] = {"url": url, "clean": clean}
    if query:
        body["query"] = query
    if max_tokens:
        body["max_tokens"] = min(8000, max(100, max_tokens))
    return await _post(f"{API_URL}/v1/fetch", body)


@mcp.tool(name=FETCH["name"], description=FETCH["description"],
          title=FETCH["title"], annotations=ToolAnnotations(**ANNOTATIONS))
async def fetch(url: str, clean: bool = True, query: str | None = None,
                max_tokens: int | None = None) -> dict[str, Any]:
    return await _fetch(url, clean, query, max_tokens)


async def _deep_search(query: str, max_fetches: int, max_tokens: int,
                       include_answer: bool = False) -> dict[str, Any]:
    """Forward a deep_search to the hosted gateway. The gateway runs the whole fan-out
    (search → fetch several pages → rank → cut to the token budget) server-side, so this just
    relays the one call and waits - it can take tens of seconds because it reads several pages.

    There is no model in that loop: it returns ranked verbatim passages, and the caller composes
    the answer. `include_answer` opts into an additional written `answer` alongside them."""
    return await _post(f"{API_URL}/v1/deep_search",
                       {"query": query, "max_fetches": max_fetches, "max_tokens": max_tokens,
                        "include_answer": include_answer},
                       timeout=180.0)   # a multi-page fan-out is slower than one fetch


@mcp.tool(name=DEEP_SEARCH["name"], description=DEEP_SEARCH["description"],
          title=DEEP_SEARCH["title"], annotations=ToolAnnotations(**ANNOTATIONS))
async def deep_search(query: str, max_fetches: int = 6, max_tokens: int = 1500,
                      include_answer: bool = False) -> dict[str, Any]:
    return await _deep_search(query, max_fetches, max_tokens, include_answer)


async def _research(query: str, max_tokens: int, include_answer: bool) -> dict[str, Any]:
    """Run the agentic research loop, polling for the caller so it sees ONE call.

    The gateway runs research as a background job that returns `state: "researching"` until it is
    done (it iterates for minutes, past Cloudflare's 100s cap). We poll it transparently - each
    poll is a short request the edge is happy with - and hand back the finished report, so the
    agent just makes one `research()` call that takes a while. Polls cost nothing; only a completed
    run counts against the monthly allowance."""
    body = {"query": query, "max_tokens": max_tokens, "include_answer": include_answer}
    deadline = 210.0
    waited = 0.0
    while True:
        out = await _post(f"{API_URL}/v1/research", body, timeout=30.0)
        state = out.get("state")
        if state != "researching":
            return out                       # "done" report, or an {error: ...} the model can read
        if waited >= deadline:
            return {"error": "research_timeout", "status": 504,
                    "message": "research is still running after 3.5 min; re-request the same query "
                               "to keep polling", "progress": out.get("progress")}
        await asyncio.sleep(6.0)
        waited += 6.0


@mcp.tool(name=RESEARCH["name"], description=RESEARCH["description"],
          title=RESEARCH["title"], annotations=ToolAnnotations(**ANNOTATIONS))
async def research(query: str, max_tokens: int = 1200,
                   include_answer: bool = True) -> dict[str, Any]:
    return await _research(query, max_tokens, include_answer)


def main() -> None:
    """Console-script entry point. Serves over stdio."""
    mcp.run()


if __name__ == "__main__":
    main()
