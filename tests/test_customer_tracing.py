"""Behaviour and BPMN contract checks for the customer tracing demo."""

from __future__ import annotations

import json
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "workers" / "customer-tracing"))

from logic import (  # noqa: E402
    check_orders_data,
    identify_customers_data,
    identify_orders_data,
    load_template_data,
    log_notifications_data,
    set_response_type_data,
)
from workers import customer_response, register_workers, send_email  # noqa: E402


def demo_variables() -> dict[str, object]:
    return {
        "reportID": "INC-001",
        "affectedProductID": "P-1",
        "productName": "Oat biscuits",
        "incidentDescription": "An undeclared ingredient was found.",
        "customerAction": "Do not eat the product; contact the marketplace.",
        "expectedOrderIDs": ["O-1", "O-2"],
        "orders": [
            {"orderID": "O-1", "customerID": "C-1", "items": [{"productID": "P-1"}]},
            {"orderID": "O-2", "customerID": "C-1", "items": [{"productID": "P-1"}]},
            {"orderID": "O-3", "customerID": "C-2", "items": [{"productID": "P-2"}]},
        ],
        "customers": [
            {
                "customerID": "C-1",
                "name": "Alex",
                "email": "alex@example.test",
                "demoResponseText": "I have stopped using it.",
            }
        ],
    }


class FakeClient:
    def __init__(self) -> None:
        self.messages: list[object] = []
        self.worker_types: list[str] = []

    async def publish_message(self, *, data: object) -> None:
        self.messages.append(data)

    def create_job_worker(self, *, config: object, **_: object) -> None:
        self.worker_types.append(config.job_type)


def fake_job(variables: dict[str, object], client: FakeClient) -> SimpleNamespace:
    return SimpleNamespace(
        variables=SimpleNamespace(to_dict=lambda: variables),
        client=client,
        log=SimpleNamespace(info=lambda *_: None),
    )


class TracingLogicTests(unittest.TestCase):
    def test_identifies_orders_and_deduplicates_customer_notifications(self) -> None:
        variables = demo_variables()
        variables.update(identify_orders_data(variables))
        self.assertEqual(variables["affectedOrderIDs"], ["O-1", "O-2"])

        variables.update(identify_customers_data(variables))
        self.assertEqual(len(variables["affectedCustomers"]), 1)
        self.assertEqual(variables["affectedCustomers"][0]["orderIDs"], ["O-1", "O-2"])
        self.assertTrue(check_orders_data(variables)["allOrdersAccountedFor"])

        variables.update(load_template_data(variables))
        notification = variables["preparedNotifications"][0]
        self.assertIn("O-1, O-2", notification["body"])
        self.assertEqual(notification["to"], "alex@example.test")

    def test_missing_customer_or_expected_order_requires_manual_review(self) -> None:
        variables = demo_variables()
        variables.update(identify_orders_data(variables))
        variables["customers"] = []
        variables.update(identify_customers_data(variables))
        result = check_orders_data(variables)
        self.assertFalse(result["allOrdersAccountedFor"])
        self.assertEqual(result["unaccountedOrderIDs"], ["O-1", "O-2"])

        variables["customers"] = demo_variables()["customers"]
        variables.update(identify_customers_data(variables))
        variables["expectedOrderIDs"] = ["O-1", "O-2", "O-4"]
        self.assertEqual(check_orders_data(variables)["unaccountedOrderIDs"], ["O-4"])

    def test_no_matching_order_goes_to_manual_review(self) -> None:
        variables = demo_variables()
        variables["affectedProductID"] = "unknown"
        variables.update(identify_orders_data(variables))
        variables.update(identify_customers_data(variables))
        self.assertFalse(check_orders_data(variables)["allOrdersAccountedFor"])

    def test_update_form_adds_and_removes_orders_from_demo_records(self) -> None:
        variables = demo_variables()
        variables["customers"].append(
            {"customerID": "C-2", "name": "Sam", "email": "sam@example.test"}
        )
        variables.update(identify_orders_data(variables))
        variables["orderIDsToUpdate"] = "O-3\n"
        variables["orderUpdateAction"] = "Add"
        variables.update(identify_customers_data(variables))
        self.assertEqual(variables["affectedOrderIDs"], ["O-1", "O-2", "O-3"])
        self.assertEqual(variables["orderIDsToUpdate"], "")
        variables["expectedOrderIDs"].append("O-3")
        self.assertTrue(check_orders_data(variables)["allOrdersAccountedFor"])

        variables["orderIDsToUpdate"] = "O-3"
        variables["orderUpdateAction"] = "Remove"
        variables.update(identify_customers_data(variables))
        self.assertEqual(variables["affectedOrderIDs"], ["O-1", "O-2"])
        self.assertEqual([x["action"] for x in variables["manualOrderHistory"]], ["Add", "Remove"])

    def test_response_and_log_are_explicitly_simulated(self) -> None:
        self.assertEqual(
            set_response_type_data({"reportID": "INC-001", "requiresResponse": True}),
            {"ResponseID": "INC-001"},
        )
        result = log_notifications_data(
            {"notificationAttempts": [{"status": "SIMULATED", "customerID": "C-1"}]}
        )
        self.assertEqual(result["deliveryMode"], "SIMULATED")
        self.assertEqual(result["notificationCount"], 1)


