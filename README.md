# Distributed-and-Enterprise-Software-Development
UWE Module

## Camunda workers

`workers/` holds one Python package per process. All three use `camunda-orchestration-sdk`.

Current file structure:

```text
workers/
  requirements.txt
  credentials.env.example
  incident/
    main.py
    workers.py
  customer-tracing/
    main.py
    workers.py
  coffee-shop/
    camunda_config.py
    main.py
    workers.py
    start_process.py
```

`workers/coffee-shop/` is an example and will be removed when we start adding workers for our two use cases. The example listens for `ProcessPayment`, `SendDelayNotice`, `send_request_for_refund`, and `process_refund`. Deploy a process whose id is `DESD_Coffee_Shop`, then start an instance with `python coffee-shop/start_process.py`.

### Prerequisites

- Python 3.10 or newer

Both coffee-shop commands load `workers/credentials.env` automatically. The file can use `CAMUNDA_REST_ADDRESS` or `ZEEBE_REST_ADDRESS`, along with the OAuth client ID and secret. If you do not already have `workers/credentials.env`, create it from `workers/credentials.env.example` and fill in your cluster settings. Do not copy the example over an existing credentials file. Keep credentials private; the file is gitignored. If no REST address is configured, the example stops with an error instead of connecting to the SDK's localhost default.

### Create the virtual environment and run the coffee-shop example

```bash
cd workers
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python coffee-shop/main.py
```

Only if `credentials.env` does not already exist, create it with `cp credentials.env.example credentials.env`, then fill in the REST address and OAuth credentials before starting the worker.

```bash
cd workers
source .venv/bin/activate
python coffee-shop/start_process.py
```

Deploy the `DESD_Coffee_Shop` process to the same remote cluster before starting an instance. On Windows, activate with `.venv\Scripts\activate`.

Leave the worker terminal open; it stays running until you press Ctrl+C. Each new terminal needs the virtual environment activated again. `.venv/` is local and is not committed.

The other examples can be started from `workers/` with `python incident/main.py` or `python customer-tracing/main.py`; configure their Camunda connection settings in the environment first.
