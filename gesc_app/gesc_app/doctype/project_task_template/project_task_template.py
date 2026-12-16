# Copyright (c) 2026, mohamed sayed and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document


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
		for row in self.tasks:
			self.validate_assignees(row)
			if re.sub(r"[\d\s,،]", "", row.depends_on_rows or ""):
				frappe.throw(
					_("سطر {0}: «يعتمد على» أرقام سطور فقط، مفصولة بفاصلة (مثال: 2,3).").format(row.idx)
				)
			numbers = sorted(set(parse_row_numbers(row.depends_on_rows)))
			for number in numbers:
				# Only earlier rows: the task it waits on is made first, and no loop is possible.
				if number < 1 or number >= row.idx:
					frappe.throw(
						_("سطر {0}: يعتمد فقط على سطر قبله (من 1 إلى {1}).").format(row.idx, row.idx - 1)
						if row.idx > 1
						else _("السطر الأول لا يعتمد على سطر آخر.")
					)
			row.depends_on_rows = ",".join(str(n) for n in numbers)

	def validate_assignees(self, row):
		if row.default_role != EMPLOYEE:
			row.employee = row.employee_name = None
		if row.default_role != TEAM:
			row.team_employees = None
			return

		ids = parse_employees(row.team_employees)
		if not ids:
			frappe.throw(_("سطر {0}: اختر موظفي فريق العمل.").format(row.idx))
		names = dict(frappe.get_all("Employee", filters={"name": ["in", ids]}, fields=["name", "employee_name"], as_list=True))
		missing = [e for e in ids if e not in names]
		if missing:
			frappe.throw(_("سطر {0}: موظف غير موجود: {1}").format(row.idx, ", ".join(missing)))
		row.team_employees = "\n".join(f"{e}: {names[e]}" for e in ids)