class TracingWorkerTests(unittest.IsolatedAsyncioTestCase):
    async def test_publishes_notification_and_correlated_response(self) -> None:
        variables = demo_variables()
        variables.update(identify_orders_data(variables))
        variables.update(identify_customers_data(variables))
        variables.update(load_template_data(variables))
        variables["requiresResponse"] = True
        variables.update(set_response_type_data(variables))
        client = FakeClient()

        result = await send_email(fake_job(variables, client))
        self.assertEqual(result["notificationAttempts"][0]["status"], "SIMULATED")
        notification = client.messages[0]
        self.assertEqual(notification.name, "RecallNotification")
        self.assertEqual(notification.correlation_key, "O-1")
        self.assertEqual(notification.message_id, "recall:INC-001:C-1")
        payload = notification.variables.to_dict()
        self.assertTrue(payload["willRespond"])
        self.assertEqual(payload["orderIDs"], ["O-1", "O-2"])
        self.assertIn("Oat biscuits", payload["notificationBody"])

        await customer_response(fake_job(payload, client))
        response = client.messages[1]
        self.assertEqual(response.name, "CustomerResponse")
        self.assertEqual(response.correlation_key, "INC-001")
        self.assertEqual(response.variables.to_dict()["responseText"], "I have stopped using it.")

    async def test_multi_customer_response_case_stops_before_publishing(self) -> None:
        variables = demo_variables()
        variables.update(identify_orders_data(variables))
        variables.update(identify_customers_data(variables))
        variables.update(load_template_data(variables))
        variables["preparedNotifications"].append(
            {"notificationID": "INC-001:C-2", "customerID": "C-2", "orderIDs": ["O-4"]}
        )
        variables["requiresResponse"] = True
        variables["ResponseID"] = "INC-001"
        client = FakeClient()
        with self.assertRaisesRegex(ValueError, "exactly one affected customer"):
            await send_email(fake_job(variables, client))
        self.assertEqual(client.messages, [])

    async def test_invalid_batch_stops_before_any_message_is_published(self) -> None:
        variables = demo_variables()
        variables.update(identify_orders_data(variables))
        variables.update(identify_customers_data(variables))
        variables.update(load_template_data(variables))
        variables["requiresResponse"] = False
        variables["preparedNotifications"].append(
            {"notificationID": "INC-001:C-2", "customerID": "C-2", "orderIDs": ["O-4"]}
        )
        client = FakeClient()
        with self.assertRaisesRegex(ValueError, "to must be"):
            await send_email(fake_job(variables, client))
        self.assertEqual(client.messages, [])


class BpmnContractTests(unittest.TestCase):
    def test_job_types_and_gateway_variables_match_model(self) -> None:
        ns = {
            "b": "http://www.omg.org/spec/BPMN/20100524/MODEL",
            "z": "http://camunda.org/schema/zeebe/1.0",
        }
        root = ET.parse(ROOT / "processes" / "customer-tracing" / "customer-tracing.bpmn").getroot()
        processes = {p.get("id") for p in root.findall("b:process", ns)}
        self.assertEqual(processes, {"customer-tracing-marketplace", "customer-tracing-customer"})
        job_types = {
            task.get("type") for task in root.findall(".//z:taskDefinition", ns)
        }
        client = FakeClient()
        register_workers(client)
        self.assertEqual(job_types, set(client.worker_types))

        conditions = {
            flow.get("id"): flow.find("b:conditionExpression", ns).text
            for flow in root.findall(".//b:sequenceFlow", ns)
            if flow.find("b:conditionExpression", ns) is not None
        }
        self.assertNotIn("=Yes", conditions.values())
        self.assertNotIn("=No", conditions.values())
        self.assertNotIn("=no", conditions.values())
        self.assertIn("=allOrdersAccountedFor", conditions.values())
        self.assertIn("=requiresResponse", conditions.values())
        self.assertIn('=deliveryOutcome = "DELIVERED"', conditions.values())
        self.assertIn("=willRespond", conditions.values())
        self.assertIsNotNone(root.find(".//b:startEvent/b:messageEventDefinition", ns))

        forms = {
            task.get("id"): task.find(".//z:formDefinition", ns)
            for task in root.findall(".//b:userTask", ns)
        }
        self.assertTrue(all(form is not None for form in forms.values()))
        self.assertEqual(forms["Activity_18rdcqf"].get("formId"), "AlertReqResponse")
        self.assertEqual(forms["Activity_0cnmcjc"].get("formId"), "Form_0b4sdel")
        self.assertEqual(forms["Activity_15v80nv"].get("formId"), "Form_0yeohqg")

        linked_ids = {form.get("formId") for form in forms.values()}
        exports = {
            form_id: json.loads((ROOT / "processes" / "customer-tracing" / f"{form_id}.form").read_text())
            for form_id in linked_ids
        }
        self.assertTrue(all(form["id"] == form_id for form_id, form in exports.items()))
        keys = {
            form_id: {component.get("key") for component in form["components"]}
            for form_id, form in exports.items()
        }
        self.assertIn("requiresResponse", keys["AlertReqResponse"])
        self.assertIn("deliveryOutcome", keys["Form_0b4sdel"])
        self.assertIn("customerContacted", keys["Form_0yeohqg"])
        self.assertIn("orderIDsToUpdate", keys["UpdateAffectedOrder"])
        self.assertIn("orderUpdateAction", keys["UpdateAffectedOrder"])


if __name__ == "__main__":
    unittest.main()
