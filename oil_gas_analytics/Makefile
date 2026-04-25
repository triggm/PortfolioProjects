SHELL := /bin/bash
VENV  := .venv
PY    := $(VENV)/bin/python
PIP   := $(VENV)/bin/pip
FLAG  := 01_production_optimization

.PHONY: help setup db-up db-down seed schema analyze dashboard notebook test clean

help:
	@echo "Common targets:"
	@echo "  make setup       - create venv, install deps"
	@echo "  make db-up       - start postgres in docker"
	@echo "  make db-down     - stop postgres"
	@echo "  make schema      - apply flagship DDL"
	@echo "  make seed        - generate synthetic data + load into postgres"
	@echo "  make analyze     - fit decline curves, score anomalies, segment wells"
	@echo "  make dashboard   - launch streamlit dashboard"
	@echo "  make notebook    - launch jupyter lab"
	@echo "  make test        - run pytest"

$(VENV)/bin/activate:
	python3.11 -m venv $(VENV)
	$(PIP) install --upgrade pip wheel

setup: $(VENV)/bin/activate
	$(PIP) install -r $(FLAG)/requirements.txt

db-up:
	docker compose up -d
	@echo "Waiting for postgres to be ready..."
	@until docker exec ogx_postgres pg_isready -U ogx -d ogx >/dev/null 2>&1; do sleep 1; done
	@echo "Postgres ready on port $${POSTGRES_PORT:-5544}"

db-down:
	docker compose down

schema: db-up
	$(PY) -m $(FLAG).pipelines.orchestrator schema

seed: schema
	$(PY) -m $(FLAG).pipelines.orchestrator seed

analyze:
	$(PY) -m $(FLAG).pipelines.orchestrator analyze

dashboard:
	$(VENV)/bin/streamlit run $(FLAG)/dashboard/app.py --server.port=$${DASHBOARD_PORT:-8501}

notebook:
	$(VENV)/bin/jupyter lab --notebook-dir=$(FLAG)/notebooks

test:
	$(VENV)/bin/pytest $(FLAG)/tests -v

clean:
	rm -rf $(VENV) **/__pycache__ .pytest_cache
