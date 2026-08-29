
.PHONY: up down logs restart build test test-backend test-sandbox migrate migration ps clean eval eval-judged

## Bring up the full local stack (Postgres, backend, sandbox-app, frontend)
up:
	docker compose up --build -d

## Tear down the stack (containers only, volumes preserved)
down:
	docker compose down

## Tail logs from every service
logs:
	docker compose logs -f

## Restart every service
restart:
	docker compose restart

## Rebuild all images without cache
build:
	docker compose build --no-cache

## Run the full backend test suite (Module 1 unit tests + Module 2 integration tests)
test-backend:
	cd backend && PYTHONPATH=. python -m pytest tests/ -v

## Run the sandbox-app test suite
test-sandbox:
	cd sandbox-app && PYTHONPATH=. python -m pytest tests/ -v

## Run everything
test: test-backend test-sandbox

## Run the evaluation harness against the golden dataset (deterministic keyword grading -
## free on Groq's free tier, no payment method required)
eval:
	docker compose exec backend python -m app.eval.runner

## Same, but also grades with an LLM judge for semantic credit (extra Groq calls, still free)
eval-judged:
	docker compose exec backend python -m app.eval.runner --judge

## Apply pending Alembic migrations against the running Postgres container
migrate:
	docker compose exec backend alembic upgrade head

## Generate a new Alembic migration from model changes: make migration name="add foo column"
migration:
	docker compose exec backend alembic revision --autogenerate -m "$(name)"

## Show container status
ps:
	docker compose ps

## Remove containers, networks, and the Postgres data volume - full reset
clean:
	docker compose down -v
