import frappe
from frappe import _
import calendar

## Only these people should appear in the report — filter out everyone else
ALLOWED_PERSONS = {
    "Kenneth", "Joshua", "Ali", "Maria", "Peter", "Arthur", "Swabura",
    "Owen", "Farhad", "Mehraj", "Salim", "Jawid", "Chris",
    "Osbert", "Moses", "Denis", "Stewart", "Emma"
}

PERSON_EMAILS = {
    "nduggaarthur@gmail.com": "Arthur",
    "namuyigaswaburah@gmail.com": "Swabura",
}

JUNE_ONWARD_EXCLUDED_PERSONS = {"Chris", "Owen"}
JULY_2026_ONWARD_EXCLUDED_PERSONS = {"Osbert", "Peter"}
OCTOBER_2026_ONWARD_EXCLUDED_PERSONS = {
    "Charles", "Swabura", "Swaburah"
}
MAY_ONWARD_PERSONS = {"Osbert"}

## Name overrides — genuine typos or full name mappings that title() alone cannot fix
NAME_OVERRIDES = {
    "Nabukenya Maria": "Maria",
    "OWEN SHEN":       "Owen",
    "Farhard":         "Farhad",
}


def execute(filters=None):
    filters  = filters or {}
    month    = int(filters.get("month") or frappe.utils.getdate().month)
    year     = int(filters.get("year")  or frappe.utils.getdate().year)
    num_days = calendar.monthrange(year, month)[1]

    columns = get_columns(num_days)
    data    = get_data(month, year, num_days)

    return columns, data


def get_columns(num_days):
    columns = [
        {"label": _("Employee Name"), "fieldname": "person",   "fieldtype": "Data", "width": 140},
        {"label": _("Activity"),      "fieldname": "activity", "fieldtype": "Data", "width": 110},
    ]

    for day in range(1, num_days + 1):
        columns.append({
            "label":     str(day),
            "fieldname": f"day_{day}",
            "fieldtype": "Int",
            "width":     38
        })

    ## Summary columns — counts are SO/action counts; picked, packed, and
    ## verified quantities are item quantities attributed to each activity.
    columns.append({"label": _("Total"),             "fieldname": "total",             "fieldtype": "Int",   "width": 65})
    columns.append({"label": _("Daily Avg"),         "fieldname": "daily_avg",         "fieldtype": "Float", "width": 75,  "precision": 1})
    columns.append({"label": _("Total of All 4"),    "fieldname": "total_all_4",       "fieldtype": "Int",   "width": 100})
    columns.append({"label": _("Overall Daily Avg"), "fieldname": "overall_daily_avg", "fieldtype": "Float", "width": 110, "precision": 1})
    columns.append({"label": _("Total Packing"),     "fieldname": "total_packing",     "fieldtype": "Int",   "width": 100})
    columns.append({"label": _("Total Picking"),     "fieldname": "total_picking",     "fieldtype": "Int",   "width": 100})
    columns.append({"label": _("Total Verified"),    "fieldname": "total_verified",    "fieldtype": "Int",   "width": 100})
    columns.append({"label": _("Total Billing"),     "fieldname": "total_billing",     "fieldtype": "Int",   "width": 100})
    columns.append({"label": _("Total Dispatched"),  "fieldname": "total_dispatched",  "fieldtype": "Int",   "width": 110})
    columns.append({"label": _("Total Qty Picked"),   "fieldname": "total_qty_picked",   "fieldtype": "Int", "width": 120})
    columns.append({"label": _("Total Qty Packed"),   "fieldname": "total_qty_packed",   "fieldtype": "Int", "width": 120})
    columns.append({"label": _("Total Qty Verified"), "fieldname": "total_qty_verified", "fieldtype": "Int", "width": 130})
    columns.append({"label": _("Packing Amount"),    "fieldname": "packing_amount",    "fieldtype": "Currency", "width": 135, "precision": 0})
    columns.append({"label": _("Picking Amount"),    "fieldname": "picking_amount",    "fieldtype": "Currency", "width": 135, "precision": 0})
    columns.append({"label": _("Verify Amount"),     "fieldname": "verify_amount",     "fieldtype": "Currency", "width": 135, "precision": 0})
    columns.append({"label": _("Billed Amount"),     "fieldname": "billed_amount",     "fieldtype": "Currency", "width": 135, "precision": 0})
    columns.append({"label": _("Dispatched Amount"), "fieldname": "dispatched_amount", "fieldtype": "Currency", "width": 155, "precision": 0})

    return columns


