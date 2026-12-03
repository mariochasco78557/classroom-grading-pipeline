.DEFAULT_GOAL := help
.PHONY: help install lint format typecheck test cover check demo golden fixtures screenshot lock audit clean

help:  ## List the targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

install:  ## Install the locked environment (all extras)
	uv sync --locked --all-extras

lint:  ## ruff lint and format check
	uv run ruff check .
	uv run ruff format --check .

format:  ## Apply ruff formatting and safe fixes
	uv run ruff check --fix .
	uv run ruff format .

typecheck:  ## mypy --strict on src/
	uv run mypy

test:  ## Run the test suite
	uv run pytest

cover:  ## Tests with the coverage thresholds used in CI
	uv run pytest --cov
	uv run coverage report --include="src/classroom_grading/rules/*,src/classroom_grading/transport.py,src/classroom_grading/radar.py" --fail-under=90

check: lint typecheck cover demo  ## Everything CI runs, locally

demo:  ## Run the whole pipeline on the synthetic fixtures (no account, no network)
	uv run cgp demo
	@diff -u examples/expected/summary.csv out/demo/summary.csv && diff -u examples/expected/radar.md out/demo/radar.md && diff -u examples/expected/tracking.csv out/demo/tracking.csv && echo "golden outputs match"

golden:  ## Refresh examples/expected from a demo run (shows the diff first)
	uv run cgp demo
	-diff -u examples/expected/summary.csv out/demo/summary.csv
	-diff -u examples/expected/radar.md out/demo/radar.md
	-diff -u examples/expected/tracking.csv out/demo/tracking.csv
	cp out/demo/summary.csv out/demo/radar.md out/demo/tracking.csv examples/expected/

fixtures:  ## Regenerate the synthetic fixtures (deterministic; must not change)
	uv run python scripts/make_fixtures.py

screenshot:  ## Regenerate docs/assets/cli-demo.svg with rich
	uv run python scripts/make_screenshot.py

lock:  ## Refresh uv.lock and the hashed requirements export
	uv lock
	uv export --frozen --format requirements-txt --hashes --no-emit-project --all-extras --no-dev -o requirements.lock.txt

audit:  ## Known-vulnerability scan of the locked runtime dependencies
	uv run pip-audit -r requirements.lock.txt --require-hashes --disable-pip

clean:  ## Remove generated outputs and caches
	rm -rf out .pytest_cache .mypy_cache .ruff_cache .hypothesis .coverage htmlcov dist build
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
