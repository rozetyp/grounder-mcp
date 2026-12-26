"""MCP tool definitions - the v1 surface exposed to local LLMs.

Three tools, billed in pages (one page = a search, a fetched page, or a page deep_search reads):
    web_search   - organic results + the SERP surfaces around them (PAA, related, KG)
    fetch        - read one result page → clean markdown + title/description/final url
    deep_search  - fan-out retrieval → a token-capped, cited evidence pack

Tool descriptions follow MCP best practices (per the Tavily #141 D-grade lesson):
    1. Start with a verb
    2. State unique capability vs sibling tools
    3. Note when NOT to use it
    4. Document defaults explicitly
    5. State cost

These descriptions are how LLMs choose between tools. Specificity is the moat.
"""
from __future__ import annotations
from typing import Any


# ─── web_search ────────────────────────────────────────────────────────────

WEB_SEARCH = {
    "name": "web_search",
    "title": "Web search",
    "description": (
        "Search Google and return the organic results - title, URL, snippet, domain, publication "
        "date - plus the surfaces around them: `people_also_ask` (related questions, often with a "
        "factual snippet), `related_searches` (reformulations), `knowledge_graph` (entity panel), "
        "and per-result `sitelinks`. "
        "READ THE SNIPPETS BEFORE FETCHING: for factual questions Google's snippet frequently "
        "states the answer outright (a pricing query returns the price), so you can often cite a "
        "source without spending a fetch. Use `fetch` when you need the full page, and "
        "`deep_search` when one page will not settle it. "
        "Returns up to 10 results. Costs 1 page."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "The search query. Use natural language; quoted phrases work as in google.com.",
                "minLength": 1,
                "maxLength": 2048,
            },
            "region": {
                "type": "string",
                "description": (
                    "ISO-3166-1 alpha-2 lowercase country code (Google's `gl`). Changes which "
                    "country's results you get (e.g. 'us' vs 'gb' return different sites). "
                    "Default 'us'. Note: 'de'/'fr' regions have DMA-driven citation pool restrictions."
                ),
                "pattern": "^[a-z]{2}$",
                "default": "us",
            },
        },
        "required": ["query"],
        "additionalProperties": False,
    },
    "outputSchema": {
        "description": ("{ query, results[{position, title, url, snippet, domain, date, "
                        "sitelinks[]}], results_count, people_also_ask[{question, snippet}], "
                        "related_searches[], knowledge_graph, took_ms, request_id }"),
    },
}


# ─── fetch ────────────────────────────────────────────────────────────────────

# The remote server only: the local client goes through REST, which does not wait (serper.search).
SEARCH_WAIT_NOTE = ("A search with `include_domains`, `recency_days`, a `site:` operator or a domain name in it "
                    "returns fewer results and can take about 20 seconds.")

FETCH = {
    "name": "fetch",
    "title": "Fetch page",
    "description": (
        "Fetch the full, clean content of ONE web page as markdown. Use this to READ a result you "
        "got from web_search when the snippet isn't enough and you need the page's actual text - "
        "exact pricing, full docs, the complete article. Check the search snippet first: for many "
        "factual questions it already contains the answer, and a fetch costs a page. "
        "It reads any public page: a search result, or a URL the user gave you. "
        "Returns clean markdown in `content` (set clean=false for raw HTML), plus the page's "
        "`title`, its `description`, and the FINAL `url` after redirects - cite that one. "
        "Pass `query` (what you want from the page) to also get `passages`: the few most-relevant "
        "verbatim slices, so a tight context window can read those instead of the whole page. "
        "This call is synchronous - it returns the content or an honest failure, and you never "
        "poll. A page we could not really read is reported as a failure, NEVER as content, so you "
        "will not be handed a bot-wall or a consent screen to summarise. "
        "Costs 1 page per successful call; a failed fetch is free."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": "The page URL to read: any public http(s) page.",
                "minLength": 1,
                "maxLength": 2048,
            },
            "clean": {
                "type": "boolean",
                "description": "True (default) → clean markdown in `content`. False → raw HTML in `html`.",
                "default": True,
            },
            "query": {
                "type": "string",
                "description": (
                    "Optional. What you're trying to learn from this page. If set, the response "
                    "adds `passages`: the few verbatim slices most relevant to the query, each "
                    "with a score and the source url to cite. Pair it with `max_tokens` when your "
                    "context is tight - that bounds the WHOLE response, so you get the relevant "
                    "slices instead of the entire page. Leave both unset to get the full page."
                ),
                "maxLength": 2048,
            },
            "max_tokens": {
                "type": "integer",
                "description": "Bound `content` to ~this many tokens so it fits your context (est. "
                               "~4 chars/token); with `query`, `passages` get the same budget. "
                               "`content_truncated` says when it was cut (also true when a long links "
                               "list or PDF was capped).",
                "minimum": 100,
                "maximum": 8000,
            },
        },
        "required": ["url"],
        "additionalProperties": False,
    },
    "outputSchema": {
        "description": ("{ success, status, url (final, after redirects), title, description, "
                        "content (markdown) | html, content_chars, content_truncated, "
                        "tier (1=free direct, 2=bought request, 3=bought browser, 4=our unlocker), "
                        "elapsed_ms, cached, passages[{text, score, url}], request_id }"),
    },
}

