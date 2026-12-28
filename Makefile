setup:
	python3 scripts/setup.py
up demo: setup
	docker compose up --build -d
down:
	docker compose down
restart:
	docker compose restart
logs:
	docker compose logs -f --tail=100
migrate:
	docker compose run --rm migrate alembic upgrade head
seed:
	docker compose run --rm migrate python -m app.demo.seed
test:
	cd backend && uv run pytest --cov=app
	cd frontend && npm test
lint:
	cd backend && uv run ruff check app tests && uv run ruff format --check app tests
	cd frontend && npm run lint
format:
	cd backend && uv run ruff format app tests
	cd frontend && npm run format
typecheck:
	cd backend && uv run mypy app
	cd frontend && npm run typecheck
backup:
	sh scripts/db.sh backup
restore:
	sh scripts/db.sh restore "$(FILE)"
