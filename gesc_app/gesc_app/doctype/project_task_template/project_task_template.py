# Copyright (c) 2026, mohamed sayed and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.model.naming import set_new_name
from frappe.utils import escape_html


def parse_row_numbers(value):
	""""2, 3" -> [2, 3]: the rows a template row depends on."""
	return [int(n) for n in re.findall(r"\d+", value or "")]


EMPLOYEE = "موظف"
TEAM = "فريق عمل"


def parse_employees(value):
	"""A team field, one "ID: name" a line -> the employee IDs."""
	ids = []
	for line in (value or "").splitlines():
		employee = line.split(":")[0].strip()
		if employee and employee not in ids:
			ids.append(employee)
	return ids


def row_assignees(row):
	"""The employees a template row's task is assigned to on its start date."""
	if row.default_role == EMPLOYEE:
		return [row.employee] if row.employee else []
	if row.default_role == TEAM:
		return parse_employees(row.team_employees)
	return []


class ProjectTaskTemplate(Document):
	def validate(self):
		validate_rows(self, "tasks")


def validate_rows(doc, fieldname):
	"""The rows of a template, or of a project's plan (the same rows, on the Project)."""
	for row in doc.get(fieldname):
		validate_assignees(row)
	validate_dependencies(doc, fieldname)


def validate_dependencies(doc, fieldname):
	"""«يعتمد على» is typed as row numbers, and kept as the rows themselves too
	(depends_on_row_ids): when rows are moved, the numbers follow the rows they meant.
	Numbers the user has just typed are read as the rows stand now."""
	rows = doc.get(fieldname)
	for row in rows:
		# A row added to a saved document is named only when it is written, after this:
		# named here, so a row depending on it can keep its name.
		if not row.name:
			set_new_name(row)
	before = None if doc.is_new() else doc.get_doc_before_save()
	old_rows = {row.name: row for row in before.get(fieldname)} if before else {}
	by_id = {row.name: row for row in rows}
	by_idx = {row.idx: row for row in rows}

	for row in rows:
		if re.sub(r"[\d\s,،]", "", row.depends_on_rows or ""):
			frappe.throw(_("سطر {0}: «يعتمد على» أرقام سطور فقط، مفصولة بفاصلة (مثال: 2,3).").format(row.idx))
		numbers = sorted(set(parse_row_numbers(row.depends_on_rows)))

		old = old_rows.get(row.name)
		if old and old.get("depends_on_row_ids") and numbers == parse_row_numbers(old.depends_on_rows):
			numbers = _follow_moved_rows(row, old, numbers, by_id, old_rows)

		for number in numbers:
			# Only earlier rows: the task it waits on is made first, and no loop is possible.
			if number < 1 or number >= row.idx:
				_throw_not_earlier(row, by_idx.get(number))
		row.depends_on_rows = ",".join(str(n) for n in numbers)
		row.depends_on_row_ids = "\n".join(by_idx[n].name for n in numbers)


def _follow_moved_rows(row, old, numbers, by_id, old_rows):
	ids = old.depends_on_row_ids.split()
	deleted = [i for i in ids if i not in by_id]
	if deleted:
		frappe.msgprint(
			_("سطر {0} «{1}»: أُلغي اعتماده على سطر محذوف: {2}").format(
				row.idx,
				escape_html(row.subject),
				"، ".join(escape_html(old_rows[i].subject) if i in old_rows else i for i in deleted),
			),
			indicator="orange",
			alert=True,
		)
	moved = sorted(by_id[i].idx for i in ids if i in by_id)
	if moved != numbers and not deleted:
		frappe.msgprint(
			_("سطر {0} «{1}»: تغيّر ترتيب السطور، فصار «يعتمد على» {2} بدل {3}.").format(
				row.idx, escape_html(row.subject), ",".join(map(str, moved)), ",".join(map(str, numbers))
			),
			indicator="blue",
			alert=True,
		)
	return moved


def _throw_not_earlier(row, other):
	if other and other.name != row.name:
		frappe.throw(
			_("سطر {0} «{1}» يعتمد على سطر {2} «{3}»، ويجب أن يأتي قبله في الترتيب.").format(
				row.idx, escape_html(row.subject), other.idx, escape_html(other.subject)
			)
		)
	if row.idx == 1:
		frappe.throw(_("السطر الأول لا يعتمد على سطر آخر."))
	frappe.throw(_("سطر {0}: يعتمد فقط على سطر قبله (من 1 إلى {1}).").format(row.idx, row.idx - 1))


def validate_assignees(row):
	if row.default_role != EMPLOYEE:
		row.employee = row.employee_name = None
	elif not row.employee:
		frappe.throw(_("سطر {0}: اختر الموظف.").format(row.idx))
	if row.default_role != TEAM:
		row.team_employees = None
		return

	ids = parse_employees(row.team_employees)
	if not ids:
		frappe.throw(_("سطر {0}: اختر موظفي فريق العمل.").format(row.idx))
	names = dict(
		frappe.get_all("Employee", filters={"name": ["in", ids]}, fields=["name", "employee_name"], as_list=True)
	)
	missing = [e for e in ids if e not in names]
	if missing:
		frappe.throw(_("سطر {0}: موظف غير موجود: {1}").format(row.idx, ", ".join(missing)))
	row.team_employees = "\n".join(f"{e}: {names[e]}" for e in ids)