# The remote MCP fetch (mcp_mount) also takes `urls`; the stdio client does not (yet).
FETCH_URLS_NOTE = (
    "To read several pages in one call, pass `urls` (up to 20) instead of `url`: the response is "
    "`pages`, one entry per URL in your order (a page that fails says why in `message` and costs "
    "nothing), and with `query` the `passages` are ranked across all the pages, each with its url. "
    "`max_tokens` caps EACH page's `content` and, separately, the `passages` as a whole: "
    "5 pages at 1,000 can return about 6,000 tokens. "
    "Costs 1 page per page read, as separate calls would."
)


# The remote MCP deep_search and research (mcp_mount) also take `output_schema`; the stdio client does not (yet).
OUTPUT_SCHEMA_NOTE = (
    "To get named fields instead of prose, pass `output_schema`: a JSON Schema object whose "
    "properties are strings, numbers, integers, booleans or arrays of those (with `description`, "
    "`enum`, `required`). The reply adds `data` (the filled object, validated against your schema) "
    "and `fields` (per field: `value`, `source` url, `quote` - the source's exact words - and "
    "`date`). A text or number value is in its quote; an enum or boolean is read from it, so check "
    "its quote. A field the sources do not state is null with no source, never a guess; if the "
    "fields could not be filled at all, `data` is null and `data_note` says why. Costs nothing extra."
)


# ─── deep_search ────────────────────────────────────────────────────────────

DEEP_SEARCH = {
    "name": "deep_search",
    "title": "Deep search",
    "description": (
        "Search the web across several pages to answer a question in ONE call: it runs a search, "
        "fetches several of the top result pages, ranks passages across all of them, and returns the "
        "few verbatim slices most relevant to your question. Use this for a question that needs reading "
        "and comparing MULTIPLE pages (\"which databases use X and how do they differ\", \"what do "
        "reviewers say about Y\") instead of running web_search and then many fetch calls yourself - it "
        "does that multi-page reading for you and hands back only what fits your context window. Do NOT "
        "use it for a quick fact a single search snippet already answers (use web_search), or to read "
        "ONE page whose URL you already have (use fetch). Returns `passages` (verbatim, ranked, each "
        "with its source `url`) - it returns EVIDENCE, not a written answer: YOU read the passages and "
        "compose the answer, and YOU decide whether they actually answer your question (grounder does "
        "not judge that - it depends on what you are really asking). If the passages do not contain the "
        "answer, say so rather than guessing. If you would rather be handed prose than read the "
        "evidence yourself, set `include_answer: true` and the reply ALSO carries `answer` - a short "
        "summary written from those same passages. It is not checked after it is written, so check "
        "important facts, above all numbers and units, against the passage each one cites before you "
        "repeat them. When there is no answer, `answer` is null and `answer_note` says "
        "why. It costs no extra pages. "
        "The pack is capped to fit your context window "
        "(`max_tokens`, default 1500) so it won't overflow a small local model. Slower than a single "
        "fetch (it reads several pages). Costs 1 page per page read, never more than `max_fetches` "
        "(default 6): it may read up to 10 pages, the rest are free, and `pages_billed` says what was "
        "charged. `score` and `retrieval_relevance` say how close the text is to your question's "
        "topic (a project's own release record is always 1.0), not whether it answers it: a question "
        "with no answer can still score 0.7."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "The question to answer from the web, in natural language.",
                "minLength": 1,
                "maxLength": 2048,
            },
            "max_fetches": {
                "type": "integer",
                "description": "Cap on pages billed, and on protected pages read. Up to 10 pages may be "
                               "read; those past the cap are free. Default 6.",
                "minimum": 1,
                "maximum": 12,
                "default": 6,
            },
            "max_tokens": {
                "type": "integer",
                "description": "Cap the returned evidence pack to ~this many tokens so it fits your "
                               "model's context window (estimated ~4 chars/token). Default 1500.",
                "minimum": 100,
                "maximum": 4000,
                "default": 1500,
            },
        },
        "required": ["query"],
        "additionalProperties": False,
    },
    "outputSchema": {
        "description": ("{ passages: [{text, score, url}], pages_fetched, pages_billed, pages_attempted, "
                        "rounds, retrieval_relevance, stop_reason, request_id }"),
    },
}


