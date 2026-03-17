from __future__ import annotations

import json
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.analyzer import analyze_semantic_graph
from app.demo_data import get_demo_process
from app.importers import parse_source
from app.loader import load_process_definition
from app.main import app
from app.query_engine import run_query
from app.semantic_model import build_semantic_graph
from app.storage import SNAPSHOT_DIR


BASE_DIR = Path(__file__).resolve().parent.parent
TEXT_SAMPLE = BASE_DIR / "sample_data" / "text_project_case.txt"


class SemanticAnalyzerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)

    def setUp(self) -> None:
        payload = get_demo_process()
        loaded = load_process_definition(payload)
        self.assertFalse(loaded.errors)
        self.payload = payload
        self.loaded = loaded
        self.model = build_semantic_graph(loaded.definition, loaded.entity_index)

    def test_graph_is_built(self) -> None:
        self.assertGreater(self.model.graph.number_of_nodes(), 0)
        self.assertGreater(self.model.graph.number_of_edges(), 0)

    def test_regular_rework_loop_is_not_marked_as_suspicious(self) -> None:
        analysis = analyze_semantic_graph(self.model)
        self.assertEqual(analysis["cycles"], [])
        self.assertEqual(analysis["loop_statistics"]["observed_loops"], 1)
        self.assertEqual(analysis["loop_statistics"]["suspicious_loops"], 0)

    def test_duplicate_tasks_are_detected(self) -> None:
        analysis = analyze_semantic_graph(self.model)
        duplicate_groups = analysis["duplicate_tasks"]
        flattened = [task_id for group in duplicate_groups for task_id in group["task_ids"]]
        self.assertIn("task.prepare_contract_a", flattened)
        self.assertIn("task.prepare_contract_b", flattened)

    def test_process_metrics_and_task_types_are_reported(self) -> None:
        analysis = analyze_semantic_graph(self.model)
        summary = analysis["summary"]
        distribution = analysis["task_type_distribution"]

        self.assertGreater(summary["total_duration_minutes"], 0)
        self.assertGreater(summary["average_error_probability"], 0)
        self.assertEqual(distribution["manual_count"], 4)
        self.assertEqual(distribution["automatic_count"], 1)
        self.assertEqual(distribution["control_point_count"], 3)
        self.assertTrue(analysis["excessive_manual_work"])
        self.assertTrue(analysis["excessive_approval_stages"])

    def test_tasks_without_incoming_and_outgoing_links_are_reported_separately(self) -> None:
        analysis = analyze_semantic_graph(self.model)
        incoming = {item["id"] for item in analysis["tasks_without_incoming_links"]}
        outgoing = {item["id"] for item in analysis["tasks_without_outgoing_links"]}
        isolated = {item["id"] for item in analysis["isolated_tasks"]}

        self.assertIn("task.register", incoming)
        self.assertIn("task.manual_audit", incoming)
        self.assertIn("task.archive", outgoing)
        self.assertIn("task.prepare_contract_b", outgoing)
        self.assertIn("task.manual_audit", isolated)

    def test_performer_load_and_high_risk_tasks_are_available(self) -> None:
        analysis = analyze_semantic_graph(self.model)
        performer_load = {item["id"]: item for item in analysis["performer_load"]}
        high_risk_ids = {item["id"] for item in analysis["high_risk_tasks"]}

        self.assertIn("perf.specialist", performer_load)
        self.assertIn(performer_load["perf.specialist"]["load_level"], {"medium", "high", "critical"})
        self.assertIn("task.manual_audit", high_risk_ids)

    def test_query_tasks_for_performer(self) -> None:
        result = run_query(self.model, "tasks_by_performer", "perf.specialist")
        task_ids = {item["id"] for item in result["items"]}
        self.assertIn("task.register", task_ids)
        self.assertIn("task.archive", task_ids)

    def test_role_queries_are_supported(self) -> None:
        responsibility = run_query(self.model, "responsibility_for_stage", "task.manager_review")
        decision = run_query(self.model, "decision_owner_for_stage", "task.manager_review")
        role_tasks = run_query(self.model, "tasks_by_role", "role.contract_owner")

        self.assertTrue(any(item["type"] == "role" for item in responsibility["items"]))
        self.assertTrue(any(item["type"] == "role" for item in decision["items"]))
        self.assertEqual({item["id"] for item in role_tasks["items"]}, {"task.prepare_contract_a", "task.prepare_contract_b"})

    def test_text_import_is_supported(self) -> None:
        raw_input = TEXT_SAMPLE.read_text(encoding="utf-8")
        payload, detected_format = parse_source(raw_input, "text")
        loaded = load_process_definition(payload)

        self.assertEqual(detected_format, "text")
        self.assertEqual(payload["process_id"], "process.invoice_control")
        self.assertFalse(loaded.errors)
        self.assertGreater(len(payload["tasks"]), 0)

    def test_api_analyze_returns_schema_graph_and_new_metrics(self) -> None:
        response = self.client.post(
            "/api/analyze",
            json={
                "raw_input": json.dumps(self.payload, ensure_ascii=False),
                "source_format": "json",
            },
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()

        self.assertEqual(body["source_format"], "json")
        self.assertIn("schema", body)
        self.assertGreater(len(body["graph"]["nodes"]), 0)
        self.assertGreater(len(body["queries"]), 0)
        self.assertIn("performer_load", body["analysis"])
        self.assertIn("task_type_distribution", body["analysis"])

    def test_api_supports_text_analysis(self) -> None:
        response = self.client.post(
            "/api/analyze",
            json={
                "raw_input": TEXT_SAMPLE.read_text(encoding="utf-8"),
                "source_format": "text",
            },
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()

        self.assertEqual(body["source_format"], "text")
        self.assertEqual(body["normalized_payload"]["process_id"], "process.invoice_control")

    def test_demo_catalog_contains_multiple_scenarios(self) -> None:
        response = self.client.get("/api/demos")
        self.assertEqual(response.status_code, 200)
        items = response.json()["items"]
        self.assertGreaterEqual(len(items), 3)
        self.assertTrue(any(item["source_format"] == "text" for item in items))

    def test_export_endpoints_return_documents(self) -> None:
        request_payload = {"payload": self.payload, "query_results": []}

        html_response = self.client.post("/api/export/html", json=request_payload)
        txt_response = self.client.post("/api/export/txt", json=request_payload)
        pdf_response = self.client.post("/api/export/pdf", json=request_payload)

        self.assertEqual(html_response.status_code, 200)
        self.assertEqual(txt_response.status_code, 200)
        self.assertIn("text/html", html_response.headers["content-type"])
        self.assertIn("text/plain", txt_response.headers["content-type"])
        self.assertIn(pdf_response.status_code, {200, 503})

    def test_snapshot_roundtrip_via_api(self) -> None:
        snapshot_id = None
        try:
            create_response = self.client.post(
                "/api/snapshots",
                json={
                    "name": "test snapshot semantic analyzer",
                    "payload": self.payload,
                    "raw_input": json.dumps(self.payload, ensure_ascii=False, indent=2),
                    "source_format": "json",
                    "query_results": [
                        {
                            "title": "Тестовый запрос",
                            "items": [{"id": "task.register", "label": "Зарегистрировать заявку"}],
                            "empty_message": "Пусто",
                        }
                    ],
                },
            )
            self.assertEqual(create_response.status_code, 200)
            snapshot_id = create_response.json()["id"]

            list_response = self.client.get("/api/snapshots")
            self.assertEqual(list_response.status_code, 200)
            snapshot_ids = {item["id"] for item in list_response.json()["items"]}
            self.assertIn(snapshot_id, snapshot_ids)

            load_response = self.client.get(f"/api/snapshots/{snapshot_id}")
            self.assertEqual(load_response.status_code, 200)
            snapshot_body = load_response.json()
            self.assertEqual(snapshot_body["payload"]["process_id"], self.payload["process_id"])
            self.assertEqual(snapshot_body["source_format"], "json")
            self.assertEqual(len(snapshot_body["query_results"]), 1)
        finally:
            if snapshot_id:
                target = SNAPSHOT_DIR / f"{snapshot_id}.json"
                if target.exists():
                    target.unlink()


if __name__ == "__main__":
    unittest.main()
