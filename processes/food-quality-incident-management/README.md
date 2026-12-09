# Food quality incident demo

`food-quality-incident-management.bpmn` contains executable producer and
marketplace processes. Its 16 job types use `workers/incident/` and its 11
Camunda Forms are in this folder. The producer report starts the marketplace
process by message. Investigation findings and suspension notices also use
messages. A confirmed risk calls `customer-tracing-marketplace`.

Workers use process variables for product and incident data. Local workers also
save their results in MongoDB under `DaESD.IncidentManagement`. Messages notify simulated
processes, and customer tracing does not send real email.

For a new local case, `workers/new_case.py incident` reads the product,
producer, matching orders and customers from MongoDB before starting the
producer process. Run `make seed` first for the sample data, or load your own
catalogue file with `workers/seed_catalog.py`.

## Run

From the repository root, first deploy all forms and both process diagrams.
The cloud cluster is the default; set `CAMUNDA_ENV=local` on each command for
local Camunda.
The supplied incident diagram targets Camunda 8.10; the repository's local
Docker stack is 8.9. Both incident processes have been deployed to that local stack.

```bash
workers/.venv/bin/python workers/deploy.py
workers/.venv/bin/python workers/run_workers.py incident customer-tracing
```

Leave the workers running. In another terminal, start a producer report:

```bash
workers/.venv/bin/python workers/start_process.py food-quality-incident-producer \
  --vars "$(cat processes/food-quality-incident-management/demo.json)"
```

Use a new `reportID` for each run. It is the message correlation key and part
of the stable message IDs.

## Human tasks

The demo pauses for decisions in Camunda Tasklist. The producer enters
`findingSummary` in **Provide Investigation Findings**. In the marketplace,
**Assess Incident Risk** submits `riskConfirmed`; if true, **Authorise Product
Suspension** must submit `suspensionAuthorised=true`. After customer tracing
finishes, **Review Incident Resolution** submits `readyForClosure`, and
**Approve Incident Closure** submits `closureApproved=true`.

If the product is not found in `products`, **Investigate Unidentified Product**
can submit a corrected `productID` and `productIdentified=true`. The corrected
ID must exist in `products`. If the producer finding has not arrived within two
days, **Escalate Missing Investigation Response** submits `sufficientEvidence`
to choose manual review or risk assessment.

The customer tracing subprocess has its own human tasks and form contract in
[`../customer-tracing/README.md`](../customer-tracing/README.md).

The input fixture supplies the incident, products, producers, orders, and
customers. These are demo records; connecting a real catalogue, producer
system, and incident store requires adapters that replace the process-variable
operations in `workers/incident/incident_logic.py`.
