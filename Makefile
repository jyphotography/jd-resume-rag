.PHONY: install ingest run eval eval-retrieval eval-llm test lint up down

install:
	uv sync --extra dev

ingest:
	uv run python -m ingest.pipeline

run:
	uv run python -m app.dashboard

test:
	uv run pytest evals/deterministic -q

eval-retrieval:
	uv run python -m evals.retrieval_eval

eval-llm:
	uv run python -m evals.llm_eval

eval: test eval-retrieval

lint:
	uv run ruff check app ingest evals

up:
	docker compose up --build -d

down:
	docker compose down
