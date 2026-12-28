# Verification

Use Python 3.12, uv, Node 24, PostgreSQL 17 and Redis. Create an empty disposable database ending in _test. Set APP_ENV=test, DATABASE_URL to its postgresql+asyncpg URL, and REDIS_URL to a dedicated test instance or database.

~~~sh
cd backend
uv sync --frozen
uv run alembic upgrade head
uv run alembic check
uv run ruff check app tests
uv run ruff format --check app tests
uv run mypy app
uv run python -m pytest -q --cov=app --cov-report=term-missing
cd ../frontend
npm ci
npm run lint
npm run typecheck
npm test
npm run build
npx playwright install chromium
npm run e2e
~~~

Browser tests target a separate running demo on localhost:3000. Use a disposable demo because the browser writes real records. The test suite exercises concurrent connections against PostgreSQL. The coverage configuration includes greenlet context switches made by SQLAlchemy. See [acceptance](acceptance-report.md).
