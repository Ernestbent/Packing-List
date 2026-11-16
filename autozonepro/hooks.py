app_name = "autozonepro"
app_title = "Autozonepro"
app_publisher = "Ernest Benedict"
app_description = "All Customizations"
app_email = "ernestben69@gmail.com"
app_license = "mit"

# Apps
# ------------------

# required_apps = []

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "autozonepro",
# 		"logo": "/assets/autozonepro/logo.png",
# 		"title": "Autozonepro",
# 		"route": "/autozonepro",
# 		"has_permission": "autozonepro.api.permission.has_app_permission"
# 	}
# ]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/autozonepro/css/autozonepro.css"
# app_include_js = "/assets/autozonepro/js/autozonepro.js"

# include js, css files in header of web template
# web_include_css = "/assets/autozonepro/css/autozonepro.css"
# web_include_js = "/assets/autozonepro/js/autozonepro.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "autozonepro/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
doctype_js = {
    "Sales Order": [
        "public/js/hide_sales_order_butttons.js",
        "public/js/main_location_stock_transfer.js",
        "public/js/keep_gate_pass_on_sales_order_cancel.js",
        # "public/js/update_delivery_note.js",
        # "public/js/verify_packing_list.js",
        "public/js/get_courier_details.js",
        "public/js/exclusive_sales_order_item.js",
        # "public/js/sales_order_zero_rate_workflow_check.js",
    ],
    "Packing List":[
        "public/js/packing_list_box-entry.js",
        # "public/js/js/packing_list_logic.js",
        "public/js/enter_box_details.js",
    ],
    "Delivery Note":[
        "public/js/add_packing_list_on_dn.js"
    ],
    "Pick List":[
        # "public/js/add_packing_list_on_pl.js"
    ],
    "Report": [
        "public/js/report.js"
    ],
}

doctype_list_js = {
    "Sales Order" : [
        "public/js/generate_gate_pass.js",
        "public/js/restrict_bulk_courier_details.js",
        ]
}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "autozonepro/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Remote User": "third-party-shipment"
# }

after_migrate = "autozonepro.autozonepro.setup.after_migrate"

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "autozonepro.utils.jinja_methods",
# 	"filters": "autozonepro.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "autozonepro.install.before_install"
# after_install = "autozonepro.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "autozonepro.uninstall.before_uninstall"
# after_uninstall = "autozonepro.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "autozonepro.utils.before_app_install"
# after_app_install = "autozonepro.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "autozonepro.utils.before_app_uninstall"
# after_app_uninstall = "autozonepro.utils.after_app_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "autozonepro.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# DocType Class
# ---------------
# Override standard doctype classes

# override_doctype_class = {
# 	"ToDo": "custom_app.overrides.CustomToDo
# }

# Document Events
# ---------------
# Hook on document methods and events

doc_events = {
	"Delivery Note": {
		"on_submit": [
			"autozonepro.autozonepro.custom_scripts.remote_shipment_whatsapp.queue_remote_shipment_notification",
			"autozonepro.autozonepro.custom_scripts.remote_shipment_whatsapp.queue_remote_shipment_email",
		],
	},
    "Sales Invoice": {
        "on_submit": "autozonepro.autozonepro.custom_scripts.sales_invoice_hooks.on_submit",
        "on_cancel": "autozonepro.autozonepro.custom_scripts.gate_pass_hooks.allow_gate_pass_link_on_cancel",
    },
    "Gate Pass": {
        "on_submit": "autozonepro.autozonepro.custom_scripts.gate_pass_hooks.on_submit"
    },
    "Pick List": {
        "validate": "autozonepro.autozonepro.custom_scripts.pick_list_free_items.remove_orphaned_free_items",
        "before_submit": "autozonepro.autozonepro.custom_scripts.pick_list.before_submit",
    },
    "Payment Entry": {
        "before_insert": "autozonepro.autozonepro.custom_scripts.payment_entry_hooks.validate",
        "validate": "autozonepro.autozonepro.custom_scripts.payment_entry_hooks.validate",
        "before_save": "autozonepro.autozonepro.custom_scripts.payment_entry_hooks.validate",
        "before_submit": "autozonepro.autozonepro.custom_scripts.payment_entry_hooks.validate",
    },
    "Sales Order": {
        # "on_submit": "autozonepro.autozonepro.custom_scripts.restrict_zero_rates.on_submit",
        "validate": [
            "autozonepro.autozonepro.custom_scripts.exclusive_sales_order_item.validate",
            "autozonepro.autozonepro.custom_scripts.sales_order_hooks.validate",
            "autozonepro.autozonepro.custom_scripts.sales_order_item_limit.validate_sales_order_item_limits",
            "autozonepro.autozonepro.custom_scripts.sales_order_pick_list_stock.validate",
        ],
        "before_update_after_submit": [
            "autozonepro.autozonepro.custom_scripts.protect_special_dispatch.validate",
            "autozonepro.autozonepro.custom_scripts.sales_order_pick_list_stock.before_update_after_submit",
            "autozonepro.autozonepro.custom_scripts.check_packing_lists.before_update_after_submit",
        ],
        "on_update_after_submit": "autozonepro.autozonepro.custom_scripts.special_item_auto_fulfillment.on_update_after_submit",
        "before_submit": "autozonepro.autozonepro.custom_scripts.sales_order_item_limit.validate_sales_order_item_limits",
        "on_workflow_action": "autozonepro.autozonepro.custom_scripts.get_gate_pass_data.validate_gate_pass_before_transit",
        "on_cancel": "autozonepro.autozonepro.custom_scripts.gate_pass_hooks.allow_gate_pass_link_on_cancel",
    },
}

