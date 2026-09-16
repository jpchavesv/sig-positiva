.PHONY: up down logs migrate test lint seed-demo create-admin

up:
	docker compose up --build

down:
	docker compose down

logs:
	docker compose logs -f

migrate:
	docker compose run --rm migrate

test:
	docker compose run --rm api pytest
	docker compose run --rm web pnpm test

lint:
	docker compose run --rm api ruff check app tests
	docker compose run --rm api mypy app
	docker compose run --rm web pnpm run lint

seed-demo:
	docker compose run --rm api python -m app.cli seed-demo

create-admin:
	docker compose run --rm api python -m app.cli create-admin
