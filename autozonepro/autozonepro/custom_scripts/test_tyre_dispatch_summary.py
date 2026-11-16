import json
import re
import sqlite3
import unittest
from contextlib import nullcontext
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import frappe
import requests
from jinja2 import FileSystemLoader
from jinja2.sandbox import SandboxedEnvironment

# The existing shipment helper translates a default argument at import time.
# Unit tests run without a site/Redis connection; Bench loads it after site init.
with patch.object(frappe, "_", side_effect=lambda value: value):
	from autozonepro.autozonepro.custom_scripts import tyre_dispatch_summary as summary


def register_row(**values):
	return {
		"register": "DR-2026-00001", "posting_time": "19:30:00",
		"submitted_by": "remote@example.test", "submitted_by_name": "Remote Team",
		"sales_order": "SO-1", "delivery_note": "DN-1", "customer_name": "Test Customer",
		"driver_name": "Test Driver", "vehicle_number": "TEST 001", "telephone": "0700000000",
		"number_of_bundles": 4, "total_expense": 70000,
		"row_status": "Dispatched", "third_party_shipment": "MARK-DN-1", **values,
	}


class TestTyreDispatchSummary(unittest.TestCase):
	def setUp(self):
		settings = patch.object(frappe, "get_system_settings", return_value=None)
		settings.start()
		self.addCleanup(settings.stop)

	def test_counts_distinct_orders_and_retains_failed_attempts(self):
		data = summary.build_report_data("2026-11-16", [
			register_row(row_status="Failed", total_expense=10000),
			register_row(),
			register_row(sales_order="SO-2", delivery_note="DN-2", row_status="Pending", total_expense=20000),
		])
		self.assertEqual(data["orders_entered"], 2)
		self.assertEqual(data["dispatched_orders"], 1)
		self.assertEqual(data["not_dispatched_orders"], 1)
		self.assertEqual(data["transport_cost"], 100000)
		self.assertEqual(data["total_bundles"], 12)
		self.assertEqual(len(data["rows"]), 3)

	def test_approved_template_has_document_and_exactly_five_parameters(self):
		data = summary.build_report_data("2026-11-16", [register_row()])
		payload = summary.build_template_payload(
			phone="256700000000", recipient_name="Mark", data=data,
			media_id="media-1", file_name="summary.pdf",
		)
		self.assertEqual(payload["template"]["name"], "tyre_delivery_template")
		self.assertEqual(payload["template"]["language"], {"code": "en"})
		header, body = payload["template"]["components"]
		self.assertEqual(header["parameters"][0]["document"]["id"], "media-1")
		self.assertEqual([value["text"] for value in body["parameters"]], [
			"Mark", "16 November 2026", "1", "1", "70,000.00",
		])

	def test_real_query_excludes_drafts_cancellations_other_dates_and_late_entries(self):
		db = sqlite3.connect(":memory:")
		db.row_factory = sqlite3.Row
		self.addCleanup(db.close)
		db.executescript("""
			CREATE TABLE `tabDispatch Register` (name TEXT, posting__time TEXT, submitted_by TEXT,
				docstatus INTEGER, date_time TEXT, modified TEXT);
			CREATE TABLE `tabDispatch Register Row` (parent TEXT, parenttype TEXT, parentfield TEXT,
				idx INTEGER, sales_order TEXT, delivery_note TEXT, customer_name TEXT, driver_name TEXT,
				vehicle_number TEXT, telephone TEXT, number_of_bundles INTEGER, total_expense REAL,
				row_status TEXT, third_party_shipment TEXT);
			CREATE TABLE `tabUser` (name TEXT, full_name TEXT);
			CREATE TABLE `tabSales Order Item` (parent TEXT, parenttype TEXT, item_code TEXT);
		""")
		cases = [
			("included", 1, "2026-11-16", "2026-11-16 22:00:00", "CE300176PR"),
			("draft", 0, "2026-11-16", "2026-11-16 19:00:00", "CE300176PR"),
			("cancelled", 2, "2026-11-16", "2026-11-16 19:00:00", "CE300176PR"),
			("previous-day", 1, "2026-11-15", "2026-11-15 19:00:00", "CE300176PR"),
			("late", 1, "2026-11-16", "2026-11-16 22:00:01", "CE300176PR"),
			("other-item", 1, "2026-11-16", "2026-11-16 19:00:00", "OTHER"),
		]
		for name, docstatus, date, modified, item_code in cases:
			db.execute("INSERT INTO `tabDispatch Register` VALUES (?, ?, ?, ?, ?, ?)",
				(name, "19:00:00", "remote@example.test", docstatus, date, modified))
			db.execute("INSERT INTO `tabDispatch Register Row` VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
				(name, "Dispatch Register", "rows", 1, name, "DN-" + name, "Customer", "Driver", "TEST", "0700000000", 1, 1000, "Failed", None))
			db.execute("INSERT INTO `tabSales Order Item` VALUES (?, ?, ?)", (name, "Sales Order", item_code))

		def sql(query, params, as_dict):
			query = re.sub(r"%\((\w+)\)s", r":\1", query)
			params = {key: str(value) for key, value in params.items()}
			return [dict(row) for row in db.execute(query, params)]

		with patch.object(frappe, "db", SimpleNamespace(sql=sql), create=True), patch.object(summary, "get_system_timezone", return_value="Africa/Kampala"):
			data = summary.get_report_data("2026-11-16")
		self.assertEqual([row["register"] for row in data["rows"]], ["included"])
		self.assertEqual(data["orders_entered"], 1)
		self.assertEqual(data["dispatched_orders"], 0)

	def test_cutoff_converts_to_site_timezone(self):
		sql = Mock(return_value=[])
		with patch.object(frappe, "db", SimpleNamespace(sql=sql), create=True), patch.object(summary, "get_system_timezone", return_value="Asia/Kolkata"):
			summary.get_report_data("2026-11-16")
		self.assertEqual(sql.call_args.args[1]["cutoff"], datetime(2026, 11, 17, 0, 30))

	def test_pdf_template_escapes_register_text(self):
		data = summary.build_report_data("2026-11-16", [register_row(customer_name="<script>alert(1)</script>")])
		loader = FileSystemLoader(str(Path(__file__).resolve().parents[2]))
		html = SandboxedEnvironment(loader=loader).get_template(summary.TEMPLATE_PATH).render(report=data)
		self.assertNotIn("<script>", html)
		self.assertIn("&lt;script&gt;", html)
		self.assertIn("70,000.00", html)

	def test_scheduler_waits_until_2200_kampala(self):
		with patch.object(summary, "kampala_now", return_value=datetime(2026, 11, 16, 21, 59, tzinfo=summary.REPORT_TIMEZONE)), patch.object(frappe, "enqueue") as enqueue:
			summary.queue_daily_summary()
			enqueue.assert_not_called()
		with patch.object(summary, "kampala_now", return_value=datetime(2026, 11, 16, 22, 0, tzinfo=summary.REPORT_TIMEZONE)), patch.object(frappe, "db", SimpleNamespace(get_value=Mock(return_value=None)), create=True), patch.object(frappe, "enqueue") as enqueue:
			summary.queue_daily_summary()
			self.assertEqual(enqueue.call_args.kwargs["report_date"], "2026-11-16")
			self.assertTrue(enqueue.call_args.kwargs["enqueue_after_commit"])

	def test_sender_rejects_early_snapshot(self):
		with patch.object(summary, "kampala_now", return_value=datetime(2026, 11, 16, 21, 59, tzinfo=summary.REPORT_TIMEZONE)):
			with self.assertRaises(frappe.ValidationError):
				summary.send_daily_summary("2026-11-16")

	def test_empty_day_does_not_create_a_summary_or_send_messages(self):
		with patch.object(frappe, "db", SimpleNamespace(exists=Mock(return_value=False)), create=True), patch.object(summary, "get_report_data", return_value={"rows": []}), patch.object(frappe, "get_doc") as get_doc:
			self.assertIsNone(summary._prepare_summary("2026-11-16"))
			get_doc.assert_not_called()

	def test_existing_snapshot_is_reused(self):
		existing = SimpleNamespace(name="2026-11-16", report_data="saved snapshot")
		with patch.object(frappe, "db", SimpleNamespace(exists=Mock(return_value=True)), create=True), patch.object(frappe, "get_doc", return_value=existing), patch.object(summary, "get_report_data") as query:
			self.assertIs(summary._prepare_summary("2026-11-16"), existing)
			query.assert_not_called()

	def test_meta_message_id_is_required_to_confirm_acceptance(self):
		data = summary.build_report_data("2026-11-16", [register_row()])
		kwargs = dict(phone="256700000000", recipient_name="Mark", data=data, media_id="media-1", file_name="summary.pdf", access_token="test-token", phone_number_id="test-id", api_version="v24.0")
		response = SimpleNamespace(ok=True, status_code=200, json=lambda: {"messages": [{"id": "wamid.accepted"}]})
		with patch.object(summary.requests, "post", return_value=response) as post:
			self.assertEqual(summary._send_template(**kwargs), "wamid.accepted")
			self.assertEqual(len(post.call_args.kwargs["json"]["template"]["components"][1]["parameters"]), 5)
		response.json = lambda: {}
		with patch.object(summary.requests, "post", return_value=response):
			with self.assertRaises(requests.RequestException):
				summary._send_template(**kwargs)

	def test_retry_skips_accepted_recipients_and_reuses_email_queue(self):
		doc, sends, email = self.run_sender(["accepted-1", frappe.ValidationError("rejected"), "accepted-3", "accepted-4"])
		self.assertEqual(doc.status, "Partially Sent")
		self.assertEqual(email.call_count, 5)
		sends.side_effect = ["accepted-retry"]
		summary.send_daily_summary("2026-11-16")
		self.assertEqual(sends.call_count, 5)
		self.assertEqual(email.call_count, 5)
		self.assertEqual(doc.status, "Complete")
		summary.send_daily_summary("2026-11-16")
		self.assertEqual(sends.call_count, 5)

	def test_ambiguous_whatsapp_timeout_does_not_trigger_duplicate(self):
		doc, sends, email = self.run_sender([requests.Timeout("uncertain"), "accepted-2", "accepted-3", "accepted-4"])
		self.assertEqual(doc.status, "Needs Attention")
		summary.send_daily_summary("2026-11-16")
		self.assertEqual(sends.call_count, 4)
		self.assertEqual(email.call_count, 5)
		self.assertIn("Unknown", {state["status"] for state in json.loads(doc.delivery_status).values()})

	def test_whatsapp_configuration_failure_does_not_block_email(self):
		doc, sends, email = self.run_sender([], configured=False)
		self.assertEqual(email.call_count, 5)
		sends.assert_not_called()
		states = list(json.loads(doc.delivery_status).values())
		self.assertTrue(all(state["status"] == "Queued" for state in states if state["channel"] == "Email"))

	def run_sender(self, results, configured=True):
		data = summary.build_report_data("2026-11-16", [register_row()])
		doc = SimpleNamespace(name="2026-11-16", status="Prepared", report_data=json.dumps(data), delivery_status=json.dumps(summary._initial_delivery_status()))

		def db_set(field, value=None):
			for key, content in (field if isinstance(field, dict) else {field: value}).items():
				setattr(doc, key, content)

		doc.db_set = db_set
		patches = [
			patch.object(frappe, "db", SimpleNamespace(commit=Mock(), rollback=Mock()), create=True),
			patch.object(frappe, "get_single", return_value={"phone_number_id": "test-id" if configured else ""}),
			patch.object(summary, "kampala_now", return_value=datetime(2026, 11, 16, 22, 1, tzinfo=summary.REPORT_TIMEZONE)),
			patch.object(summary, "filelock", side_effect=lambda *args, **kwargs: nullcontext()),
			patch.object(summary, "_prepare_summary", return_value=doc),
			patch.object(summary, "_get_report_file", return_value=SimpleNamespace(file_url="/private/files/test.pdf", file_name="test.pdf", get_content=lambda: b"PDF")),
			patch.object(summary, "_log_failure"),
			patch.object(summary.shipment_messages, "_get_access_token", return_value="test-token"),
			patch.object(summary.shipment_messages, "_upload_document", return_value="media-1"),
		]
		for patcher in patches:
			patcher.start()
			self.addCleanup(patcher.stop)
		sends = patch.object(summary, "_send_template", side_effect=results)
		email = patch.object(frappe, "sendmail", return_value=SimpleNamespace(name="EMAIL-1"))
		sends_mock, email_mock = sends.start(), email.start()
		self.addCleanup(sends.stop)
		self.addCleanup(email.stop)
		summary.send_daily_summary("2026-11-16")
		return doc, sends_mock, email_mock


if __name__ == "__main__":
	unittest.main()
