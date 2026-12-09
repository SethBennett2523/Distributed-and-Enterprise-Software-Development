# Running the workers without Nix

For markers and anyone who does not use the Nix dev shell. Works on macOS, Linux, and Windows with plain Python.

## Requirements

- Python 3.10 or newer (tested with 3.12 and 3.14)
- **Either** a `credentials.env` for the Camunda SaaS cluster (provided with the submission) **or** Docker Desktop / Docker Engine / Podman to run Camunda locally

## 1. Install

macOS / Linux:

```bash
cd workers
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Windows (PowerShell):

```powershell
cd workers
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

If PowerShell refuses to run the activation script, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, or use `.venv\Scripts\activate.bat` from `cmd`.

## 2. Choose a Camunda environment

### Option A: the cloud cluster (credentials.env)

Copy the `credentials.env` you were given to `workers/credentials.env`. That is all: `CAMUNDA_ENV` defaults to `cloud`.

### Option B: local Camunda in Docker (no credentials)

From the repository root:

```bash
docker compose -f local/docker-compose.yaml up -d
```

Wait about a minute until <http://localhost:8080> shows the login page (user `demo`, password `demo`). Then set `CAMUNDA_ENV=local` in every terminal you use:

```bash
export CAMUNDA_ENV=local        # macOS / Linux
```

```powershell
$env:CAMUNDA_ENV = "local"      # Windows PowerShell
```

Stop it later with `docker compose -f local/docker-compose.yaml down`.

To use the database-backed case intake, load the sample marketplace records
after starting Docker:

```bash
python workers/seed_catalog.py
```

The sample product ID is `P-ALMOND-1`. To load your own products, producers,
orders and customers, copy `local/catalog.demo.json` to
`local/catalog.local.json`, edit it, and pass that path to `seed_catalog.py`.

## 3. Run

From the repository root, with the virtual environment active (on Windows use `\` instead of `/` if you prefer):

| Task | Command |
| --- | --- |
| Deploy the models in `processes/` | `python workers/deploy.py` |
| Run all job workers (Ctrl+C to stop) | `python workers/run_workers.py` |
| Run one package's workers | `python workers/incident/main.py` |
| Start a process instance | `python workers/start_process.py customer-tracing-marketplace --var reportID=R-1` |
| Create a case from local MongoDB records | `python workers/new_case.py tracing` or `python workers/new_case.py incident` |

Keep the workers running in one terminal and start instances from another. Progress is visible in Operate (<http://localhost:8080/operate> locally, or the cluster's Operate in the Camunda Console).

On macOS/Linux, `make deploy`, `make workers` and `make start PROCESS=...` do the same (see the `Makefile`).
