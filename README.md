# Distributed-and-Enterprise-Software-Development
UWE Module

## Camunda workers

The executable BPMN models live in `processes/` (`Diagrams/` keeps the documentation copies). `workers/` holds one Python package of job workers per process, all using `camunda-orchestration-sdk` 9.x (Camunda 8.9).

```text
processes/                  deployable models and forms, grouped by process
  customer-tracing/         customer-tracing-marketplace, customer-tracing-customer
  food-quality-incident-management/   producer and marketplace incident processes
local/docker-compose.yaml   optional local Camunda 8.9
local/catalog.demo.json      sample marketplace catalogue for MongoDB
workers/
  camunda_config.py         shared settings loader (CAMUNDA_ENV)
  catalog.py                read existing products, orders and customers
  seed_catalog.py           load sample or user-supplied catalogue records
  deploy.py                 deploy processes/ to the selected environment
  run_workers.py            run every package's workers at once
  start_process.py          start an instance of any deployed process
  local.env                 settings for the local Camunda (no secrets)
  credentials.env.example   template for the cloud credentials
  credentials.enc.env       sops-encrypted cloud credentials (once created)
  incident/  customer-tracing/  coffee-shop/   main.py + workers.py per process
```

`workers/coffee-shop/` is an example and will be removed once our own workers are complete.

The customer tracing workers have a process-variable demo with simulated
notifications and responses. See [processes/customer-tracing/README.md](processes/customer-tracing/README.md)
for the input contract, linked forms, and how to run it.

The food quality incident process has a connected producer and marketplace
demo. See [processes/food-quality-incident-management/README.md](processes/food-quality-incident-management/README.md)
for its forms, worker inputs, and run steps.

### Environments

Every script reads `CAMUNDA_ENV`:

| `CAMUNDA_ENV` | Cluster | Settings file | Secrets needed |
| --- | --- | --- | --- |
| `cloud` (default) | the team's Camunda SaaS cluster | `workers/credentials.env` (gitignored) | yes, see [docs/SECRETS.md](docs/SECRETS.md) |
| `local` | Camunda 8.9 in Docker on your machine | `workers/local.env` (committed) | no |

Variables already exported in your shell override the file. A missing or incomplete setup stops with an error rather than silently connecting somewhere else.

### Setup

- **Developers:** use the Nix dev shell (macOS, Linux, or Windows through WSL2). `nix develop` (or `direnv allow`) gives Python 3.12, sops and the other tools, and creates `workers/.venv` automatically. Get cloud credentials with `make decrypt`. Full instructions: [docs/SECRETS.md](docs/SECRETS.md).
- **Without Nix** (markers, or plain Python on macOS/Linux/Windows): Python 3.10 or newer plus either a provided `credentials.env` or Docker. See [docs/RUNNING-WITHOUT-NIX.md](docs/RUNNING-WITHOUT-NIX.md).

Never commit `workers/credentials.env`. It is gitignored; only the encrypted `credentials.enc.env` belongs in git.

### Everyday commands

Run from the repository root. Add `CAMUNDA_ENV=local` to use the local Camunda.

| Make | Plain command (any OS) | What it does |
| --- | --- | --- |
| `make up` / `make down` | `docker compose -f local/docker-compose.yaml up -d` / `down` | start/stop local Camunda and MongoDB (Operate and Tasklist at <http://localhost:8080>, login `demo`/`demo`) |
| `make seed` | `python workers/seed_catalog.py` | load the sample product, producer, orders and customer into local MongoDB |
| `make deploy` | `python workers/deploy.py` | deploy everything in `processes/` |
| `make workers` | `python workers/run_workers.py` | run all job workers until Ctrl+C |
| `make start PROCESS=customer-tracing-marketplace VARS='{"reportID":"R-1"}'` | `python workers/start_process.py customer-tracing-marketplace --var reportID=R-1` | start a process instance |
| `make decrypt` | `sops decrypt --output workers/credentials.env workers/credentials.enc.env` | decrypt the cloud credentials |

A single package can still be run on its own, e.g. `python workers/incident/main.py`.

The local MongoDB is available at `mongodb://localhost:27017` from the host,
including workers running outside Docker. Containers on the Compose network,
including Camunda, can reach it at `mongodb://mongodb:27017`.

`DaESD.Products`, `DaESD.Producers`, `DaESD.Orders` and `DaESD.Customers` are
the source catalogue for `workers/new_case.py`. Run `make seed` once after
`make up` to load the sample records in `local/catalog.demo.json`. The seed
command upserts records by their ID; running it again updates those IDs and
leaves unrelated records alone. To use your own data, copy that file to
`local/catalog.local.json` (gitignored), edit the records, then run
`workers/.venv/bin/python workers/seed_catalog.py local/catalog.local.json`.
An order needs an `orderID`, `customerID` and `items` with `productID`; the
customer, product and producer records use the same IDs to link together.
The intake looks up a product and its matching orders and customers, then
passes a snapshot into Camunda. Other direct process starts can still supply
records as process variables.

With `CAMUNDA_ENV=local`, each successful incident or customer tracing job saves its
outputs to `DaESD.IncidentManagement` or `DaESD.CustomerTracing` before completing
in Camunda. Each process instance has one document keyed by its Camunda instance
key (a string). Related instances share a `reportID`. Human tasks can pause a run
between writes. Workers use `MONGODB_URI` from `workers/local.env` or the shell.
Refresh an existing Python environment with `python -m pip install -r workers/requirements.txt`.

To inspect the source catalogue or a case after running either demo, use:

```bash
docker compose -f local/docker-compose.yaml exec mongodb mongosh DaESD
```

```javascript
db.Products.find()
db.Orders.find({"items.productID": "P-ALMOND-1"})
db.Customers.find()
db.CustomerTracing.find({reportID: "INC-001"})
db.IncidentManagement.find({reportID: "INC-DEMO-001"})
```

Example local session:

```bash
make up
make seed
make deploy CAMUNDA_ENV=local
CAMUNDA_ENV=local workers/.venv/bin/python workers/run_workers.py incident customer-tracing  # leave running
workers/.venv/bin/python workers/new_case.py tracing  # in a second terminal
```

### Create a fresh local case

Start Docker, load the source catalogue and deploy the workflows with
`make up`, `make seed` and `make deploy CAMUNDA_ENV=local`.
In one terminal, keep both worker packages running:

```bash
CAMUNDA_ENV=local workers/.venv/bin/python workers/run_workers.py incident customer-tracing
```

In another terminal, choose the intake for the workflow you want:

```bash
workers/.venv/bin/python workers/new_case.py incident
# Or start customer tracing directly:
workers/.venv/bin/python workers/new_case.py tracing
```

Enter a product ID already in `DaESD.Products` (the sample is `P-ALMOND-1`),
then the incident details. The intake reads the product name, producer,
matching orders and customers from MongoDB; it does not ask you to re-enter
those records. Direct tracing requires at least one stored order for the product.
Each submission gets a fresh report ID.
The command starts Camunda and waits for the worker-written incident record
or affected orders to appear in MongoDB, then prints the saved document.
Continue human decisions in the local Camunda Tasklist.
