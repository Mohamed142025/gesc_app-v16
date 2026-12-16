# Copyright (c) 2026, mohamed sayed and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document


def parse_row_numbers(value):
	""""2, 3" -> [2, 3]: the rows a template row depends on."""
	return [int(n) for n in re.findall(r"\d+", value or "")]


class ProjectTaskTemplate(Document):
	def validate(self):
		for row in self.tasks:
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
