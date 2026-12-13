"""gesc_app's reports in the financial sidebars: ERPNext's "Financial Reports" and the
financial auditor's "المراجع المالي".

ERPNext's sidebar is synced from its files on migrate, so the links are added again after
every migrate (after_migrate), each once, after the item named for it. A sidebar the site
does not have is skipped.

The desk icon of a sidebar opens its first link, which in ERPNext's "Financial Reports" is
the Balance Sheet: a Home link to the Financial Reports workspace goes first, as in ERPNext's
other sidebars, so the icon opens the workspace.
"""

import frappe

# Sidebar: (report, label, the item it follows)
SIDEBARS = {
	"Financial Reports": (
		("كشف حساب", "كشف حساب", "Supplier Ledger Summary"),
		("ملخص دفتر الاستاذ للعميل والمشروع", "ملخص دفتر الاستاذ للعميل والمشروع", "Customer Ledger Summary"),
		("الموقف المالي للعقود", "الموقف المالي للعقود", "Accounts Receivable Summary"),
		("قيم المخزون حسب المخزن", "قيم المخزون حسب المخزن", "Trial Balance"),
	),
	"المراجع المالي": (
		("كشف حساب", "كشف حساب", "General Ledger"),
		("ملخص دفتر الاستاذ للعميل والمشروع", "ملخص دفتر الاستاذ للعميل والمشروع", "كشف حساب"),
		("الموقف المالي للعقود", "الموقف المالي للعقود", "Accounts Receivable"),
		("قيم المخزون حسب المخزن", "قيم المخزون حسب المخزن", "Stock Ledger"),
	),
}


# Sidebar: the workspace its Home link opens
HOMES = {"Financial Reports": "Financial Reports"}


def setup():
	for sidebar, reports in SIDEBARS.items():
		if frappe.db.exists("Workspace Sidebar", sidebar):
			add_reports(sidebar, reports)
	for sidebar, workspace in HOMES.items():
		if frappe.db.exists("Workspace Sidebar", sidebar) and frappe.db.exists("Workspace", workspace):
			add_home(sidebar, workspace)


def add_home(name, workspace):
	"""A Home link to the workspace, first in the sidebar, once."""
	sidebar = frappe.get_doc("Workspace Sidebar", name)
	if any(item.link_type == "Workspace" and item.link_to == workspace for item in sidebar.items):
		return
	items = list(sidebar.items)
	row = sidebar.append(
		"items",
		{"label": "Home", "type": "Link", "link_type": "Workspace", "link_to": workspace, "icon": "home"},
	)
	items.insert(0, row)
	for idx, item in enumerate(items, 1):
		item.idx = idx
	sidebar.items = items
	sidebar.flags.ignore_permissions = True
	sidebar.save()


def add_reports(name, reports):
	sidebar = frappe.get_doc("Workspace Sidebar", name)
	changed = False
	for report, label, after in reports:
		if not frappe.db.exists("Report", report):
			continue
		if any(item.link_type == "Report" and item.link_to == report for item in sidebar.items):
			continue
		items = list(sidebar.items)
		position = next(
			(i + 1 for i, item in enumerate(items) if item.link_to == after),
			len(items),
		)
		row = sidebar.append(
			"items", {"label": label, "type": "Link", "link_type": "Report", "link_to": report, "child": 1}
		)
		items.insert(position, row)
		for idx, item in enumerate(items, 1):
			item.idx = idx
		sidebar.items = items
		changed = True
	if changed:
		sidebar.flags.ignore_permissions = True
		sidebar.save()
