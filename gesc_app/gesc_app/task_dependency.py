"""A task that depends on other tasks (its «يعتمد على» table) is not started while any of
them is still open: its status does not leave Open/Overdue and its workflow does not move
on until every task it depends on is Completed or Cancelled. Cancelling it stays allowed.

The role set in Projects Settings (Projects Manager when empty) may start it anyway; that
is noted on the task. A group task's own sub-tasks are left out: ERPNext puts them in the
group's table so the group is not completed before them, not to hold the group back.

Once a task is closed, those assigned to the tasks it was holding back, and now free,
are told."""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification
from frappe.utils import get_link_to_form

OVERRIDE_ROLE_FIELD = "custom_task_dependency_override_role"
DEFAULT_OVERRIDE_ROLE = "Projects Manager"

CLOSED = ("Completed", "Cancelled")
NOT_STARTED = ("Open", "Overdue", "Template")
STARTED = ("Working", "Pending Review", "Completed")
WORKFLOW_OPEN = "مفتوحة"
WORKFLOW_CANCELLED = "ملغي"


def setup():
	create_custom_fields(
		{
			"Projects Settings": [
				{
					"fieldname": OVERRIDE_ROLE_FIELD,
					"label": "دور تجاوز اعتمادية المهام",
					"fieldtype": "Link",
					"options": "Role",
					"insert_after": "custom_project_exception_role",
					"description": "يبدأ مهمة قبل إقفال المهام التي تعتمد عليها. لو فارغ: Projects Manager.",
					"module": "Gesc App",
				},
			],
		},
		update=True,
	)


def get_blocking_tasks(doc):
	"""The tasks this one depends on that are still open, as dicts (name, subject, status)."""
	blocking = []
	names = [row.task for row in doc.get("depends_on") or [] if row.task and row.task != doc.name]
	if names:
		blocking = [
			t
			for t in frappe.get_all(
				"Task",
				filters={"name": ["in", names], "status": ["not in", CLOSED]},
				fields=["name", "subject", "status", "parent_task"],
			)
			# A group's own sub-tasks do not hold the group back.
			if t.parent_task != doc.name
		]

	# A sub-task waits with its group: what holds the group back holds it back too.
	if doc.get("parent_task"):
		seen = {t.name for t in blocking}
		blocking += [
			t for t in get_blocking_tasks(frappe.get_doc("Task", doc.parent_task)) if t.name not in seen
		]
	return blocking


def _is_starting(doc, before):
	old_status = before.status if before else "Open"
	if old_status in NOT_STARTED and doc.status in STARTED:
		return True

	old_state = (before and before.get("workflow_state")) or WORKFLOW_OPEN
	new_state = doc.get("workflow_state") or WORKFLOW_OPEN
	return old_state == WORKFLOW_OPEN and new_state not in (WORKFLOW_OPEN, WORKFLOW_CANCELLED)


def override_role():
	return frappe.db.get_single_value("Projects Settings", OVERRIDE_ROLE_FIELD) or DEFAULT_OVERRIDE_ROLE


def can_override():
	return override_role() in frappe.get_roles() or "System Manager" in frappe.get_roles()


def validate(doc, method=None):
	if frappe.flags.in_migrate or frappe.flags.in_install or frappe.flags.in_patch:
		return
	if not _is_starting(doc, doc.get_doc_before_save()):
		return

	blocking = get_blocking_tasks(doc)
	if not blocking:
		return

	listing = "<br>".join(f"• {frappe.bold(t.subject or t.name)} ({_(t.status)})" for t in blocking)
	if not can_override():
		frappe.throw(
			_("لا يمكن بدء العمل على هذه المهمة قبل إقفال المهام التي تعتمد عليها:<br>{0}").format(listing),
			title=_("المهمة مقفولة"),
		)

	doc.flags.dependency_override = [(t.name, t.subject) for t in blocking]


def on_update(doc, method=None):
	if doc.flags.dependency_override:
		names, doc.flags.dependency_override = doc.flags.dependency_override, None
		doc.add_comment(
			"Info",
			_("بدأت المهمة قبل إقفال المهام التي تعتمد عليها: {0}").format(
				"، ".join(get_link_to_form("Task", name, subject or name) for name, subject in names)
			),
		)

	if doc.status in CLOSED and doc.has_value_changed("status"):
		notify_released_tasks(doc)


def notify_released_tasks(doc):
	"""Tell those assigned to the tasks that were waiting on this one, and wait on nothing else now."""
	waiting = frappe.get_all(
		"Task Depends On",
		filters={"task": doc.name, "parenttype": "Task"},
		pluck="parent",
		distinct=True,
	)
	# The sub-tasks of a released group are released with it.
	waiting += [
		child
		for group in list(waiting)
		for child in frappe.get_all("Task", filters={"parent_task": group}, pluck="name", order_by="lft")
		if child not in waiting and child != doc.name
	]
	for name in waiting:
		# The group of this sub-task is not held back by it (see get_blocking_tasks).
		if name == doc.parent_task:
			continue
		task = frappe.get_doc("Task", name)
		if task.status not in NOT_STARTED or get_blocking_tasks(task):
			continue

		# A template task whose people wait for it is assigned now (if its start date has
		# come); the assignment itself tells them.
		from gesc_app.gesc_app.task_start_assignment import assign_if_due

		if assign_if_due(task):
			continue

		users = set(frappe.parse_json(task.get("_assign") or "[]"))
		if not users:
			continue
		enqueue_create_notification(
			list(users),
			{
				"type": "Alert",
				"document_type": "Task",
				"document_name": task.name,
				"subject": _("المهمة {0} صارت متاحة للعمل بعد إقفال {1}").format(
					frappe.bold(task.subject or task.name), frappe.bold(doc.subject or doc.name)
				),
				"from_user": frappe.session.user,
			},
		)


def onload(doc, method=None):
	if doc.is_new() or doc.status not in NOT_STARTED:
		return
	blocking = get_blocking_tasks(doc)
	if blocking:
		doc.set_onload(
			"blocking_tasks",
			{"tasks": blocking, "can_override": can_override()},
		)
