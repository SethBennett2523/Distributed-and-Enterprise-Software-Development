# Customer tracing demo

The eight job types in `processes/customer-tracing/customer-tracing.bpmn` are handled by
`workers/customer-tracing/workers.py`. This demo uses order and customer records
supplied as process variables. `SendEmail` publishes a `RecallNotification` BPMN
message to the simulated customer pool. It **does not send email**. A simulated
customer can publish `CustomerResponse`; no real person is contacted.

For a new local case, `workers/new_case.py tracing` loads the product, matching
orders and customers from MongoDB before starting the process. Seed the sample
catalogue with `make seed`, or load your own file with `workers/seed_catalog.py`.
Direct calls to `workers/start_process.py` still accept the process variables
described below.

The BPMN uses the form IDs from the supplied Web Modeler export. The nine form
files are in `processes/customer-tracing/`. Their local copies align the decision field keys
with the BPMN and add a missing follow-up outcome field. This repository does
not change forms already published in Camunda Web Modeler or the cluster; deploy
the local form versions before running this BPMN version.

## Run

From the repository root, with the Python environment installed (`make venv`
if needed) and either cloud credentials or local Camunda selected, deploy the
forms before the process:

```bash
workers/.venv/bin/python workers/deploy.py processes/customer-tracing/*.form processes/customer-tracing/customer-tracing.bpmn
workers/.venv/bin/python workers/customer-tracing/main.py
```

Leave the worker running. In another terminal, start a case:

```bash
workers/.venv/bin/python workers/start_process.py customer-tracing-marketplace \
  --vars "$(cat processes/customer-tracing/demo.json)"
```

For local Camunda, prefix each command with `CAMUNDA_ENV=local`. Change
`reportID` for each new run; it is the response correlation key and part of the
notification message ID.

## Input contract

| Variable | Meaning |
| --- | --- |
| `reportID` | Unique case identifier. |
| `affectedProductID` | Product ID in order items to trace. |
| `productName` | Optional name in the notification; otherwise the product ID is used. |
| `incidentDescription`, `customerAction` | Text used to prepare the notification. |
| `orders` | Historical order objects with `orderID`, `customerID`, and `items` containing `productID`. |
| `customers` | Customer objects with `customerID`, `name`, and `email`. Optional `demoResponseText` simulates a reply. |
| `expectedOrderIDs` | Optional independent list of affected orders to cross-check. Provide it when available. |

`IdentifyOrders` selects matching orders. `IdentifyAffectedCust` joins and
deduplicates contactable customers. `CheckOrders` flags missing customer contact
records and any missing expected order ID. `LoadTemplateContent` prepares one
notification per customer, listing all their affected orders. The send and log
workers record `SIMULATED` attempts in process variables. Local workers also save
their outputs in MongoDB under `DaESD.CustomerTracing`.

If order coverage fails, the `UpdateAffectedOrder` form accepts comma- or
newline-separated `orderIDsToUpdate` and an `orderUpdateAction` of `Add` or
`Remove`. Added orders must already be present in the input `orders` records.
The worker then re-runs customer identification and coverage. Missing customer
contact details still need correction in the `customers` process variable.

## User task decisions

| Task | Form ID | Variable required by the gateway |
| --- | --- | --- |
| Assess if notification requires a response | `AlertReqResponse` | `requiresResponse` as `true` or `false`. |
| Check all emails have been delivered | `Form_0b4sdel` | `deliveryOutcome`: `DELIVERED`, `PENDING`, or `FAILED`. The demo does not prove email delivery. |
| Follow up using customer details | `Form_0yeohqg` | `customerContacted` as `true` or `false`. |

The corrected local forms submit these exact variable names. The supplied
exports had different field keys, so deploy the local versions before
running the process. Other user tasks use the form IDs in the diagram. A
customer with `demoResponseText` produces a simulated response when
`requiresResponse` is true; otherwise the marketplace can take its one-week
timeout path.

The current BPMN has one `CustomerResponse` receive task per case. Therefore
response-required cases support exactly one affected customer; `SendEmail`
stops before publishing messages if more than one is present. Multi-customer
response tracking needs a multi-instance or event-based BPMN design before
connecting live services.

The order lookup, customer lookup, and notification delivery entry points are
separate from Camunda job registration. Replace the demo record access and
message-only delivery with live adapters when the database and email service
details are available. Keep the returned process variables and correlation
contract stable.
