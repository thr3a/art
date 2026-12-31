# ref: https://docs.astral.sh/uv/guides/integration/docker/
FROM python:3.14-slim

ENV TZ=Asia/Tokyo
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV UV_COMPILE_BYTECODE=1
ENV UV_LINK_MODE=copy

COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv

WORKDIR /app

RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-install-project --no-dev

COPY . /app

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev

# parquet (data/) と索引はイメージに含めず、ホストのディレクトリをマウントする (config/deploy.yml)
ENV WIKIART_DATA_DIR=/wikiart/data
ENV WIKIART_INDEX=/wikiart/wikiart-index.duckdb
ENV WIKIART_THUMBS=/wikiart/wikiart-thumbs.sqlite
ENV WIKIART_METADATA=/wikiart/wikiart-metadata.sqlite
# ブックマークなど書き込むデータは別の読み書き可能なマウント
ENV WIKIART_APP_DB=/userdata/app.sqlite

EXPOSE 41000

CMD ["/app/.venv/bin/wikiart", "--port", "41000"]
