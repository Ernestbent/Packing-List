# Daily tyre dispatch summary

The sender uses the approved Meta template `tyre_delivery_template`, language
`en`, with a document header and five positional body parameters:

1. Recipient name
2. Report date, e.g. `16 November 2026`
3. Distinct Sales Orders entered
4. Distinct Sales Orders with a `Dispatched` register row
5. Transport expense recorded, in UGX

The source is **Dispatch Register** and its **Dispatch Register Row** child table,
including links to the Sales Order, Delivery Note and Third-Party Shipment.
Only submitted registers dated for the report day and last saved by 22:00
Africa/Kampala are included. The rows must reference a Sales Order containing
the special tyre item `CE300176PR`. Drafts, cancelled registers and later entries
are excluded. Failed/pending rows remain visible in the PDF. Bundles and expenses
sum every included row, including failed/pending attempts; order counts are
distinct Sales Orders. No messages are sent on days with no matching entries.

The existing WhatsApp and email recipient lists in `remote_shipment_whatsapp.py`
are reused. All recipients receive the same PDF, with a personalized greeting.
The sample PDF URL in the Meta template is not used for reports: each report is
generated from the site's records and uploaded to Meta at send time.

## Enable on the intended site

From the bench directory, run:

```bash
bench --site YOUR-SITE migrate
bench --site YOUR-SITE enable-scheduler
bench restart
```

Migration creates the **Tyre Dispatch Summary** DocType and registers the
scheduler hook. A worker serving the `long` queue and the usual Email Queue
sender must be running. The scheduler checks every five minutes and queues the
report from 22:00 Kampala time, independently of the site's timezone. Definite
send failures are retried during that evening. Accepted WhatsApp messages and
already queued emails are skipped on retries.

## Inspect without sending

In `bench --site YOUR-SITE console`:

```python
from autozonepro.autozonepro.custom_scripts.tyre_dispatch_summary import get_report_data

data = get_report_data("2026-11-16")
print({key: value for key, value in data.items() if key != "rows"})
print(data["rows"])
```

## Queue manually after the report cutoff

```python
import frappe

report_date = "2026-11-16"
frappe.enqueue(
    "autozonepro.autozonepro.custom_scripts.tyre_dispatch_summary.send_daily_summary",
    queue="long",
    timeout=900,
    enqueue_after_commit=True,
    job_id=f"tyre-dispatch-summary-{report_date}",
    deduplicate=True,
    report_date=report_date,
)
frappe.db.commit()
```

The sender rejects dates whose 22:00 Kampala cutoff has not yet passed. Each
date has a **Tyre Dispatch Summary** record holding a frozen data snapshot,
private PDF and per-recipient outcomes. `Complete` means WhatsApp accepted the
messages and the emails were queued; final email delivery is tracked in
**Email Queue**. The sender never changes the underlying dispatch documents.

A WhatsApp timeout or interrupted send is marked `Unknown` to avoid a duplicate
message. Check Meta's delivery records before manually resetting that recipient
to `Pending` in the summary's `delivery_status` JSON using Bench Console. Retry
the same report date to use the same saved snapshot. Definite failures are
listed in the recipient outcomes and Error Log; working email delivery does
not depend on WhatsApp configuration.

## Validation

```bash
./env/bin/python -m unittest autozonepro.autozonepro.custom_scripts.test_tyre_dispatch_summary -v
```

The tests use SQLite fixtures for the report query and mocked network/email
calls; no recipient messages are sent. When running from the app directory, use
the bench virtual environment's Python executable instead.
