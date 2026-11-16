"""Daily 22:00 Kampala summary of the tyre Dispatch Register, with safe retries."""

import json
from datetime import datetime, time
from zoneinfo import ZoneInfo

import frappe
import requests
from frappe.utils import cint, escape_html, flt, get_system_timezone, getdate
from frappe.utils.synchronization import filelock

from autozonepro.autozonepro.custom_scripts import remote_shipment_whatsapp as shipment_messages
from autozonepro.autozonepro.custom_scripts.exclusive_sales_order_item import EXCLUSIVE_ITEM_CODE

TEMPLATE_NAME = "tyre_delivery_template"
TEMPLATE_LANGUAGE = "en"
REPORT_TIMEZONE = ZoneInfo("Africa/Kampala")
REPORT_TIME = time(22)
SUMMARY_DOCTYPE = "Tyre Dispatch Summary"
TEMPLATE_PATH = "templates/tyre_dispatch_summary.html"


def kampala_now():
	return datetime.now(REPORT_TIMEZONE)


def queue_daily_summary():
	"""Check every five minutes so 22:00 is independent of the site's timezone."""
	now = kampala_now()
	if now.time() < REPORT_TIME:
		return
	report_date = now.date().isoformat()
	status = frappe.db.get_value(SUMMARY_DOCTYPE, report_date, "status")
	if status in {"Complete", "Needs Attention"}:
		return
	frappe.enqueue(
		"autozonepro.autozonepro.custom_scripts.tyre_dispatch_summary.send_daily_summary",
		queue="long",
		timeout=900,
		enqueue_after_commit=True,
		job_id=f"tyre-dispatch-summary-{report_date}",
		deduplicate=True,
		report_date=report_date,
	)


def get_report_data(report_date):
	"""Read submitted register rows for this business date, frozen at 22:00."""
	report_date = getdate(report_date)
	cutoff = datetime.combine(report_date, REPORT_TIME, tzinfo=REPORT_TIMEZONE)
	# Frappe stores creation/modified in the site's timezone, without tzinfo.
	site_cutoff = cutoff.astimezone(ZoneInfo(get_system_timezone())).replace(tzinfo=None)
	rows = frappe.db.sql(
		"""
		SELECT dr.name AS register, dr.posting__time AS posting_time,
			dr.submitted_by, COALESCE(u.full_name, dr.submitted_by) AS submitted_by_name,
			r.sales_order, r.delivery_note, r.customer_name,
			r.driver_name, r.vehicle_number, r.telephone,
			r.number_of_bundles, r.total_expense, r.row_status, r.third_party_shipment
		FROM `tabDispatch Register` dr
		INNER JOIN `tabDispatch Register Row` r
			ON r.parent = dr.name AND r.parenttype = 'Dispatch Register'
			AND r.parentfield = 'rows'
		LEFT JOIN `tabUser` u ON u.name = dr.submitted_by
		WHERE dr.docstatus = 1 AND dr.date_time = %(report_date)s
			AND dr.modified <= %(cutoff)s
			AND EXISTS (
				SELECT 1 FROM `tabSales Order Item` soi
				WHERE soi.parent = r.sales_order AND soi.parenttype = 'Sales Order'
					AND soi.item_code = %(item_code)s
			)
		ORDER BY dr.posting__time, dr.name, r.idx
		""",
		{"report_date": report_date, "cutoff": site_cutoff, "item_code": EXCLUSIVE_ITEM_CODE},
		as_dict=True,
	)
	return build_report_data(report_date, rows)


def build_report_data(report_date, rows):
	"""Count distinct orders, retaining every register entry in the attachment."""
	rows = [dict(row) for row in rows]
	for row in rows:
		row["number_of_bundles"] = cint(row.get("number_of_bundles"))
		row["total_expense"] = flt(row.get("total_expense"), 2)
		row["row_status"] = row.get("row_status") or "Pending"
		row["posting_time"] = str(row.get("posting_time") or "")
	orders = {row["sales_order"] for row in rows}
	dispatched = {row["sales_order"] for row in rows if row["row_status"] == "Dispatched"}
	return {
		"report_date": getdate(report_date).isoformat(),
		"display_date": getdate(report_date).strftime("%d %B %Y"),
		"item_code": EXCLUSIVE_ITEM_CODE,
		"orders_entered": len(orders),
		"dispatched_orders": len(dispatched),
		"not_dispatched_orders": len(orders - dispatched),
		"total_bundles": sum(row["number_of_bundles"] for row in rows),
		"transport_cost": flt(sum(row["total_expense"] for row in rows), 2),
		"rows": rows,
	}


