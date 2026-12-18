.PHONY: setup check demo benchmark
setup:
	uv sync --locked --extra dev
check:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy src
	uv run coverage run --branch --source=futureslab -m pytest
	uv run coverage report
demo:
	uv run futureslab demo
benchmark:
	uv run python benchmarks/run.py
