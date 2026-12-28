FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv
WORKDIR /srv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

FROM python:3.12-slim
ENV PATH="/srv/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
RUN useradd --uid 10001 --create-home orderflow
COPY --from=build /srv/.venv .venv
COPY app app
COPY migrations migrations
COPY alembic.ini .
USER orderflow
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000","--no-access-log"]