def get_user_name_map():
    ## Load all enabled users — email to first_name for resolving email-based owners
    users = frappe.db.sql("""
        SELECT name AS email, first_name
        FROM `tabUser`
        WHERE enabled = 1
            AND name != 'Guest'
    """, as_dict=True)
    user_name_map = {u["email"].lower(): u["first_name"] for u in users}
    user_name_map.update(PERSON_EMAILS)
    return user_name_map


def resolve_name(email_or_name, user_name_map):
    if not email_or_name:
        return email_or_name

    ## Step 1: resolve email to first_name via user_map
    resolved = user_name_map.get(email_or_name.lower(), email_or_name)

    ## Step 2: apply override for known typos or full name corrections
    cleaned = NAME_OVERRIDES.get(resolved, resolved)

    ## Step 3: strip and title-case as final safety net
    return cleaned.strip().title()


def get_allowed_persons(month, year):
    persons = set(ALLOWED_PERSONS)
    if month < 5:
        persons -= MAY_ONWARD_PERSONS
    if month >= 6:
        persons -= JUNE_ONWARD_EXCLUDED_PERSONS
    if (year, month) >= (2026, 7):
        persons -= JULY_2026_ONWARD_EXCLUDED_PERSONS
    if (year, month) >= (2026, 10):
        persons -= OCTOBER_2026_ONWARD_EXCLUDED_PERSONS
    return persons


