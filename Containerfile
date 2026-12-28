FROM ghcr.io/astral-sh/uv:0.13.15 AS uv
FROM python:3.12-slim AS build
COPY --from=uv /uv /uvx /bin/
WORKDIR /app
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_COMPILE_BYTECODE=1
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
RUN uv sync --locked --no-dev --no-editable

FROM python:3.12-slim
RUN groupadd -g 10001 mdocs && useradd -u 10001 -g 10001 -m mdocs \
    && mkdir -p /data && chown 10001:10001 /data
COPY --from=build /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH" MDOCS_DB_PATH=/data/mdocs.sqlite3 \
    MDOCS_CONFIG=/data/config.toml PYTHONUNBUFFERED=1
WORKDIR /data
USER 10001:10001
VOLUME ["/data"]
EXPOSE 8080
ENTRYPOINT ["mdocs"]
CMD ["serve"]
