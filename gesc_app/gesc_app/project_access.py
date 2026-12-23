"""Whoever is assigned a project can read its documents: its contracts and their quotations,
its Material Requests and its Stock Entries.

The project's contracts are its Sales Orders (the main contract and its addenda, and the one
on the project's own field); their quotations are the ones their items were made from. Its
Material Requests and Stock Entries are those with the project on the header or on an item.
A user with an open assignment (ToDo) on the project is given read on them through a share,
when their roles do not let them read them already (a Site Engineer reads only the Sales
Orders they made, say).

The Site Engineer of a pre-quotation inspection (who made the task, or is or was assigned
it) reads the Quotation made from it the same way, so it shows in the task's connections:
the Technical Office makes it, and a Site Engineer's role reads only their own. Closing the
assignment, as finishing the inspection does, does not take it back; cancelling it does.

The shares given here carry a mark, so they are taken back when no open assignment needs
them any more: the assignment closed or deleted, or the contract moved to another project.
A share that someone widened since (write, submit, share) is left, only unmarked; shares
given any other way are never touched.

Each change is applied as its transaction is committed, once per user.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.share import get_share_name

MODULE = "Gesc App"
MARK = "custom_from_project_assignment"
FLAG = "gesc_project_access_users"
SKIPPED_USERS = ("Administrator", "Guest")
SITE_ENGINEER = "Site Engineer"


def setup():
	create_custom_fields(
		{
			"DocShare": [
				{
					"fieldname": MARK,
					"label": "من التكليف بالمشروع",
					"fieldtype": "Check",
					"insert_after": "everyone",
					"read_only": 1,
					"description": "مشاركة قراءة أعطاها التكليف بمشروع على عقوده وعروض أسعارها؛ تُسحب بانتهاء التكليف.",
					"module": MODULE,
				}
			]
		},
		update=True,
	)
	users = set(
		frappe.get_all("ToDo", filters={"reference_type": "Project", "status": "Open"}, pluck="allocated_to")
	) | set(frappe.get_all("DocShare", filters={MARK: 1}, pluck="user"))
	users |= set(frappe.get_all("Has Role", filters={"role": SITE_ENGINEER, "parenttype": "User"}, pluck="parent"))
	for user in users:
		sync_user(user)


# Hooks ------------------------------------------------------------------------------------


def on_todo_change(todo, method=None):
	if todo.reference_type != "Project" and not (
		todo.reference_type == "Task"
		and frappe.db.exists("Quotation", {"custom_task": todo.reference_name, "docstatus": ("<", 2)})
	):
		return
	before = todo.get_doc_before_save()
	_queue({todo.allocated_to, before.allocated_to if before else None})


def on_sales_order_change(doc, method=None):
	before = doc.get_doc_before_save()
	_queue(_assignees({doc.project, before.project if before else None}))


# The project fields of a Material Request or Stock Entry: on the header and on the items.
PROJECT_FIELDS = {"Material Request": ("custom_sample_project",), "Stock Entry": ("project",)}


def on_project_document_change(doc, method=None):
	"""A Material Request or Stock Entry saved, submitted, cancelled or deleted: the
	assignees of its projects, before and after, are brought up to date."""
	projects = set()
	for version in (doc, doc.get_doc_before_save()):
		if not version:
			continue
		projects |= {version.get(field) for field in PROJECT_FIELDS.get(doc.doctype, ())}
		projects |= {row.get("project") for row in version.get("items") or []}
	_queue(_assignees(projects))


def on_quotation_change(doc, method=None):
	"""A Quotation made from an inspection, submitted, cancelled, deleted or moved to another
	task: the Site Engineers of its tasks are brought up to date."""
	before = doc.get_doc_before_save()
	tasks = {doc.get("custom_task"), before.get("custom_task") if before else None}
	if method == "on_update" and before and len(tasks) == 1:
		return
	_queue(_site_engineers(tasks))


def on_project_change(doc, method=None):
	if doc.has_value_changed("sales_order"):
		_queue(_assignees({doc.name}))


def _assignees(projects):
	projects = [p for p in projects if p]
	if not projects:
		return set()
	return set(
		frappe.get_all(
			"ToDo",
			filters={"reference_type": "Project", "reference_name": ("in", projects), "status": "Open"},
			pluck="allocated_to",
		)
	)


def _site_engineers(tasks):
	tasks = frappe.get_all(
		"Task",
		filters={"name": ("in", [t for t in tasks if t] or [""]), "custom_is_pre_quotation_inspection": 1},
		fields=["name", "owner"],
	)
	if not tasks:
		return set()
	users = {task.owner for task in tasks} | set(
		frappe.get_all(
			"ToDo",
			filters={
				"reference_type": "Task",
				"reference_name": ("in", [task.name for task in tasks]),
				"status": ("!=", "Cancelled"),
			},
			pluck="allocated_to",
		)
	)
	return {user for user in users if user and SITE_ENGINEER in frappe.get_roles(user)}


def _queue(users):
	users = {user for user in users if user and user not in SKIPPED_USERS}
	if not users:
		return
	frappe.local.flags.setdefault(FLAG, set()).update(users)
	frappe.db.before_commit.add(_apply_queued)


def _apply_queued():
	for user in frappe.local.flags.pop(FLAG, set()):
		sync_user(user)


# Sharing ----------------------------------------------------------------------------------


def sync_user(user):
	"""Give the user read on their projects' contracts and quotations, and take back what
	this gave and no project needs now."""
	wanted = set() if user in SKIPPED_USERS or not frappe.db.get_value("User", user, "enabled") else documents_for(user)
	marked = {
		(row.share_doctype, row.share_name): row
		for row in frappe.get_all(
			"DocShare",
			filters={"user": user, MARK: 1},
			fields=["name", "share_doctype", "share_name", "write", "submit", "share"],
		)
	}

	for doctype, name in wanted - set(marked):
		if get_share_name(doctype, name, user, 0) or frappe.has_permission(doctype, "read", name, user=user):
			continue
		share = frappe.new_doc("DocShare")
		share.update({"user": user, "share_doctype": doctype, "share_name": name, "read": 1, MARK: 1})
		share.flags.ignore_share_permission = True
		share.insert(ignore_permissions=True)

	for key, row in marked.items():
		if key in wanted:
			continue
		if not frappe.db.exists(row.share_doctype, row.share_name):
			# The document was deleted: its share goes with it (a DocShare's on_trash would
			# comment on the deleted document).
			frappe.db.delete("DocShare", row.name)
			continue
		if row.write or row.submit or row.share:
			frappe.db.set_value("DocShare", row.name, MARK, 0, update_modified=False)
			continue
		share = frappe.get_doc("DocShare", row.name)
		share.flags.ignore_share_permission = True
		share.delete(ignore_permissions=True)


def documents_for(user):
	return project_documents_for(user) | inspection_quotations_for(user)


def inspection_quotations_for(user):
	"""The Quotations made from the inspections of this Site Engineer. Only the Quotation's
	own link counts: the task's Quotation field is filled by hand, by anyone editing the task."""
	if SITE_ENGINEER not in frappe.get_roles(user):
		return set()
	tasks = set(
		frappe.get_all(
			"ToDo",
			filters={"reference_type": "Task", "allocated_to": user, "status": ("!=", "Cancelled")},
			pluck="reference_name",
		)
	)
	inspections = frappe.get_all(
		"Task",
		filters={"custom_is_pre_quotation_inspection": 1},
		or_filters={"owner": user, "name": ("in", list(tasks) or [""])},
		pluck="name",
	)
	if not inspections:
		return set()
	return {
		("Quotation", name)
		for name in frappe.get_all(
			"Quotation", filters={"custom_task": ("in", inspections), "docstatus": ("<", 2)}, pluck="name"
		)
	}