def get_data(month, year, num_days):
    params        = {"month": month, "year": year}
    user_name_map = get_user_name_map()
    allowed_persons = get_allowed_persons(month, year)

    ## PACKING ORDERS: count distinct Sales Orders packed per person per day
    packing_orders_raw = frappe.db.sql("""
        SELECT
            custom_packer AS person,
            DAY(custom_date) AS day_num,
            COUNT(DISTINCT custom_sales_order) AS qty
        FROM `tabPacking List`
        WHERE docstatus = 1
            AND MONTH(custom_date) = %(month)s
            AND YEAR(custom_date)  = %(year)s
            AND custom_packer IS NOT NULL
            AND custom_packer NOT IN ('', 'Select')
            AND custom_sales_order IS NOT NULL
            AND custom_sales_order != ''
        GROUP BY custom_packer, DAY(custom_date)
    """, params, as_dict=True)

    packing_rows = [{"person": resolve_name(r["person"], user_name_map),
                     "activity": "Packing", "day_num": r["day_num"], "qty": r["qty"]}
                    for r in packing_orders_raw]

    ## PICKING ORDERS: count distinct Sales Orders picked per person per day
    picking_orders_raw = frappe.db.sql("""
        SELECT
            custom_picker AS person,
            DAY(custom_date) AS day_num,
            COUNT(DISTINCT custom_sales_order) AS qty
        FROM `tabPacking List`
        WHERE docstatus = 1
            AND MONTH(custom_date) = %(month)s
            AND YEAR(custom_date)  = %(year)s
            AND custom_picker IS NOT NULL
            AND custom_picker NOT IN ('', 'Select')
            AND custom_sales_order IS NOT NULL
            AND custom_sales_order != ''
        GROUP BY custom_picker, DAY(custom_date)
    """, params, as_dict=True)

    picking_rows = [{"person": resolve_name(r["person"], user_name_map),
                     "activity": "Picking", "day_num": r["day_num"], "qty": r["qty"]}
                    for r in picking_orders_raw]

    ## PICKED QUANTITY: sum picked item quantities per picker per day
    picked_qty_raw = frappe.db.sql("""
        SELECT
            pl.custom_picker AS person,
            SUM(COALESCE(pli.qty, 0)) AS qty
        FROM `tabPacking List` pl
        INNER JOIN `tabItems` pli
            ON pli.parent = pl.name
            AND pli.parenttype = 'Packing List'
            AND pli.parentfield = 'table_ttya'
        WHERE pl.docstatus = 1
            AND MONTH(pl.custom_date) = %(month)s
            AND YEAR(pl.custom_date)  = %(year)s
            AND pl.custom_picker IS NOT NULL
            AND pl.custom_picker NOT IN ('', 'Select')
            AND pl.custom_sales_order IS NOT NULL
            AND pl.custom_sales_order != ''
        GROUP BY pl.custom_picker
    """, params, as_dict=True)

    picked_qty_by_person = {}
    for r in picked_qty_raw:
        person = resolve_name(r["person"], user_name_map)
        picked_qty_by_person[person] = picked_qty_by_person.get(person, 0) + (r["qty"] or 0)

    ## PACKED QUANTITY: sum item quantities per packer. This is calculated
    ## independently from picked quantity because the picker and packer can be
    ## different people and can handle different Packing Lists.
    packed_qty_raw = frappe.db.sql("""
        SELECT
            pl.custom_packer AS person,
            SUM(COALESCE(pli.qty, 0)) AS qty
        FROM `tabPacking List` pl
        INNER JOIN `tabItems` pli
            ON pli.parent = pl.name
            AND pli.parenttype = 'Packing List'
            AND pli.parentfield = 'table_ttya'
        WHERE pl.docstatus = 1
            AND MONTH(pl.custom_date) = %(month)s
            AND YEAR(pl.custom_date)  = %(year)s
            AND pl.custom_packer IS NOT NULL
            AND pl.custom_packer NOT IN ('', 'Select')
            AND pl.custom_sales_order IS NOT NULL
            AND pl.custom_sales_order != ''
        GROUP BY pl.custom_packer
    """, params, as_dict=True)

    packed_qty_by_person = {}
    for r in packed_qty_raw:
        person = resolve_name(r["person"], user_name_map)
        packed_qty_by_person[person] = packed_qty_by_person.get(person, 0) + (r["qty"] or 0)

    ## PICKED SALES ORDER AMOUNT: picked item qty x Sales Order Item net rate.
    ## This avoids counting SO lines that were not actually picked.
    picked_so_amount_raw = frappe.db.sql("""
        SELECT
            pl.custom_picker AS person,
            SUM(COALESCE(pli.qty, 0) * COALESCE(soi.net_rate, 0)) AS amount
        FROM `tabPacking List` pl
        INNER JOIN `tabItems` pli
            ON pli.parent = pl.name
            AND pli.parenttype = 'Packing List'
            AND pli.parentfield = 'table_ttya'
        LEFT JOIN (
            SELECT
                parent,
                item_code,
                CASE
                    WHEN SUM(qty) != 0 THEN SUM(net_amount) / SUM(qty)
                    ELSE MAX(net_rate)
                END AS net_rate
            FROM `tabSales Order Item`
            GROUP BY parent, item_code
        ) soi
            ON soi.parent = pl.custom_sales_order
            AND soi.item_code = pli.item
        WHERE pl.docstatus = 1
            AND MONTH(pl.custom_date) = %(month)s
            AND YEAR(pl.custom_date)  = %(year)s
            AND pl.custom_picker IS NOT NULL
            AND pl.custom_picker NOT IN ('', 'Select')
            AND pl.custom_sales_order IS NOT NULL
            AND pl.custom_sales_order != ''
        GROUP BY pl.custom_picker
    """, params, as_dict=True)

    picked_so_amount_by_person = {}
    for r in picked_so_amount_raw:
        person = resolve_name(r["person"], user_name_map)
        picked_so_amount_by_person[person] = picked_so_amount_by_person.get(person, 0) + (r["amount"] or 0)

    ## PACKED SALES ORDER AMOUNT: packed item qty x Sales Order Item net rate.
    ## Packing and picking use the same Packing List items, attributed to their
    ## respective people.
    packed_so_amount_raw = frappe.db.sql("""
        SELECT
            pl.custom_packer AS person,
            SUM(COALESCE(pli.qty, 0) * COALESCE(soi.net_rate, 0)) AS amount
        FROM `tabPacking List` pl
        INNER JOIN `tabItems` pli
            ON pli.parent = pl.name
            AND pli.parenttype = 'Packing List'
            AND pli.parentfield = 'table_ttya'
        LEFT JOIN (
            SELECT
                parent,
                item_code,
                CASE
                    WHEN SUM(qty) != 0 THEN SUM(net_amount) / SUM(qty)
                    ELSE MAX(net_rate)
                END AS net_rate
            FROM `tabSales Order Item`
            GROUP BY parent, item_code
        ) soi
            ON soi.parent = pl.custom_sales_order
            AND soi.item_code = pli.item
        WHERE pl.docstatus = 1
            AND MONTH(pl.custom_date) = %(month)s
            AND YEAR(pl.custom_date)  = %(year)s
            AND pl.custom_packer IS NOT NULL
            AND pl.custom_packer NOT IN ('', 'Select')
            AND pl.custom_sales_order IS NOT NULL
            AND pl.custom_sales_order != ''
        GROUP BY pl.custom_packer
    """, params, as_dict=True)

    packed_so_amount_by_person = {}
    for r in packed_so_amount_raw:
        person = resolve_name(r["person"], user_name_map)
        packed_so_amount_by_person[person] = packed_so_amount_by_person.get(person, 0) + (r["amount"] or 0)

    ## VERIFY ORDERS: Verifier 1 = owner who submitted, Verifier 2 = custom_verifier_2
    ## Pull raw rows then deduplicate by (resolved_name, sales_order) in Python
    verifier_orders_raw = frappe.db.sql("""
        SELECT person, custom_date, custom_sales_order
        FROM (
            -- Verifier 1: the person who submitted the Packing List
            SELECT owner AS person, custom_date, custom_sales_order
            FROM `tabPacking List`
            WHERE docstatus = 1
                AND MONTH(custom_date) = %(month)s
                AND YEAR(custom_date)  = %(year)s
                AND custom_sales_order IS NOT NULL
                AND custom_sales_order != ''

            UNION ALL

            -- Verifier 2: explicitly selected on the form
            SELECT custom_verifier_2 AS person, custom_date, custom_sales_order
            FROM `tabPacking List`
            WHERE docstatus = 1
                AND MONTH(custom_date) = %(month)s
                AND YEAR(custom_date)  = %(year)s
                AND custom_verifier_2 IS NOT NULL
                AND custom_verifier_2 NOT IN ('', 'Select')
                AND custom_sales_order IS NOT NULL
                AND custom_sales_order != ''
        ) combined
    """, params, as_dict=True)

    ## Deduplicate by (resolved_name, sales_order) — avoids double count when V1 == V2
    seen       = set()
    verify_map = {}
    for r in verifier_orders_raw:
        name      = resolve_name(r["person"], user_name_map)
        so        = r["custom_sales_order"]
        day_num   = frappe.utils.getdate(r["custom_date"]).day
        dedup_key = (name, so)

        ## Skip if this person already counted for this SO
        if dedup_key in seen:
            continue
        seen.add(dedup_key)

        key = (name, day_num)
        verify_map[key] = verify_map.get(key, 0) + 1

    verifier_rows = [{"person": name, "activity": "Verify", "day_num": day_num, "qty": qty}
                     for (name, day_num), qty in verify_map.items()]

    ## VERIFIED QUANTITY: sum the Packing List item quantities attributed to
    ## each verifier. Raw rows are deduplicated after name resolution so the
    ## same person is not credited twice when stored once as an email and once
    ## as a name on the same Packing List.
    verified_qty_raw = frappe.db.sql("""
        SELECT packing_list, person, qty
        FROM (
            SELECT
                pl.name AS packing_list,
                pl.owner AS person,
                SUM(COALESCE(pli.qty, 0)) AS qty
            FROM `tabPacking List` pl
            INNER JOIN `tabItems` pli
                ON pli.parent = pl.name
                AND pli.parenttype = 'Packing List'
                AND pli.parentfield = 'table_ttya'
            WHERE pl.docstatus = 1
                AND MONTH(pl.custom_date) = %(month)s
                AND YEAR(pl.custom_date)  = %(year)s
                AND pl.owner IS NOT NULL
                AND pl.owner NOT IN ('', 'Select')
                AND pl.custom_sales_order IS NOT NULL
                AND pl.custom_sales_order != ''
            GROUP BY pl.name, pl.owner

            UNION ALL

            SELECT
                pl.name AS packing_list,
                pl.custom_verifier_2 AS person,
                SUM(COALESCE(pli.qty, 0)) AS qty
            FROM `tabPacking List` pl
            INNER JOIN `tabItems` pli
                ON pli.parent = pl.name
                AND pli.parenttype = 'Packing List'
                AND pli.parentfield = 'table_ttya'
            WHERE pl.docstatus = 1
                AND MONTH(pl.custom_date) = %(month)s
                AND YEAR(pl.custom_date)  = %(year)s
                AND pl.custom_verifier_2 IS NOT NULL
                AND pl.custom_verifier_2 NOT IN ('', 'Select')
                AND pl.custom_sales_order IS NOT NULL
                AND pl.custom_sales_order != ''
            GROUP BY pl.name, pl.custom_verifier_2
        ) verified_lists
    """, params, as_dict=True)

    verified_qty_by_person = {}
    seen_verified_lists = set()
    for r in verified_qty_raw:
        person = resolve_name(r["person"], user_name_map)
        dedup_key = (person, r["packing_list"])
        if dedup_key in seen_verified_lists:
            continue
        seen_verified_lists.add(dedup_key)
        verified_qty_by_person[person] = verified_qty_by_person.get(person, 0) + (r["qty"] or 0)

    ## VERIFIED SALES ORDER AMOUNT: value of the Packing List items handled by
    ## each verifier. UNION prevents double counting when verifier 1 and 2 are
    ## the same person on the same Packing List.
    verified_so_amount_raw = frappe.db.sql("""
        SELECT person, SUM(amount) AS amount
        FROM (
            SELECT
                pl.name AS packing_list,
                pl.owner AS person,
                SUM(COALESCE(pli.qty, 0) * COALESCE(soi.net_rate, 0)) AS amount
            FROM `tabPacking List` pl
            INNER JOIN `tabItems` pli
                ON pli.parent = pl.name
                AND pli.parenttype = 'Packing List'
                AND pli.parentfield = 'table_ttya'
            LEFT JOIN (
                SELECT
                    parent,
                    item_code,
                    CASE
                        WHEN SUM(qty) != 0 THEN SUM(net_amount) / SUM(qty)
                        ELSE MAX(net_rate)
                    END AS net_rate
                FROM `tabSales Order Item`
                GROUP BY parent, item_code
            ) soi
                ON soi.parent = pl.custom_sales_order
                AND soi.item_code = pli.item
            WHERE pl.docstatus = 1
                AND MONTH(pl.custom_date) = %(month)s
                AND YEAR(pl.custom_date)  = %(year)s
                AND pl.owner IS NOT NULL
                AND pl.owner NOT IN ('', 'Select')
                AND pl.custom_sales_order IS NOT NULL
                AND pl.custom_sales_order != ''
            GROUP BY pl.name, pl.owner

            UNION

            SELECT
                pl.name AS packing_list,
                pl.custom_verifier_2 AS person,
                SUM(COALESCE(pli.qty, 0) * COALESCE(soi.net_rate, 0)) AS amount
            FROM `tabPacking List` pl
            INNER JOIN `tabItems` pli
                ON pli.parent = pl.name
                AND pli.parenttype = 'Packing List'
                AND pli.parentfield = 'table_ttya'
            LEFT JOIN (
                SELECT
                    parent,
                    item_code,
                    CASE
                        WHEN SUM(qty) != 0 THEN SUM(net_amount) / SUM(qty)
                        ELSE MAX(net_rate)
                    END AS net_rate
                FROM `tabSales Order Item`
                GROUP BY parent, item_code
            ) soi
                ON soi.parent = pl.custom_sales_order
                AND soi.item_code = pli.item
            WHERE pl.docstatus = 1
                AND MONTH(pl.custom_date) = %(month)s
                AND YEAR(pl.custom_date)  = %(year)s
                AND pl.custom_verifier_2 IS NOT NULL
                AND pl.custom_verifier_2 NOT IN ('', 'Select')
                AND pl.custom_sales_order IS NOT NULL
                AND pl.custom_sales_order != ''
            GROUP BY pl.name, pl.custom_verifier_2
        ) verified_lists
        GROUP BY person
    """, params, as_dict=True)

    verified_so_amount_by_person = {}
    for r in verified_so_amount_raw:
        person = resolve_name(r["person"], user_name_map)
        verified_so_amount_by_person[person] = verified_so_amount_by_person.get(person, 0) + (r["amount"] or 0)

    ## BILLING: Version table — who changed workflow state from Packed to Billing
    billing_rows_raw = frappe.db.sql("""
        SELECT
            owner AS person,
            DAY(creation) AS day_num,
            COUNT(*) AS qty
        FROM `tabVersion`
        WHERE ref_doctype = 'Sales Order'
            AND MONTH(creation) = %(month)s
            AND YEAR(creation)  = %(year)s
            AND data LIKE '%%"workflow_state"%%Packed%%Billing%%'
        GROUP BY owner, DAY(creation)
    """, params, as_dict=True)

    billing_rows = [{"person": resolve_name(r["person"], user_name_map),
                     "activity": "Billing", "day_num": r["day_num"], "qty": r["qty"]}
                    for r in billing_rows_raw]

    ## BILLED SALES ORDER AMOUNT: net value of each Sales Order moved from
    ## Packed to Billing, attributed to the user who performed the transition.
    billed_so_amount_raw = frappe.db.sql("""
        SELECT
            v.owner AS person,
            SUM(COALESCE(so.net_total, 0)) AS amount
        FROM `tabVersion` v
        INNER JOIN `tabSales Order` so ON so.name = v.docname
        WHERE v.ref_doctype = 'Sales Order'
            AND MONTH(v.creation) = %(month)s
            AND YEAR(v.creation)  = %(year)s
            AND v.data LIKE '%%"workflow_state"%%Packed%%Billing%%'
        GROUP BY v.owner
    """, params, as_dict=True)

    billed_so_amount_by_person = {}
    for r in billed_so_amount_raw:
        person = resolve_name(r["person"], user_name_map)
        billed_so_amount_by_person[person] = billed_so_amount_by_person.get(person, 0) + (r["amount"] or 0)

    ## DISPATCH: Version table — who changed workflow from In Transit to Dispatched
    dispatch_rows_raw = frappe.db.sql("""
        SELECT
            owner AS person,
            DAY(creation) AS day_num,
            COUNT(*) AS qty
        FROM `tabVersion`
        WHERE ref_doctype = 'Sales Order'
            AND MONTH(creation) = %(month)s
            AND YEAR(creation)  = %(year)s
            AND data LIKE '%%"workflow_state"%%In Transit%%Dispatched%%'
        GROUP BY owner, DAY(creation)
    """, params, as_dict=True)

    dispatch_rows = [{"person": resolve_name(r["person"], user_name_map),
                      "activity": "Dispatch", "day_num": r["day_num"], "qty": r["qty"]}
                     for r in dispatch_rows_raw]

    ## DISPATCHED SALES ORDER AMOUNT: net value of each Sales Order moved to
    ## Dispatched, attributed to the user who performed the transition.
    dispatched_so_amount_raw = frappe.db.sql("""
        SELECT
            v.owner AS person,
            SUM(COALESCE(so.net_total, 0)) AS amount
        FROM `tabVersion` v
        INNER JOIN `tabSales Order` so ON so.name = v.docname
        WHERE v.ref_doctype = 'Sales Order'
            AND MONTH(v.creation) = %(month)s
            AND YEAR(v.creation)  = %(year)s
            AND v.data LIKE '%%"workflow_state"%%In Transit%%Dispatched%%'
        GROUP BY v.owner
    """, params, as_dict=True)

    dispatched_so_amount_by_person = {}
    for r in dispatched_so_amount_raw:
        person = resolve_name(r["person"], user_name_map)
        dispatched_so_amount_by_person[person] = dispatched_so_amount_by_person.get(person, 0) + (r["amount"] or 0)

    all_rows = packing_rows + picking_rows + verifier_rows + billing_rows + dispatch_rows

    persons        = sorted(allowed_persons)
    activities     = ["Packing", "Picking", "Verify", "Billing", "Dispatch"]
    activity_order = {a: i for i, a in enumerate(activities)}

    ## Build empty pivot grid for every allowed person x activity
    pivot = {}
    for person in persons:
        for activity in activities:
            pivot[(person, activity)] = {
                "person":   person,
                "activity": activity,
                **{f"day_{d}": 0 for d in range(1, num_days + 1)}
            }

    ## Fill real data — rows for persons not in ALLOWED_PERSONS are silently skipped
    for row in all_rows:
        key = (row["person"], row["activity"])
        if key in pivot:
            pivot[key][f"day_{row['day_num']}"] += (row["qty"] or 0)

    working_days = num_days
    data         = []
    activity_amounts = {
        "Packing": packed_so_amount_by_person,
        "Picking": picked_so_amount_by_person,
        "Verify": verified_so_amount_by_person,
        "Billing": billed_so_amount_by_person,
        "Dispatch": dispatched_so_amount_by_person,
    }

    ## Group pivot keys by person sorted by activity order
    persons_keys = {}
    for key in sorted(pivot.keys(), key=lambda k: (k[0], activity_order.get(k[1], 99))):
        person = key[0]
        if person not in persons_keys:
            persons_keys[person] = []
        persons_keys[person].append(key)

    for person, keys in persons_keys.items():
        totals_by_activity = {}
        person_rows        = []

        for i, key in enumerate(keys):
            row      = pivot[key]
            activity = key[1]

            ## Total = sum of all day columns for this activity row
            total            = sum(row[f"day_{d}"] for d in range(1, num_days + 1))
            row["total"]     = total
            row["daily_avg"] = round(total / working_days, 1) if working_days else 0
            row["person"]    = person if i == 0 else ""
            row["_is_first_row"] = 1 if i == 0 else 0
            row["_is_last_row"]  = 0

            ## Each summary column shows its own activity total — None on all other rows
            ## These match exactly what the day columns add up to
            row["total_packing"]    = total if activity == "Packing"  else None
            row["total_picking"]    = total if activity == "Picking"  else None
            row["total_qty_picked"] = int(picked_qty_by_person.get(person, 0)) if activity == "Picking" else None
            row["total_qty_packed"] = int(packed_qty_by_person.get(person, 0)) if activity == "Packing" else None
            row["total_qty_verified"] = int(verified_qty_by_person.get(person, 0)) if activity == "Verify" else None
            activity_amount = int(round(activity_amounts[activity].get(person, 0)))
            row["packing_amount"] = activity_amount if activity == "Packing" else None
            row["picking_amount"] = activity_amount if activity == "Picking" else None
            row["verify_amount"] = activity_amount if activity == "Verify" else None
            row["billed_amount"] = activity_amount if activity == "Billing" else None
            row["dispatched_amount"] = activity_amount if activity == "Dispatch" else None
            row["total_verified"]   = total if activity == "Verify"   else None
            row["total_billing"]    = total if activity == "Billing"  else None
            row["total_dispatched"] = total if activity == "Dispatch" else None

            ## Combined totals cleared here — filled on last row below
            row["total_all_4"]       = None
            row["overall_daily_avg"] = None

            totals_by_activity[activity] = total
            person_rows.append(row)

        ## Combined summary placed on last row per person
        if person_rows:
            t_packing   = totals_by_activity.get("Packing", 0)
            t_picking   = totals_by_activity.get("Picking", 0)
            t_verified  = totals_by_activity.get("Verify",  0)
            t_billing   = totals_by_activity.get("Billing", 0)
            t_dispatched = totals_by_activity.get("Dispatch", 0)
            total_all_4 = t_packing + t_picking + t_verified + t_billing + t_dispatched

            last = person_rows[-1]
            last["_is_last_row"]      = 1
            last["total_all_4"]       = total_all_4
            last["overall_daily_avg"] = round(total_all_4 / working_days, 1) if working_days else 0

        data.extend(person_rows)

    return data
