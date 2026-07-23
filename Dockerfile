# Image for running the Grounder MCP server (stdio). Used by Glama's checks and by anyone who
# wants to run the client in a container. The client is a thin stdio server: `tools/list` is
# served from static tool definitions with NO network and NO API key, so introspection works out
# of the box. Actually CALLING a tool needs a real GROUNDER_API_KEY (free at https://grounder.dev).
FROM python:3.12-slim
WORKDIR /app
COPY . /app
RUN pip install --no-cache-dir .
# Placeholder so nothing trips at startup; introspection (initialize + tools/list) needs no real key.
ENV GROUNDER_API_KEY=set-your-grounder-api-key
ENTRYPOINT ["grounder-mcp"]
