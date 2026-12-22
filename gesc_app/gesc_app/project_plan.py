"""«خطة المشروع»: a project's own copy of its Project Task Template's rows.

Picking a template puts its rows in the project's plan, where they can be changed for this
project only; the template itself is left as it is. The project's tasks are made from the
plan (project_utils.generate_tasks_from_template), and a row the plan gains later becomes a
task when the project is saved.

Picking a second template adds only the rows whose title the plan lacks, as the tasks
always did. Its «يعتمد على» numbers are read as its own rows and turned into the plan's."""

import json

import frappe
from frappe import _

from gesc_app.gesc_app.doctype.project_task_template.project_task_template import (
	parse_row_numbers,
	validate_rows,
)

PLAN = "custom_project_plan"

# What a template row gives its plan row.
COPIED = (
	"subject",
	"is_milestone",
	"priority",
	"task_type",
	"sequential",
	"start_after_days",
	"duration_days",
	"default_role",
	"employee",
	"employee_name",
	"team_employees",
	"description",
	"is_group",
	"sub_tasks_text",
)


def validate(doc, method=None):
	# The form fills the plan as soon as the template is picked, and rows taken off there
	# stay off; a project saved without the form (from code or an import) is filled here.
	if (
		doc.custom_task_template
		and not doc.get(PLAN)
		and (doc.is_new() or doc.has_value_changed("custom_task_template"))
	):
		for row in template_plan_rows(doc.custom_task_template, []):
			doc.append(PLAN, row)
	validate_rows(doc, PLAN)


@frappe.whitelist()
def get_template_plan_rows(template, current_rows=None):
	"""The rows picking template adds to a plan that has current_rows ([{idx, subject}])."""
	if not (frappe.has_permission("Project", "write") or frappe.has_permission("Project", "create")):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	rows = json.loads(current_rows) if isinstance(current_rows, str) else current_rows or []
	return template_plan_rows(template, [frappe._dict(row) for row in rows])


def template_plan_rows(template, current):
	"""Rows of template whose title is not in the plan yet, numbered after its rows."""
	plan_rows = {(row.subject or "").strip(): row.idx for row in current if (row.subject or "").strip()}
	next_idx = max((row.idx or 0 for row in current), default=0) + 1
	# The template's row number -> the plan's.
	numbers = {}
	added = []

	for row in frappe.get_doc("Project Task Template", template).tasks:
		subject = (row.subject or "").strip()
		if not subject:
			continue
		if subject in plan_rows:
			numbers[row.idx] = plan_rows[subject]
			continue

		new_row = {field: row.get(field) for field in COPIED}
		new_row["subject"] = subject
		new_row["depends_on_rows"] = ",".join(
			str(numbers[n]) for n in parse_row_numbers(row.depends_on_rows) if n in numbers
		)
		numbers[row.idx] = plan_rows[subject] = next_idx
		next_idx += 1
		added.append(new_row)

	return added


def plan_changed(doc):
	"""Whether the save changed the plan (or made the project with one)."""
	before = doc.get_doc_before_save()
	if not before:
		return bool(doc.get(PLAN))
	return _plan_key(doc) != _plan_key(before)


def row_changed(doc, row):
	"""Whether the save added or changed this plan row."""
	before = doc.get_doc_before_save()
	old = next((r for r in before.get(PLAN) if r.name == row.name), None) if before else None
	return not old or _row_key(old) != _row_key(row)


def _plan_key(doc):
	return [(row.name, *_row_key(row)) for row in doc.get(PLAN)]


def _row_key(row):
	return (row.idx, row.depends_on_rows, *(row.get(f) for f in COPIED))
