# Grounder MCP

A web search MCP server for local models and AI agents. It lets a model in LM Studio, Open WebUI,
Cherry Studio, Claude Desktop, Cursor or any other MCP client search the web and read web pages, and it
returns a cited evidence pack sized to your context window, so an 8-32k local model gets the
passages it needs instead of overflowing.

A thin stdio client for the hosted service at https://grounder.dev - no browser, no scraper,
nothing heavy runs locally. It runs with **no signup** on a shared demo key; add your own free key
(1,500 pages/month, no card) at grounder.dev for real use.

## Install

```bash
uvx grounder-mcp          # or: pip install grounder-mcp
```

## Configure

LM Studio, Claude Desktop, Cursor, or any MCP client. The key is **optional** - omit
it to try Grounder on the shared demo key, or add your own free key from grounder.dev:

```json
{
  "mcpServers": {
    "grounder": {
      "command": "uvx",
      "args": ["grounder-mcp"],
      "env": { "GROUNDER_API_KEY": "gnd_live_your_key" }
    }
  }
}
```

**No install:** clients that take a server URL can use the remote MCP at
`https://grounder.dev/mcp` (streamable HTTP) with `Authorization: Bearer gnd_live_your_key`.
One-click and copy-paste setups for LM Studio, Cherry Studio, VS Code, Cursor, Open WebUI, opencode
and Cline are at https://grounder.dev/connect.

## The four tools

| Tool | What it does |
|---|---|
| `web_search` | Google organic results plus people-also-ask, related searches, and the knowledge graph. The top snippet often already holds the answer. |
| `fetch` | One page as clean markdown, capped to your token budget, plus the final URL after redirects. |
| `deep_search` | One search, read across the pages it surfaces, ranked into a token-capped, cited evidence pack. Optional grounded answer. |
| `research` | Investigates an open question with no ready-made answer: it plans, reads primary sources, notices what is missing, goes back for it, and reasons to a grounded conclusion. |

## Why use it

- **It fits a small context window.** Results come back token-capped, so they slot into an 8-32k
  local model instead of overflowing it. A few raw pages can be 20,000+ tokens (we measured 22,759
  for one query) - enough to make a small model return nothing. With a token-capped pack, a local
  7B model went from 3 of 8 to 7 of 8 correct answers in a small directional test
  ([benchmark](https://grounder.dev/benchmark)).
- **It reads the pages that block scrapers** (paid plans). On 19 deliberately hard pages (Glassdoor,
  Best Buy, Crunchbase and others), Grounder read 15 and Tavily 11 (run 2026-12-11, method on the
  benchmark page).
- **The live page, not a cached copy.** `fetch` reads the actual current page; any caching is short,
  timestamped, and force-refreshable.
- **Flat monthly price, billed in pages.** You only pay for pages actually delivered. No per-call metering.
- **No query content stored**, on every plan, Free included.

## Pricing

Free: 1,500 pages/month, no card. Starter $9/mo, Pro $19/mo. Full table at https://grounder.dev/pricing.

<!-- mcp-name: io.github.rozetyp/grounder -->