fixtures = [
    {
        "doctype": "Client Script",
        "filters": [["name", "=", "Pick List Freebie Synchronization"]],
    }
]

override_doctype_class = {
    "Customer": "autozonepro.autozonepro.overrides.customer.CustomCustomer",
    "Report": "autozonepro.autozonepro.overrides.report.SynchronousReport",
}

# Scheduled Tasks
# ---------------

scheduler_events = {
    "cron": {
        "*/5 * * * *": [
            "autozonepro.autozonepro.custom_scripts.tyre_dispatch_summary.queue_daily_summary",
        ],
        "0 7 * * *": [
            "autozonepro.autozonepro.custom_scripts.price_change_mail.send_price_changes",
        ],
    }
}

# scheduler_events = {,
#     "cron": {
#         "0 7 * * *": [
#             # "autozonepro.autozonepro.custom_scripts.send_notifications_Pending_orders.send_picking_orders_notifications",
#             "autozonepro.autozonepro.custom_scripts.send_notifications_Pending_orders.send_morning_pending_credit_notifications",
#         ],
#         "0 18 * * *": [
#             "autozonepro.autozonepro.custom_scripts.send_notifications_pending_orders_eve.send_evening_pending_orders_notifications",
#             "autozonepro.autozonepro.custom_scripts.send_notifications_billed_orders.send_billed_orders_notifications",
#             "autozonepro.autozonepro.custom_scripts.send_evening_on_hold_notifications.send_evening_on_hold_notifications",
#         ],
#     }
# }

# Testing
# -------

# before_tests = "autozonepro.install.before_tests"

# Overriding Methods
# ------------------------------
#
override_whitelisted_methods = {
    "frappe.desk.form.linked_with.get_submitted_linked_docs": "autozonepro.autozonepro.custom_scripts.linked_document_cancellation.get_submitted_linked_docs",
    "frappe.desk.form.linked_with.cancel_all_linked_docs": "autozonepro.autozonepro.custom_scripts.linked_document_cancellation.cancel_all_linked_docs",
}
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "autozonepro.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
auto_cancel_exempted_doctypes = ["Gate Pass"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["autozonepro.utils.before_request"]
# after_request = ["autozonepro.utils.after_request"]

# Job Events
# ----------
# before_job = ["autozonepro.utils.before_job"]
# after_job = ["autozonepro.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]


# Automatically update python controller files with type annotations for this app.

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }
# fixtures = [
#     {
#         "doctype": "Workflow",
#         "filters": [
#             ["workflow_name", "=", "Workflow Revised 2 with Automatic Transitions."]
#         ]
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }
# fixtures = [
#     {
#         "doctype": "Workflow",
#         "filters": [
#             ["workflow_name", "=", "Workflow Revised 2 with Automatic Transitions."]
#         ]
# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"autozonepro.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }
# fixtures = [
#     {
#         "doctype": "Workflow",
#         "filters": [
#             ["workflow_name", "=", "Workflow Revised 2 with Automatic Transitions."]
#         ]
#     }
# ]
