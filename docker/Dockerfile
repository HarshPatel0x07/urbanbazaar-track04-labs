# Base images are pinned by digest, so a moved tag cannot change them. Update them in a reviewed change.
ARG PYTHON=python:3.14.10-slim-trixie
ARG PYTHON_DIGEST=sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604
ARG UV=ghcr.io/astral-sh/uv:0.13.9
ARG UV_DIGEST=sha256:d3b601f0c7b118bc1753febf7c41cc80981df678445e0254284eecf84db79a7d

FROM ${UV}@${UV_DIGEST} AS uv

FROM ${PYTHON}@${PYTHON_DIGEST} AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1
WORKDIR /app
# Dependencies first: this layer is reused until the lock or the project file changes.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
# Then the code, which changes far more often.
COPY README.md ./
COPY src ./src
RUN uv sync --locked --no-dev --no-editable

FROM ${PYTHON}@${PYTHON_DIGEST}
RUN groupadd --gid 10001 loader && useradd --uid 10001 --gid 10001 --no-create-home loader
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY config ./config
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1
USER 10001:10001
ENTRYPOINT ["ub-loader", "--config", "/app/config/ub_loader.toml"]
CMD ["--help"]
