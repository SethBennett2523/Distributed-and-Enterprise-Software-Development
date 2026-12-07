"""Incident worker behaviour and BPMN/form contract checks."""

from __future__ import annotations

import importlib.util
import json
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
INCIDENT = ROOT / "processes" / "food-quality-incident-management"
sys.path.insert(0, str(ROOT / "workers" / "incident"))

from incident_logic import (  # noqa: E402
    create_incident_record,
    identify_affected_product,
    identify_producer,
    record_investigation_finding,
    record_pending_identification,
    record_suspension_decision,
    register_incident,
    suspend_product,
    update_incident_status,
    validate_incident_report,
)

spec = importlib.util.spec_from_file_location("incident_workers", ROOT / "workers" / "incident" / "workers.py")
assert spec and spec.loader
incident_workers = importlib.util.module_from_spec(spec)
spec.loader.exec_module(incident_workers)


def demo() -> dict[str, object]:
    return json.loads((INCIDENT / "demo.json").read_text())


class FakeClient:
    def __init__(self) -> None:
        self.messages: list[object] = []
        self.job_types: list[str] = []

    async def publish_message(self, *, data: object) -> None:
        self.messages.append(data)

    def create_job_worker(self, *, config: object, **_: object) -> None:
        self.job_types.append(config.job_type)


def fake_job(variables: dict[str, object], client: FakeClient) -> SimpleNamespace:
    return SimpleNamespace(
        variables=SimpleNamespace(to_dict=lambda: variables),
        client=client,
        log=SimpleNamespace(info=lambda *_: None),
    )


class IncidentLogicTests(unittest.TestCase):
    def test_confirmed_risk_path_updates_only_process_records(self) -> None:
        variables = demo()
        original = json.dumps(variables["products"])
        variables.update(validate_incident_report(variables))
        variables.update(register_incident(variables))
        variables.update(create_incident_record(variables))
        variables.update(identify_affected_product(variables))
        self.assertTrue(variables["productIdentified"])
        variables.update(identify_producer(variables))
        self.assertEqual(variables["producerID"], "PROD-001")
        variables["findingSummary"] = "The label omitted almonds."
        variables["findingConfirmsRisk"] = True
        variables.update(record_investigation_finding(variables))
        variables["riskConfirmed"] = True
        variables["suspensionAuthorised"] = True
        suspended = suspend_product(variables)
        self.assertEqual(json.dumps(variables["products"]), original)
        variables.update(suspended)
        variables.update(record_suspension_decision(variables))
        self.assertEqual(variables["products"][0]["availabilityStatus"], "SUSPENDED")
        variables["readyForClosure"] = True
        variables["closureApproved"] = True
        variables.update(update_incident_status(variables))
        self.assertEqual(variables["incidentStatus"], "CLOSED")
        self.assertIn("PRODUCT_SUSPENDED", [x["status"] for x in variables["incidentHistory"]])

    def test_unknown_product_can_wait_for_manual_identification(self) -> None:
        variables = demo()
        variables["productID"] = "UNKNOWN"
        self.assertFalse(identify_affected_product(variables)["productIdentified"])
        variables.update(record_pending_identification(variables))
        self.assertEqual(variables["incidentStatus"], "PENDING_IDENTIFICATION")
        variables["productID"] = "P-ALMOND-1"
        self.assertEqual(identify_producer(variables)["producerID"], "PROD-001")


class IncidentPublisherTests(unittest.IsolatedAsyncioTestCase):
    async def test_messages_follow_producer_marketplace_contract(self) -> None:
        variables = demo()
        client = FakeClient()
        await incident_workers.report_incident(fake_job(variables, client))
        self.assertEqual(client.messages[0].name, "FoodQualityIncidentReported")
        self.assertEqual(client.messages[0].correlation_key, "INC-DEMO-001")
        variables.update(identify_affected_product(variables))
        variables.update(identify_producer(variables))
        await incident_workers.request_investigation(fake_job(variables, client))
        self.assertEqual(client.messages[1].name, "IncidentInvestigationRequest")
        self.assertEqual(client.messages[1].variables.to_dict()["producerID"], "PROD-001")
        variables["findingSummary"] = "Confirmed undeclared almonds"
        variables["findingConfirmsRisk"] = True
        await incident_workers.provide_finding(fake_job(variables, client))
        self.assertEqual(client.messages[2].name, "IncidentInvestigationFinding")
        variables["productStatus"] = "SUSPENDED"
        await incident_workers.notify_producer_suspension(fake_job(variables, client))
        self.assertEqual(client.messages[3].name, "ProductSuspended")


class IncidentBpmnTests(unittest.TestCase):
    def test_executable_model_jobs_forms_messages_and_call(self) -> None:
        ns = {
            "b": "http://www.omg.org/spec/BPMN/20100524/MODEL",
            "z": "http://camunda.org/schema/zeebe/1.0",
        }
        root = ET.parse(INCIDENT / "food-quality-incident-management.bpmn").getroot()
        self.assertTrue(all(p.get("isExecutable") == "true" for p in root.findall("b:process", ns)))
        model_jobs = {j.get("type") for j in root.findall(".//z:taskDefinition", ns)}
        client = FakeClient()
        incident_workers.register_workers(client)
        self.assertEqual(model_jobs, set(client.job_types))
        self.assertEqual(len(model_jobs), 16)

        forms = [f.get("formId") for f in root.findall(".//z:formDefinition", ns)]
        self.assertEqual(len(forms), 11)
        for form_id in forms:
            form = json.loads((INCIDENT / f"{form_id}.form").read_text())
            self.assertEqual(form["id"], form_id)
        self.assertEqual(
            root.find(".//z:calledElement", ns).get("processId"),
            "customer-tracing-marketplace",
        )
        self.assertEqual(root.find(".//b:timerEventDefinition/b:timeDuration", ns).text, "P2D")
        for process in root.findall("b:process", ns):
            flows = process.findall("b:sequenceFlow", ns)
            for gateway in process.findall("b:exclusiveGateway", ns):
                outgoing = [flow for flow in flows if flow.get("sourceRef") == gateway.get("id")]
                if len(outgoing) > 1:
                    self.assertTrue(all(flow.find("b:conditionExpression", ns) is not None for flow in outgoing))


if __name__ == "__main__":
    unittest.main()
