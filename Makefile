.PHONY: install test run auth docker-build clean

install:
	pip install -e ".[dev]"

test:
	pytest -v

run:
	uvicorn src.kushagra_ai.server:app --reload --port 8000

auth:
	PYTHONPATH=src python -m kushagra_ai.cli auth activate --user "Kushagra Gupta"

docker-build:
	docker build -t mcp-safari-agent:latest .

clean:
	rm -rf .pytest_cache __pycache__ src/__pycache__ tests/__pycache__