def render_report_html(data):
	return frappe.render_template(TEMPLATE_PATH, {"report": data})


def _prepare_summary(report_date):
	if frappe.db.exists(SUMMARY_DOCTYPE, report_date):
		return frappe.get_doc(SUMMARY_DOCTYPE, report_date)
	data = get_report_data(report_date)
	if not data["rows"]:
		return None
	summary = frappe.get_doc(
		{
			"doctype": SUMMARY_DOCTYPE,
			"report_date": report_date,
			"status": "Prepared",
			"orders_entered": data["orders_entered"],
			"dispatched_orders": data["dispatched_orders"],
			"total_bundles": data["total_bundles"],
			"transport_cost": data["transport_cost"],
			"report_data": json.dumps(data),
			"delivery_status": json.dumps(_initial_delivery_status()),
		}
	).insert(ignore_permissions=True)
	return summary


def _initial_delivery_status():
	statuses = {}
	for recipient in shipment_messages.DELIVERY_NOTE_RECIPIENTS:
		phone = shipment_messages._normalize_ugandan_phone(recipient["phone"])
		statuses[f"whatsapp:{phone}"] = {
			"channel": "WhatsApp", "name": recipient["name"], "address": phone, "status": "Pending"
		}
	for recipient in shipment_messages.DELIVERY_NOTE_EMAIL_RECIPIENTS:
		email = recipient["email"].strip().lower()
		statuses[f"email:{email}"] = {
			"channel": "Email", "name": recipient["name"], "address": email, "status": "Pending"
		}
	return statuses


def send_daily_summary(report_date=None):
	"""Send once per date/recipient; manually callable from Bench Console."""
	now = kampala_now()
	report_date = getdate(report_date or now.date())
	cutoff = datetime.combine(report_date, REPORT_TIME, tzinfo=REPORT_TIMEZONE)
	if now < cutoff:
		raise frappe.ValidationError("The tyre dispatch summary can only be sent after 10:00 PM Kampala time.")
	report_date = report_date.isoformat()
	with filelock(f"tyre-dispatch-summary-{report_date}", timeout=10):
		summary = _prepare_summary(report_date)
		if not summary or summary.status == "Complete":
			return summary.name if summary else None
		data = json.loads(summary.report_data)
		file_doc = _get_report_file(summary, data)
		frappe.db.commit()
		statuses = json.loads(summary.delivery_status)
		# Queue email independently of WhatsApp configuration or network failures.
		for state in statuses.values():
			if state["channel"] == "Email" and state["status"] in {"Pending", "Failed"}:
				_queue_email(summary, data, file_doc, statuses, state)
		_send_whatsapp(summary, data, file_doc, statuses)
		_update_status(summary, statuses)
		return summary.name


def _get_report_file(summary, data):
	if summary.pdf_file:
		return frappe.get_doc("File", {"file_url": summary.pdf_file})
	from frappe.utils.pdf import get_pdf

	pdf_content = get_pdf(
		render_report_html(data),
		options={"page-size": "A4", "orientation": "Landscape", "margin-top": "12mm", "margin-bottom": "12mm"},
	)
	file_doc = shipment_messages._get_or_create_document_file(summary, pdf_content)
	summary.db_set("pdf_file", file_doc.file_url)
	return file_doc


def _save_delivery_status(summary, statuses):
	summary.db_set("delivery_status", json.dumps(statuses))
	frappe.db.commit()


def _queue_email(summary, data, file_doc, statuses, state):
	try:
		message = build_message(state["name"], data)
		queue = frappe.sendmail(
			recipients=[state["address"]],
			subject=f"Tyre dispatch summary - {data['display_date']}",
			message=f"<p>{escape_html(message).replace(chr(10), '<br>')}</p>",
			attachments=[{"file_url": file_doc.file_url}],
			reference_doctype=SUMMARY_DOCTYPE,
			reference_name=summary.name,
			add_unsubscribe_link=0,
		)
		if not queue:
			raise frappe.ValidationError("No Email Queue record was created.")
		state.update(status="Queued", email_queue=queue.name, error="")
		# The Email Queue and its receipt are committed together; retries reuse the queue.
		_save_delivery_status(summary, statuses)
	except Exception as error:
		frappe.db.rollback()
		state.update(status="Failed", error=str(error))
		_save_delivery_status(summary, statuses)
		_log_failure(summary.name, "Email", state["address"])