RESEARCH = {
    "name": "research",
    "title": "Research",
    "description": (
        "INVESTIGATE an open question that has no ready-made answer sitting on any single page - the "
        "kind you would hand to a research analyst, not look up. The model DRIVES an iterative loop: "
        "it plans what to find, searches, reads the best PRIMARY sources, notices what is STILL "
        "missing, searches again, and reasons to a GROUNDED conclusion - or reports honestly that the "
        "web does not support one. Reach for it when the answer must be WORKED OUT, not retrieved: "
        "open/analytical (\"is RAG becoming obsolete as context windows grow to millions of tokens?\"), "
        "contested (\"have LLM scaling laws hit diminishing returns, and why?\"), or multi-part where "
        "the answer is spread across sources one search will not all surface (\"how do Tavily, Exa and "
        "Firecrawl differ on pricing AND what each returns\"). deep_search reads what ONE search "
        "surfaced; research works out what to search for at all and synthesizes an answer no single "
        "page states. Do NOT use it for a quick fact (web_search), a known page (fetch), or a question "
        "one search settles (deep_search) - it is slower and spends one of a small monthly allowance. "
        "It runs for a MINUTE OR MORE and is delivered by polling: if the reply is "
        "`{\"state\": \"researching\"}`, the work is still going - call again with the SAME query "
        "until you get the report. "
        "Returns a cited evidence pack (`passages` with source urls) and, by default, a grounded "
        "`answer` written from those passages and checked against them by a second model call. That check "
        "can miss errors, so confirm what matters in the passages; `parts` says how well each part was "
        "covered and what is `missing`. Billed as ONE research run against your plan's monthly allowance, ONLY when it "
        "completes; polling is free."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "The open question to investigate, in natural language - the kind "
                               "with no ready-made answer to look up.",
                "minLength": 1,
                "maxLength": 2048,
            },
            "max_tokens": {
                "type": "integer",
                "description": "Cap the returned evidence pack to ~this many tokens. Default 1200 "
                               "(research spans more sources than deep_search).",
                "minimum": 100,
                "maximum": 4000,
                "default": 1200,
            },
            "include_answer": {
                "type": "boolean",
                "description": "Return a grounded written `answer` alongside the passages. Default "
                               "true (discovery usually implies you want the synthesis).",
                "default": True,
            },
        },
        "required": ["query"],
        "additionalProperties": False,
    },
    "outputSchema": {
        "description": ("while running: { state: 'researching', progress }. when done: "
                        "{ state: 'done', query, answer, passages: [{text, score, url}], rounds, "
                        "pages_read, research_used_this_month, research_cap, request_id }"),
    },
}


# ─── Tool registry ────────────────────────────────────────────────────────────

# MCP ToolAnnotations for every tool: they only read the live web, so clients (ChatGPT) don't ask
# the user to confirm each call as a write action.
ANNOTATIONS = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": False,
               "openWorldHint": True}

ALL_TOOLS: list[dict[str, Any]] = [
    WEB_SEARCH,
    FETCH,
    DEEP_SEARCH,
    RESEARCH,
]


def get_tool_by_name(name: str) -> dict[str, Any] | None:
    """Look up a tool definition by its MCP name."""
    for tool in ALL_TOOLS:
        if tool["name"] == name:
            return tool
    return None


# ─── Example responses (for docs + MCP server testing) ────────────────────────

