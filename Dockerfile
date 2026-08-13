# Image for running the Grounder MCP server (stdio). Used by Glama's checks and by anyone who wants
# to run the client in a container. The client is a thin stdio server: `tools/list` is served from
# static tool definitions with NO network needed, so introspection works out of the box. With no
# GROUNDER_API_KEY set it falls back to a shared, rate-limited public demo key, so actually CALLING
# a tool works too - zero config. Set your own free key (https://grounder.dev) for real use.
FROM python:3.12-slim
WORKDIR /app
COPY . /app
RUN pip install --no-cache-dir .
ENTRYPOINT ["grounder-mcp"]