def _send_whatsapp(summary, data, file_doc, statuses):
	pending = []
	for state in statuses.values():
		if state["channel"] != "WhatsApp":
			continue
		if state["status"] == "Sending":
			state.update(status="Unknown", error="Previous send was interrupted. Check Meta before retrying.")
		if state["status"] in {"Pending", "Failed"}:
			pending.append(state)
	if not pending:
		return
	try:
		settings = frappe.get_single("Whatsapp Setting")
		access_token = shipment_messages._get_access_token(settings)
		phone_number_id = settings.get("phone_number_id")
		if not access_token or not phone_number_id:
			raise frappe.ValidationError("WhatsApp access token and phone number ID must be configured.")
		api_version = shipment_messages._get_api_version(settings.get("app_version"))
		media_id = shipment_messages._upload_document(
			file_doc.get_content(), file_doc.file_name, access_token, phone_number_id, api_version,
			document_label="Tyre Dispatch Summary",
		)
	except Exception as error:
		for state in pending:
			state.update(status="Failed", error=str(error))
		_save_delivery_status(summary, statuses)
		_log_failure(summary.name, "WhatsApp", "media upload")
		return
	for state in pending:
		state.update(status="Sending", error="")
		_save_delivery_status(summary, statuses)
		try:
			message_id = _send_template(
				phone=state["address"], recipient_name=state["name"], data=data,
				media_id=media_id, file_name=file_doc.file_name,
				access_token=access_token, phone_number_id=phone_number_id, api_version=api_version,
			)
		except requests.RequestException as error:
			# Meta might have accepted the request before a timeout: do not send it twice.
			state.update(status="Unknown", error=str(error))
			_log_failure(summary.name, "WhatsApp", state["address"])
		except frappe.ValidationError as error:
			state.update(status="Failed", error=str(error))
			_log_failure(summary.name, "WhatsApp", state["address"])
		else:
			state.update(status="Sent", message_id=message_id, error="")
		_save_delivery_status(summary, statuses)


def _update_status(summary, statuses):
	states = {state["status"] for state in statuses.values()}
	if states <= {"Sent", "Queued"}:
		status = "Complete"
	elif states.intersection({"Pending", "Failed"}):
		status = "Partially Sent"
	else:
		status = "Needs Attention"
	summary.db_set({"status": status, "delivery_status": json.dumps(statuses)})
	frappe.db.commit()


def _log_failure(report_date, channel, recipient):
	frappe.log_error(
		title=f"Tyre summary {channel} failed: {report_date}",
		message=f"Recipient: {recipient}\n{frappe.get_traceback()}",
	)


def build_message(recipient_name, data):
	return (
		f"Hello {recipient_name},\n\n"
		f"Tyre dispatch summary for {data['display_date']} as of 10:00 PM.\n\n"
		f"Orders entered: {data['orders_entered']}\n"
		f"Dispatched: {data['dispatched_orders']}\n"
		f"Transport cost: UGX {data['transport_cost']:,.2f}\n\n"
		"Please check the attached."
	)


def build_template_payload(*, phone, recipient_name, data, media_id, file_name):
	values = [
		recipient_name, data["display_date"], str(data["orders_entered"]),
		str(data["dispatched_orders"]), f"{data['transport_cost']:,.2f}",
	]
	return {
		"messaging_product": "whatsapp", "to": phone, "type": "template",
		"template": {
			"name": TEMPLATE_NAME, "language": {"code": TEMPLATE_LANGUAGE},
			"components": [
				{"type": "header", "parameters": [{"type": "document", "document": {"id": media_id, "filename": file_name}}]},
				{"type": "body", "parameters": [{"type": "text", "text": value} for value in values]},
			],
		},
	}


def _send_template(*, phone, recipient_name, data, media_id, file_name, access_token, phone_number_id, api_version):
	payload = build_template_payload(
		phone=phone, recipient_name=recipient_name, data=data, media_id=media_id, file_name=file_name
	)
	response = requests.post(
		f"https://graph.facebook.com/{api_version}/{phone_number_id}/messages",
		headers={"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"},
		json=payload, timeout=30,
	)
	result = shipment_messages._response_json(response)
	messages = result.get("messages") or []
	if not response.ok:
		raise frappe.ValidationError(
			"WhatsApp rejected the tyre summary: " + shipment_messages._safe_api_error(result, response.status_code)
		)
	if not messages or not messages[0].get("id"):
		raise requests.RequestException("Meta returned no message ID; acceptance could not be confirmed.")
	return messages[0]["id"]
