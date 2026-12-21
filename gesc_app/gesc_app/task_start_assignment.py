"""Assigning a template task on its start date.

A Project Task Template row names who does the task: one employee or a team. Its task
keeps them in «يُكلَّف عند البدء» and they are assigned it (a ToDo, so they are told) on
the task's expected start date, not before. A task still waiting on the tasks it depends
on (task_dependency) is assigned once they are closed, if its start date has come.

A single employee also becomes the task's «المسئول»."""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.desk.form.assign_to import _add
from frappe.utils import add_days, format_date, getdate, today

ASSIGNEES_FIELD = "custom_start_assignees"
ASSIGNED_FIELD = "custom_start_assigned"
NOT_STARTED = ("Open", "Overdue")


def setup():
	create_custom_fields(
		{
			"Task": [
				{
					"fieldname": ASSIGNEES_FIELD,
					"label": "يُكلَّف عند البدء",
					"fieldtype": "Small Text",
					"insert_after": "custom_responsible_person",
					"read_only": 1,
					"no_copy": 1,
					"depends_on": f"eval:doc.{ASSIGNEES_FIELD}",
					"description": "من نموذج التاسكات: يُكلَّفون بالمهمة في تاريخ بدايتها المتوقع.",
					"module": "Gesc App",
				},
				{
					"fieldname": ASSIGNED_FIELD,
					"label": "تم التكليف عند البدء",
					"fieldtype": "Check",
					"insert_after": ASSIGNEES_FIELD,
					"read_only": 1,
					"hidden": 1,
					"no_copy": 1,
					"module": "Gesc App",
				},
			],
		},
		update=True,
	)


def daily():
	"""Tasks whose start date has come and whose people are not assigned yet."""
	for name in frappe.get_all(
		"Task",
		filters={
			ASSIGNED_FIELD: 0,
			ASSIGNEES_FIELD: ["is", "set"],
			"status": ["in", NOT_STARTED],
			# exp_start_date is a Datetime: anything before tomorrow.
			"exp_start_date": ["<", add_days(today(), 1)],
		},
		pluck="name",
	):
		try:
			assign_if_due(frappe.get_doc("Task", name))
			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			frappe.log_error(title=f"Task start assignment: {name}")


def assign_if_due(task):
	"""Assign the task's people if its start date has come and nothing holds it back.
	True once they are assigned."""
	if task.get(ASSIGNED_FIELD) or not task.get(ASSIGNEES_FIELD) or task.status not in NOT_STARTED:
		return False
	if not task.exp_start_date or getdate(task.exp_start_date) > getdate(today()):
		return False

	from gesc_app.gesc_app.doctype.project_task_template.project_task_template import parse_employees
	from gesc_app.gesc_app.task_dependency import get_blocking_tasks

	if get_blocking_tasks(task):
		return False

	employees = parse_employees(task.get(ASSIGNEES_FIELD))
	users = dict(
		frappe.get_all(
			"Employee", filters={"name": ["in", employees]}, fields=["name", "user_id"], as_list=True
		)
	)
	enabled = set(
		frappe.get_all(
			"User", filters={"name": ["in", [u for u in users.values() if u]], "enabled": 1}, pluck="name"
		)
	)
	assign_to = [users[e] for e in employees if users.get(e) in enabled]
	without_user = [e for e in employees if users.get(e) not in enabled]

	if assign_to:
		args = {
			"assign_to": assign_to,
			"doctype": "Task",
			"name": task.name,
			"priority": {"Urgent": "High", "High": "High", "Low": "Low"}.get(task.priority, "Medium"),
			"description": _("ابدأ العمل على المهمة: {0} (موعد البدء {1})").format(
				task.subject, format_date(task.exp_start_date)
			),
		}
		if task.exp_end_date:
			# The ToDo's date: when the task is due.
			args["date"] = getdate(task.exp_end_date)
		_add(args, ignore_permissions=True)

	values = {ASSIGNED_FIELD: 1}
	if len(employees) == 1 and not task.get("custom_responsible_person"):
		values["custom_responsible_person"] = employees[0]
	task.db_set(values, update_modified=False)

	if without_user:
		task.add_comment(
			"Info",
			_("لم يُكلَّف بالمهمة لأنه بدون مستخدم مفعّل: {0}").format(", ".join(without_user)),
		)
	return True
