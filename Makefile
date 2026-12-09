# Developer shortcuts. Every target is a thin wrapper around a plain command,
# so the same thing works without make (e.g. on Windows): see README.md.
#
#   make up | down | logs             local Camunda 8 (local/docker-compose.yaml)
#   make venv                         create workers/.venv and install requirements (no Nix)
#   make seed                         load sample products, orders and customers into local MongoDB
#   make deploy                       deploy forms and BPMN in processes/ subfolders
#   make workers                      run all job workers against CAMUNDA_ENV
#   make start PROCESS=<id> [VARS='{"k":1}']   start a process instance
#   make decrypt                      sops: workers/credentials.enc.env -> workers/credentials.env
#
# CAMUNDA_ENV=local|cloud (default cloud), e.g. `make deploy CAMUNDA_ENV=local`.

CAMUNDA_ENV ?= cloud
export CAMUNDA_ENV

# Use the project venv if it exists (the Nix shell activates it anyway).
PYTHON ?= $(if $(wildcard workers/.venv/bin/python),workers/.venv/bin/python,python3)
COMPOSE ?= docker compose
COMPOSE_FILE := local/docker-compose.yaml

.PHONY: help up down logs venv seed deploy workers start decrypt

help:
	@sed -n '2,12p' Makefile

up:
	$(COMPOSE) -f $(COMPOSE_FILE) up -d
	@echo "Camunda is starting: Operate/Tasklist on http://localhost:8080 (demo/demo)."
	@echo "Use CAMUNDA_ENV=local for deploy/workers/start."

down:
	$(COMPOSE) -f $(COMPOSE_FILE) down

logs:
	$(COMPOSE) -f $(COMPOSE_FILE) logs -f orchestration

venv:
	python3 -m venv workers/.venv
	workers/.venv/bin/pip install -r workers/requirements.txt

seed:
	$(PYTHON) workers/seed_catalog.py

deploy:
	$(PYTHON) workers/deploy.py

workers:
	$(PYTHON) workers/run_workers.py

start:
ifndef PROCESS
	$(error Usage: make start PROCESS=<process id> [VARS='{"key": "value"}'])
endif
	$(PYTHON) workers/start_process.py $(PROCESS) $(if $(VARS),--vars '$(VARS)')

decrypt:
	sops decrypt --output workers/credentials.env workers/credentials.enc.env
	@echo "Wrote workers/credentials.env (gitignored). Do not commit it."
