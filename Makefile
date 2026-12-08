.PHONY: install lint format typecheck test test-unit test-integration check up down logs migrate revision clean

install:
	uv sync

lint:
	uv run ruff check .
	uv run ruff format --check .

format:
	uv run ruff check --fix .
	uv run ruff format .

typecheck:
	uv run mypy

test:
	uv run pytest

test-unit:
	uv run pytest tests/unit

test-integration:
	uv run pytest tests/integration

# What CI runs, minus the Docker-dependent tests.
check: lint typecheck test-unit

up:
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f api

migrate:
	uv run alembic upgrade head

# Usage: make revision m="add seats table"
revision:
	uv run alembic revision --autogenerate -m "$(m)"

clean:
	docker compose down -v
