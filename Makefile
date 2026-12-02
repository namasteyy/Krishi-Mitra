.DEFAULT_GOAL := help
PY ?= python3

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'

install: ## Install runtime + dev dependencies
	$(PY) -m pip install -r requirements-dev.txt

dev: ## Run the server with auto-reload on :8000
	uvicorn krishi.main:app --reload

test: ## Run the test suite
	$(PY) -m pytest

lint: ## Lint and check formatting
	ruff check .
	ruff format --check .

format: ## Auto-format and fix lint issues
	ruff format .
	ruff check . --fix

check: lint test ## Everything CI runs

docker: ## Build and run the Docker image with .env
	docker build -t krishi-mitra .
	docker run --rm -p 8000:8000 --env-file .env krishi-mitra

.PHONY: help install dev test lint format check docker