# Verified against the 20 Phase 1 samples. Production response shape per SCHEMA.md.
EXAMPLE_RESPONSES = {
    "research": {
        "input": {"query": "how do Tavily, Exa and Firecrawl differ in pricing and what each returns"},
        "output_sketch": {
            "while_running": {"state": "researching", "progress": {"round": 2, "looking_for": "Exa pricing"}},
            "when_done": {"state": "done", "query": "...", "answer": "...",
                          "passages": [{"text": "...", "score": 0.87, "url": "https://exa.ai/pricing"}],
                          "rounds": 3, "pages_read": 9,
                          "research_used_this_month": 4, "research_cap": 100},
        },
    },
    "web_search": {
        "input": {"query": "best wireless headphones 2026", "region": "us"},
        "output_sketch": {
            "schema_version": "0.1.0",
            "query": "best wireless headphones 2026",
            "results": [
                {
                    "position": 1,
                    "title": "The Best Wireless Headphones for 2026",
                    "url": "https://www.rtings.com/headphones/...",
                    "domain": "www.rtings.com",
                    "snippet": "Our top pick is the Sony WH-1000XM6...",
                },
                "...",
            ],
        },
    },
    "fetch": {
        "input": {"url": "https://www.rtings.com/headphones/...", "clean": True},
        "output_sketch": {
            "success": True,
            "status": 200,
            "tier": 1,
            "content": "# The Best Wireless Headphones for 2026\n\nOur top pick is the Sony WH-1000XM6...",
            "content_chars": 6213,
            "elapsed_ms": 180,
            "request_id": "req_...",
        },
    },
    "deep_search": {
        "input": {"query": "which production databases use the Raft consensus algorithm?"},
        "output_sketch": {
            "query": "which production databases use the Raft consensus algorithm?",
            "passages": [
                {"text": "YugabyteDB uses the Raft consensus algorithm for leader election and "
                         "data replication...", "score": 0.84, "url": "https://www.yugabyte.com/..."},
                "...",
            ],
            "pages_fetched": 2,
            "pages_billed": 2,
            "retrieval_relevance": 0.84,
            "request_id": "req_...",
        },
    },
}


# ─── Errors per tool ──────────────────────────────────────────────────────────

# When a tool fails, the MCP server returns an error response that the LLM can branch on.
# These are the documented failure cases by tool.

ERROR_CASES = {
    "web_search": [
        ("invalid_request", "query missing or > 2048 chars"),
        ("rate_limited", "Customer per-key rate limit exceeded"),
        ("quota_exceeded", "API key has no remaining credits"),
        ("search_budget_reached", "made the plan's monthly searches (twice its pages, empty searches included); resets next month"),
        ("timeout", "the search backend did not answer in time; retry"),
        ("internal_error", "the search backend was unavailable"),
    ],
    "fetch": [
        ("invalid_request", "url missing or > 2048 chars"),
        ("rate_limited", "Customer per-key rate limit exceeded"),
        ("quota_exceeded", "API key has no remaining credits"),
        ("upgrade_required", "the page needs protected retrieval, which this key does not have (the shared "
                             "demo key, or Free once its shared monthly supply is used)"),
        ("protected_cap_reached", "the page needs protected retrieval and the plan's protected pages "
                                  "for this month are used; easy pages still work"),
        ("fetch_failed", "the page could not be read (blocked, empty, or unreachable) - it is "
                         "reported as a failure rather than returned as content"),
    ],
    "deep_search": [
        ("invalid_request", "query missing or > 2048 chars"),
        ("rate_limited", "Customer per-key rate limit exceeded"),
        ("quota_exceeded", "API key ran out of credits mid-fan-out"),
        ("search_budget_reached", "made the plan's monthly searches (twice its pages, empty searches included); resets next month"),
        ("internal_error", "the search or fetch backend was unavailable"),
    ],
    "research": [
        ("invalid_request", "query missing or > 2048 chars"),
        ("rate_limited", "too many research jobs kicked off at once (per-minute gate)"),
        ("research_cap_reached", "used the plan's monthly research allowance; resets next month"),
        ("search_budget_reached", "made the plan's monthly searches (twice its pages, empty searches included); resets next month"),
        ("upgrade_required", "research is not included in this plan"),
        ("research_failed", "the run could not complete; try again"),
    ],
}
