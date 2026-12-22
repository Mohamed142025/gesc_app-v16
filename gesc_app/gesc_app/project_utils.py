import frappe
from frappe import _
from frappe.utils import add_days, escape_html, today

from gesc_app.gesc_app.doctype.project_task_template.project_task_template import (
	parse_row_numbers,
	row_assignees,
)
from gesc_app.gesc_app.project_plan import PLAN, plan_changed, row_changed
from gesc_app.gesc_app.task_dependency import CLOSED, NOT_STARTED, WORKFLOW_OPEN
from gesc_app.gesc_app.task_start_assignment import ASSIGNEES_FIELD, assign_if_due

DEFAULT_TASK_TYPE = "مهمة داخلية"


def generate_tasks_from_template(doc, method=None):
	"""Create the project's tasks from its «خطة المشروع» (project_plan), the rows its
	Project Task Template put there and the project's own changes to them.

	Each save that changes the plan makes the tasks its rows do not have yet: a row keeps
	its task's name (row.task), and a task whose subject (and parent) is already on the
	project is taken as the row's, not made twice. A row whose task was deleted is not
	made again, and a row the save did not change leaves its task as it is. A group row's sub-tasks become its children (parent_task), with the
	group's dates."""
	if not doc.get(PLAN) or not plan_changed(doc):
		return

	# Tasks already on the project, before this run: (parent_task, subject) -> task.
	existing = {}
	by_name = {}
	for task in frappe.get_all(
		"Task",
		filters={"project": doc.name},
		fields=["name", "subject", "parent_task", "is_group", "exp_end_date", "status", "workflow_state"],
		order_by="creation asc",
	):
		existing.setdefault(((task.parent_task or ""), (task.subject or "").strip()), task)
		by_name[task.name] = task

	# Task's type is required on the site: a row without one is an internal task.
	default_type = DEFAULT_TASK_TYPE if frappe.db.exists("Task Type", DEFAULT_TASK_TYPE) else None

	project_start = doc.expected_start_date or today()
	previous_task_end = project_start
	created = 0
	# Plan row number -> its task, for the «يعتمد على» column.
	row_tasks = {}
	# New tasks with people to assign on their start date.
	to_assign = []
	# What the plan asked for and the project's own tasks did not allow.
	notes = []

	for row in doc.get(PLAN):
		subject = (row.subject or "").strip()
		if not subject:
			continue
		if row.task and row.task not in by_name:
			# Its task was deleted, or moved to another project: not made again.
			continue

		if row.sequential:
			start_date = add_days(previous_task_end, row.start_after_days or 0)
		else:
			start_date = add_days(project_start, row.start_after_days or 0)

		end_date = add_days(start_date, max(row.duration_days or 1, 1) - 1)

		task_type = row.task_type or default_type
		depends_on = [row_tasks[n] for n in parse_row_numbers(row.depends_on_rows) if n in row_tasks]
		assignees = _assignees_text(row_assignees(row))

		task = by_name.get(row.task) or existing.get(("", subject))
		if task and row.task == task.name and not row_changed(doc, row):
			# A row the save left as it was: its task is not touched (a sub-task or a
			# dependency taken off the task since stays off).
			row_tasks[row.idx] = task.name
			previous_task_end = task.exp_end_date or end_date
			continue
		if task:
			# The next sequential task follows the task as it stands now.
			end_date = task.exp_end_date or end_date
			if row.is_group and row.sub_tasks_text and not task.is_group:
				_make_group(task, notes)
			parent_name = task.name if task.is_group else None
			row_tasks[row.idx] = task.name
			_link_row(row, task.name)
			_add_dependencies(task.name, depends_on, notes)
		else:
			description = row.description or ""
			if row.default_role in ROLE_NOTES:
				role_note = _("Suggested responsible role: {0}").format(row.default_role)
				description = f"{description}\n\n{role_note}" if description else role_note

			new_task = frappe.get_doc(
				{
					"doctype": "Task",
					"project": doc.name,
					"subject": subject,
					"description": description,
					"priority": row.priority or "Medium",
					"is_milestone": row.is_milestone,
					"is_group": row.is_group,
					"type": task_type,
					"exp_start_date": start_date,
					"exp_end_date": end_date,
					"status": "Open",
					"depends_on": [{"task": name} for name in depends_on],
					ASSIGNEES_FIELD: assignees,
				}
			)
			new_task.insert(ignore_permissions=True)
			created += 1
			if assignees:
				to_assign.append(new_task.name)
			parent_name = new_task.name if row.is_group else None
			row_tasks[row.idx] = new_task.name
			_link_row(row, new_task.name)

		previous_task_end = end_date

		if parent_name and row.sub_tasks_text:
			parent_dates = frappe.db.get_value(
				"Task", parent_name, ["exp_start_date", "exp_end_date"], as_dict=True
			)
			for sub_subject in row.sub_tasks_text.splitlines():
				sub_subject = sub_subject.strip()
				if not sub_subject:
					continue

				if (parent_name, sub_subject) in existing:
					continue

				# ERPNext adds the child to the parent's depends_on itself (populate_depends_on).
				sub_task = frappe.get_doc(
					{
						"doctype": "Task",
						"project": doc.name,
						"parent_task": parent_name,
						"subject": sub_subject,
						"priority": row.priority or "Medium",
						"type": task_type,
						"exp_start_date": parent_dates.exp_start_date,
						"exp_end_date": parent_dates.exp_end_date,
						"status": "Open",
						# The group's people do its sub-tasks too.
						ASSIGNEES_FIELD: assignees,
					}
				).insert(ignore_permissions=True)
				created += 1
				if assignees:
					to_assign.append(sub_task.name)

	# A task that starts today (or already should have) is assigned at once; the rest by
	# the daily job on their start date.
	for name in to_assign:
		assign_if_due(frappe.get_doc("Task", name))

	if created:
		frappe.msgprint(
			_("اتعمل {0} تاسك من خطة المشروع.").format(created),
			alert=True,
			indicator="green",
		)
	if notes:
		frappe.msgprint(notes, title=_("ملاحظات على تطبيق النموذج"), as_list=True, indicator="orange")


