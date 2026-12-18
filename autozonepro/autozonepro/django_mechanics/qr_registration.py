import frappe
import requests

CHUNK_SIZE = 200  # QR codes per request


def register_qr_codes(doc, method=None):
    frappe.enqueue(
        "autozonepro.autozonepro.django_mechanics.qr_registration.sync_qr_codes",
        packing_list=doc.name,
        scanned_by=frappe.session.user,
        enqueue_after_commit=True,
        queue="default",
        timeout=900,
    )


def sync_qr_codes(packing_list, scanned_by=None):
    doc = frappe.get_doc("Packing List", packing_list)

    if doc.docstatus != 1:
        return

    api_url = frappe.conf.get("rewards_api_url")
    api_key = frappe.conf.get("rewards_api_key")
    api_secret = frappe.conf.get("rewards_api_secret")

    if not (api_url and api_key and api_secret):
        frappe.throw("Rewards API credentials are not configured.")

    # Documented ERPNext-integration route (registers packed QR codes + provenance)
    endpoint = f"{api_url.rstrip('/')}/qrcode/post_comma_separated_qrcodes"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"token {api_key}:{api_secret}",
    }

    pick_list = frappe.get_doc("Pick List", doc.custom_pick_list)

    # Region of dispatch decides which /product-points setting applies.
    # Customer territory is used here; it must match the region names used in Django.
    region = None
    if doc.get("custom_customer"):
        region = frappe.db.get_value("Customer", doc.custom_customer, "territory")
    region = region or frappe.conf.get("rewards_default_region")

    failed = []
    duplicates = []

    for row in doc.table_hqkk:
        qr_codes = [c.strip() for c in (row.custom_qr_codes or "").splitlines() if c.strip()]
        if not qr_codes:
            continue

        # The endpoint takes a comma-separated list, so a comma inside a code would split it.
        bad = [c for c in qr_codes if "," in c]
        if bad:
            failed.append(f"Item {row.item} (box {row.box_number}): codes contain a comma: {bad[:3]}")
            continue

        warehouses = {
            loc.warehouse
            for loc in pick_list.locations
            if loc.item_code == row.item
            and loc.uom == row.uom
            and loc.sales_order == doc.custom_sales_order
            and loc.warehouse
        }
        warehouse = next(iter(warehouses)) if len(warehouses) == 1 else None

        for start in range(0, len(qr_codes), CHUNK_SIZE):
            chunk = qr_codes[start:start + CHUNK_SIZE]
            payload = {
                "item_code": row.item,
                "qr_codes": ",".join(chunk),
                "sales_order": doc.custom_sales_order,
                "packing_list": doc.name,
            }
            if region:
                payload["region"] = region
            if warehouse:
                payload["warehouse"] = warehouse  # not in the documented request; ignored if unsupported

            label = f"Item {row.item} (box {row.box_number}, codes {start + 1}-{start + len(chunk)})"

            try:
                response = requests.post(endpoint, json=payload, headers=headers, timeout=30)
            except requests.RequestException as exc:
                failed.append(f"{label}: {type(exc).__name__}: {exc}")
                continue

            if response.status_code != 200:
                failed.append(f"{label}: HTTP {response.status_code} {response.text[:300]}")
                continue

            try:
                result = response.json()
            except ValueError:
                failed.append(f"{label}: invalid JSON response: {response.text[:300]}")
                continue

            # Documented response: {"created", "duplicates", "errors", "total", "provenance"}
            if result.get("errors"):
                failed.append(f"{label}: {result['errors']}")
            if result.get("duplicates"):
                duplicates.append(f"{label}: {result['duplicates']} already registered, skipped")

    if duplicates:
        # Not a failure (re-runs are safe), but worth seeing if codes were reused.
        frappe.log_error(
            title=f"Django QR Registration Duplicates ({packing_list})",
            message="\n".join(duplicates),
        )

    if failed:
        frappe.log_error(
            title=f"Django QR Registration Failed ({packing_list})",
            message="\n".join(failed),
        )
        frappe.throw("Some QR codes failed to register. Check Error Log.")