def project_documents_for(user):
	projects = frappe.get_all(
		"ToDo", filters={"reference_type": "Project", "allocated_to": user, "status": "Open"}, pluck="reference_name"
	)
	if not projects:
		return set()
	orders = set(
		frappe.get_all("Sales Order", filters={"project": ("in", projects), "docstatus": ("<", 2)}, pluck="name")
	)
	orders |= {
		order
		for order in frappe.get_all("Project", filters={"name": ("in", projects)}, pluck="sales_order")
		if order and frappe.db.get_value("Sales Order", order, "docstatus") in (0, 1)
	}
	quotations = set()
	if orders:
		quotations = set(
			frappe.get_all(
				"Sales Order Item",
				filters={"parent": ("in", list(orders)), "prevdoc_docname": ("is", "set")},
				pluck="prevdoc_docname",
			)
		)
		quotations = set(frappe.get_all("Quotation", filters={"name": ("in", list(quotations))}, pluck="name")) if quotations else set()
	material_requests = set(
		frappe.get_all(
			"Material Request Item",
			filters={"project": ("in", projects), "docstatus": ("<", 2)},
			pluck="parent",
		)
	) | set(
		frappe.get_all(
			"Material Request",
			filters={"custom_sample_project": ("in", projects), "docstatus": ("<", 2)},
			pluck="name",
		)
	)
	stock_entries = set(
		frappe.get_all("Stock Entry", filters={"project": ("in", projects), "docstatus": ("<", 2)}, pluck="name")
	) | set(
		frappe.get_all(
			"Stock Entry Detail",
			filters={"project": ("in", projects), "docstatus": ("<", 2)},
			pluck="parent",
		)
	)
	return (
		{("Sales Order", name) for name in orders}
		| {("Quotation", name) for name in quotations}
		| {("Material Request", name) for name in material_requests}
		| {("Stock Entry", name) for name in stock_entries}
	)