def _link_row(row, task_name):
	"""The plan row keeps its task, on the form too (the saved project is sent back)."""
	if row.task != task_name:
		row.task = task_name
		row.db_set("task", task_name, update_modified=False)


ROLE_NOTES = ("مدير الحساب", "مهندس الموقع", "مهندس مكتب فني")


def _assignees_text(employees):
	"""The employees as the task keeps them: one "ID: name" a line."""
	if not employees:
		return None
	names = dict(
		frappe.get_all("Employee", filters={"name": ["in", employees]}, fields=["name", "employee_name"], as_list=True)
	)
	return "\n".join(f"{e}: {names.get(e) or ''}" for e in employees)


def _make_group(task, notes):
	"""A task already on the project that the template has as a group: it becomes one, to
	take the sub-tasks, unless work on it has started."""
	if task.status not in NOT_STARTED or (task.workflow_state or WORKFLOW_OPEN) != WORKFLOW_OPEN:
		notes.append(
			_("لم تُنشأ التاسكات الفرعية تحت «{0}»: المهمة موجودة كمهمة عادية وبدأ العمل عليها.").format(
				escape_html(task.subject)
			)
		)
		return
	frappe.db.set_value("Task", task.name, "is_group", 1)
	task.is_group = 1


def _waits_on(task_name, other):
	"""Whether task_name waits on other, directly or through the tasks it depends on."""
	seen, todo = set(), [task_name]
	while todo:
		found = set(
			frappe.get_all(
				"Task Depends On", filters={"parent": ["in", todo], "parenttype": "Task"}, pluck="task"
			)
		)
		if other in found:
			return True
		seen.update(todo)
		todo = [name for name in found if name and name not in seen]
	return False


def _add_dependencies(task_name, depends_on, notes):
	"""A task already on the project still gets the template's «يعتمد على» it lacks, but
	not one that would make two tasks wait on each other."""
	if not depends_on:
		return
	task = frappe.get_doc("Task", task_name)
	if task.status in CLOSED:
		return
	have = {row.task for row in task.depends_on}
	missing = []
	for name in depends_on:
		if name in have or name == task.name:
			continue
		if _waits_on(name, task.name):
			notes.append(
				_("لم تُضف اعتمادية «{0}» على «{1}»: الثانية تعتمد على الأولى في المشروع أصلاً.").format(
					escape_html(task.subject), escape_html(frappe.db.get_value("Task", name, "subject"))
				)
			)
			continue
		missing.append(name)
	if not missing:
		return
	for name in missing:
		task.append("depends_on", {"task": name})
	task.save(ignore_permissions=True)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def get_project_sales_order_items(doctype, txt, searchfield, start, page_len, filters):
	"""Restrict the Item link on Project Item to items actually sold on the
	project's linked Sales Order, so a البند always traces back to a real
	contracted service instead of the full Item master."""

	project = filters.get("project") if filters else None
	sales_order = project and frappe.db.get_value("Project", project, "sales_order")

	if not sales_order:
		# البند must trace back to a real contracted item, so show nothing
		# until the project has a Sales Order linked.
		return []

	return frappe.db.sql(
		"""
		select soi.item_code, soi.item_name
		from `tabSales Order Item` soi
		where soi.parent = %(sales_order)s
			and (soi.item_code like %(txt)s or soi.item_name like %(txt)s)
		limit %(page_len)s offset %(start)s
		""",
		{"sales_order": sales_order, "txt": f"%{txt}%", "page_len": page_len, "start": start},
	)


def create_project_items(doc, method=None):
	"""A project made from a contract gets its بنود (item and description) at once, as
	soon as its Sales Order is set."""
	if doc.sales_order and doc.has_value_changed("sales_order"):
		from gesc_app.gesc_app.progress_utils import sync_project_items

		sync_project_items(doc.name)
