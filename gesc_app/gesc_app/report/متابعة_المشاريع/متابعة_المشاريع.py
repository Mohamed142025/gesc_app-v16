# Copyright (c) 2026, mohamed sayed and contributors
# For license information, please see license.txt

"""متابعة المشاريع: what each employee has on hand and how they are doing.

One row per employee (or user with assignments and no employee):

- Projects: those they are on the team of, by status.
- Tasks assigned to them (an assignment not withdrawn): by default only the tasks still
  open; "include closed" adds the completed and cancelled ones. Overdue: an open task past
  its due date (the task's expected end, else its required-by date, else a due date chosen
  on the assignment); a task with none is never overdue. On time: of the tasks they completed, those completed by the due date. Days to
  complete: from the assignment to the completion.
- Quotations assigned to them (approvals): by default only the quotations still open
  (not ordered, lost, expired or cancelled). Awaiting action: the assignment is still
  open and so is the quotation. Response: hours from the assignment to its being done.
- Quotations they prepared (made) in the period and how many became Sales
  Orders: the conversion rate is of those submitted.
- Workload: open tasks and quotations awaiting their action.

The dates choose the assignments made in the period and the quotations prepared in it.
Each count opens its list (get_details).
"""

import frappe
from frappe import _
from frappe.utils import cint, date_diff, flt, get_datetime, getdate, nowdate, time_diff_in_hours

PROJECT_STATUSES = (("Open", "مفتوح"), ("Completed", "مكتمل"), ("Cancelled", "ملغي"))
TASK_CLOSED = ("Completed", "Cancelled")
QUOTATION_CLOSED = ("Ordered", "Lost", "Expired", "Cancelled")
QUOTATION_WON = ("Ordered", "Partially Ordered")
REPORT = "متابعة المشاريع"

# Columns whose count opens a list, and what it lists.
DETAIL_COLUMNS = (
	"tasks_assigned",
	"tasks_open",
	"tasks_overdue",
	"tasks_completed",
	"quotations_assigned",
	"quotations_pending",
	"quotations_prepared",
	"quotations_won",
)


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if filters.from_date and filters.to_date and getdate(filters.from_date) > getdate(filters.to_date):
		frappe.throw(_("تاريخ البداية بعد تاريخ النهاية."))
	data = get_data(filters)
	return get_columns(filters), data, None, get_chart(data), get_summary(data)


# Columns ----------------------------------------------------------------------------------


def get_columns(filters):
	def col(fieldname, label, fieldtype="Int", width=110, **extra):
		return {"fieldname": fieldname, "label": _(label), "fieldtype": fieldtype, "width": width, **extra}

	columns = [
		col("employee_name", "الاسم", "Data", 200),
		col("employee", "الموظف", "Link", 120, options="Employee"),
		col("designation", "الوظيفة", "Link", 150, options="Designation"),
		col("department", "القسم", "Link", 170, options="Department"),
		col("workload", "عبء العمل الحالي", width=120),
		col("total", "المشاريع"),
	]
	columns += [col(status.lower(), f"مشاريع {label}") for status, label in PROJECT_STATUSES]
	columns += [
		col("tasks_assigned", "المهام المعيّنة" + (" (الكل)" if filters.include_closed else " (المفتوحة)"), width=130),
		col("tasks_open", "مهام قيد التنفيذ", width=120),
		col("tasks_overdue", "مهام متأخرة"),
		col("tasks_completed", "مهام مكتملة"),
		col("tasks_on_time", "الإنجاز في الموعد", "Percent", 120),
		col("tasks_days", "متوسط أيام الإنجاز", "Float", 120, precision=1),
		col(
			"quotations_assigned",
			"عروض الأسعار المعيّنة" + (" (الكل)" if filters.include_closed else " (المفتوحة)"),
			width=150,
		),
		col("quotations_pending", "عروض بانتظار إجراء", width=130),
		col("quotations_response", "متوسط الاستجابة (ساعة)", "Float", 140, precision=1),
		col("quotations_prepared", "عروض أعدّها", width=110),
		col("quotations_won", "تحوّلت لأوامر بيع", width=120),
		col("quotations_conversion", "نسبة التحويل", "Percent", 110),
		{"fieldname": "user", "label": _("المستخدم"), "fieldtype": "Data", "hidden": 1},
	]
	return columns


# Data -------------------------------------------------------------------------------------


def get_data(filters):
	employees = frappe.get_all(
		"Employee",
		fields=["name", "employee_name", "user_id", "designation", "department"],
	)
	by_user = {e.user_id: e for e in employees if e.user_id}
	by_employee = {e.name: e for e in employees}
	rows = {}

	def row_for(user=None, employee=None):
		emp = by_employee.get(employee) if employee else by_user.get(user)
		key = emp.name if emp else user
		if key not in rows:
			rows[key] = frappe._dict(
				employee=emp.name if emp else None,
				employee_name=(emp.employee_name if emp else None) or frappe.utils.get_fullname(user),
				designation=emp.designation if emp else None,
				department=emp.department if emp else None,
				user=(emp.user_id if emp else None) or user,
				total=0,
				**{status.lower(): 0 for status, _label in PROJECT_STATUSES},
			)
		return rows[key]

	for project_row in get_project_counts():
		if project_row.employee:
			row = row_for(employee=project_row.employee)
			row.update({k: project_row[k] for k in ("total", "open", "completed", "cancelled")})

	tasks = get_tasks(filters)
	quotations = get_assigned_quotations(filters)
	prepared = get_prepared_quotations(filters)
	for user in set(tasks) | set(quotations) | set(prepared):
		row = row_for(user=user)
		row.update(task_figures(tasks.get(user, []), filters))
		row.update(quotation_figures(quotations.get(user, []), filters))
		row.update(prepared_figures(prepared.get(user, [])))

	departments = get_departments(filters.department) if filters.department else None
	data = []
	for row in rows.values():
		if filters.employee and row.employee != filters.employee:
			continue
		if filters.designation and row.designation != filters.designation:
			continue
		if departments and row.department not in departments:
			continue
		row.workload = cint(row.tasks_open) + cint(row.quotations_pending)
		data.append(row)
	data.sort(key=lambda r: (-cint(r.workload), -cint(r.total), r.employee_name or ""))
	return data


def get_departments(department):
	"""The department and those under it."""
	lft, rgt = frappe.db.get_value("Department", department, ["lft", "rgt"]) or (0, 0)
	return set(
		frappe.get_all("Department", filters={"lft": (">=", lft), "rgt": ("<=", rgt)}, pluck="name")
	) or {department}


def get_project_counts():
	counts = ", ".join(
		f"count(distinct case when project.status = '{status}' then project.name end) as {status.lower()}"
		for status, _label in PROJECT_STATUSES
	)
	return frappe.db.sql(
		f"""
		select member.employee, count(distinct project.name) as total, {counts}
		from `tabProject Team Member` member
		inner join `tabProject` project on project.name = member.parent
		where member.parenttype = 'Project' and member.parentfield = 'custom_team_members'
		group by member.employee
		""",
		as_dict=True,
	)


def get_assignments(doctype, filters, user=None):
	"""{(user, document): the assignment}: its first date, whether it is still open, when it
	was done, its due date, and the hours each done assignment took."""
	conditions = ["reference_type = %(doctype)s", "status != 'Cancelled'", "ifnull(allocated_to, '') != ''"]
	values = {"doctype": doctype}
	if filters.from_date:
		conditions.append("date(creation) >= %(from_date)s")
		values["from_date"] = filters.from_date
	if filters.to_date:
		conditions.append("date(creation) <= %(to_date)s")
		values["to_date"] = filters.to_date
	if user:
		conditions.append("allocated_to = %(user)s")
		values["user"] = user
	todos = frappe.db.sql(
		f"""select allocated_to, reference_name, status, creation, modified, date
		from `tabToDo` where {" and ".join(conditions)} order by creation""",
		values,
		as_dict=True,
	)
	assignments = {}
	for todo in todos:
		a = assignments.setdefault(
			(todo.allocated_to, todo.reference_name),
			frappe._dict(assigned_on=todo.creation, pending=False, done_on=None, due=None, hours=[]),
		)
		if todo.status == "Open":
			a.pending = True
		else:
			a.done_on = max(filter(None, (a.done_on, todo.modified)))
			a.hours.append(time_diff_in_hours(todo.modified, todo.creation))
		# The assignment's date is its day unless a later one was chosen: only that is a due date.
		if todo.date and getdate(todo.date) > getdate(todo.creation):
			a.due = getdate(todo.date)
	return assignments


def get_tasks(filters, user=None):
	"""{user: [task with its assignment]}."""
	assignments = get_assignments("Task", filters, user)
	if not assignments:
		return {}
	names = list({name for _user, name in assignments})
	tasks = {
		t.name: t
		for t in frappe.get_all(
			"Task",
			filters={"name": ("in", names), "status": ("!=", "Template")},
			fields=[
				"name", "subject", "status", "workflow_state", "project", "custom_project_title",
				"exp_end_date", "custom_required_by_date", "completed_on", "progress", "priority",
			],
		)
	}
	today = getdate(nowdate())
	result = {}
	for (assignee, name), a in assignments.items():
		task = tasks.get(name)
		if not task:
			continue
		task = frappe._dict(task, assignment=a)
		due = task.exp_end_date or task.custom_required_by_date or a.due
		task.due = getdate(due) if due else None
		task.is_open = task.status not in TASK_CLOSED
		task.overdue = bool(task.is_open and task.due and getdate(task.due) < today)
		if task.status == "Completed":
			done = task.completed_on or (a.done_on and getdate(a.done_on))
			task.done = done
			task.on_time = bool(done and task.due and getdate(done) <= getdate(task.due)) if task.due else None
			task.days = date_diff(done, getdate(a.assigned_on)) if done else None
		result.setdefault(assignee, []).append(task)
	return result


def task_figures(tasks, filters):
	shown = [t for t in tasks if filters.include_closed or t.is_open]
	completed = [t for t in tasks if t.status == "Completed"]
	timed = [t for t in completed if t.on_time is not None]
	days = [t.days for t in completed if t.days is not None and t.days >= 0]
	return {
		"tasks_assigned": len(shown),
		"tasks_open": sum(1 for t in tasks if t.is_open),
		"tasks_overdue": sum(1 for t in tasks if t.overdue),
		"tasks_completed": len(completed),
		"tasks_on_time": flt(100 * sum(1 for t in timed if t.on_time) / len(timed), 1) if timed else None,
		"tasks_days": flt(sum(days) / len(days), 1) if days else None,
	}


def get_assigned_quotations(filters, user=None):
	"""{user: [quotation with its assignment]}."""
	assignments = get_assignments("Quotation", filters, user)
	if not assignments:
		return {}
	quotations = get_quotation_rows({"name": ("in", list({name for _user, name in assignments}))})
	result = {}
	for (assignee, name), a in assignments.items():
		quotation = quotations.get(name)
		if quotation:
			result.setdefault(assignee, []).append(frappe._dict(quotation, assignment=a))
	return result


def get_quotation_rows(conditions):
	rows = frappe.get_all(
		"Quotation",
		filters=conditions,
		fields=[
			"name", "party_name", "customer_name", "status", "docstatus", "transaction_date",
			"custom_approval_status", "owner",
		],
	)
	for q in rows:
		q.is_open = q.docstatus < 2 and q.status not in QUOTATION_CLOSED
		q.won = q.status in QUOTATION_WON
	return {q.name: q for q in rows}


def quotation_figures(quotations, filters):
	hours = [h for q in quotations for h in q.assignment.hours if h >= 0]
	return {
		"quotations_assigned": sum(1 for q in quotations if filters.include_closed or q.is_open),
		"quotations_pending": sum(1 for q in quotations if q.assignment.pending and q.is_open),
		"quotations_response": flt(sum(hours) / len(hours), 1) if hours else None,
	}


def get_prepared_quotations(filters, user=None):
	"""{user: [quotations they made in the period]}."""
	conditions = {"docstatus": ("<", 2)}
	if filters.from_date and filters.to_date:
		conditions["transaction_date"] = ("between", [filters.from_date, filters.to_date])
	elif filters.from_date:
		conditions["transaction_date"] = (">=", filters.from_date)
	elif filters.to_date:
		conditions["transaction_date"] = ("<=", filters.to_date)
	if user:
		conditions["owner"] = user
	result = {}
	for q in get_quotation_rows(conditions).values():
		result.setdefault(q.owner, []).append(q)
	return result


def prepared_figures(quotations):
	submitted = [q for q in quotations if q.docstatus == 1]
	won = sum(1 for q in quotations if q.won)
	return {
		"quotations_prepared": len(quotations),
		"quotations_won": won,
		"quotations_conversion": flt(100 * won / len(submitted), 1) if submitted else None,
	}


# Chart and summary ------------------------------------------------------------------------


def get_chart(data):
	busy = [r for r in data if cint(r.workload) or cint(r.tasks_overdue)][:15]
	if not busy:
		return None
	return {
		"data": {
			"labels": [r.employee_name for r in busy],
			"datasets": [
				{"name": _("مهام قيد التنفيذ"), "values": [cint(r.tasks_open) - cint(r.tasks_overdue) for r in busy]},
				{"name": _("مهام متأخرة"), "values": [cint(r.tasks_overdue) for r in busy]},
				{"name": _("عروض بانتظار إجراء"), "values": [cint(r.quotations_pending) for r in busy]},
			],
		},
		"type": "bar",
		"barOptions": {"stacked": 1},
		"colors": ["#5e64ff", "#ff5858", "#ffa00a"],
		"height": 260,
	}


def get_summary(data):
	open_tasks = sum(cint(r.tasks_open) for r in data)
	overdue = sum(cint(r.tasks_overdue) for r in data)
	completed = sum(cint(r.tasks_completed) for r in data)
	on_time_weighted = [
		(flt(r.tasks_on_time), cint(r.tasks_completed)) for r in data if r.tasks_on_time is not None
	]
	weight = sum(w for _p, w in on_time_weighted)
	on_time = flt(sum(p * w for p, w in on_time_weighted) / weight, 1) if weight else None
	pending = sum(cint(r.quotations_pending) for r in data)
	prepared = sum(cint(r.quotations_prepared) for r in data)
	won = sum(cint(r.quotations_won) for r in data)
	return [
		{"label": _("مهام قيد التنفيذ"), "value": open_tasks, "datatype": "Int", "indicator": "Blue"},
		{"label": _("مهام متأخرة"), "value": overdue, "datatype": "Int", "indicator": "Red" if overdue else "Green"},
		{"label": _("مهام مكتملة"), "value": completed, "datatype": "Int", "indicator": "Green"},
		{
			"label": _("الإنجاز في الموعد"),
			"value": f"{on_time}%" if on_time is not None else "—",
			"datatype": "Data",
			"indicator": "Green" if (on_time or 0) >= 80 else "Orange",
		},
		{"label": _("عروض بانتظار إجراء"), "value": pending, "datatype": "Int", "indicator": "Orange" if pending else "Green"},
		{"label": _("عروض أُعدّت"), "value": prepared, "datatype": "Int", "indicator": "Blue"},
		{"label": _("تحوّلت لأوامر بيع"), "value": won, "datatype": "Int", "indicator": "Green"},
	]


# The lists behind the counts --------------------------------------------------------------


@frappe.whitelist()
def get_details(user, column, filters=None):
	"""The documents behind one count of one row."""
	if not frappe.get_doc("Report", REPORT).is_permitted():
		frappe.throw(_("ليس لديك صلاحية على هذا التقرير."), frappe.PermissionError)
	if column not in DETAIL_COLUMNS:
		frappe.throw(_("عمود غير معروف."))
	filters = frappe._dict(frappe.parse_json(filters) if filters else {})

	if column.startswith("tasks_"):
		tasks = get_tasks(filters, user).get(user, [])
		keep = {
			"tasks_assigned": lambda t: filters.include_closed or t.is_open,
			"tasks_open": lambda t: t.is_open,
			"tasks_overdue": lambda t: t.overdue,
			"tasks_completed": lambda t: t.status == "Completed",
		}[column]
		rows = [
			{
				"doctype": "Task",
				"name": t.name,
				"title": t.subject,
				"project": t.custom_project_title or t.project,
				"status": t.workflow_state or t.status,
				"assigned_on": getdate(t.assignment.assigned_on),
				"due": t.due,
				"done": t.get("done"),
				"overdue": t.overdue,
				"late": t.get("on_time") is False,
				"progress": t.progress,
			}
			for t in tasks
			if keep(t)
		]
		rows.sort(key=lambda r: (not r["overdue"], r["due"] or getdate("2999-12-31")))
		return {"kind": "task", "rows": rows}

	if column in ("quotations_prepared", "quotations_won"):
		quotations = get_prepared_quotations(filters, user).get(user, [])
		if column == "quotations_won":
			quotations = [q for q in quotations if q.won]
	else:
		quotations = get_assigned_quotations(filters, user).get(user, [])
		if column == "quotations_pending":
			quotations = [q for q in quotations if q.assignment.pending and q.is_open]
		elif not filters.include_closed:
			quotations = [q for q in quotations if q.is_open]
	rows = [
		{
			"doctype": "Quotation",
			"name": q.name,
			"title": q.customer_name or q.party_name,
			"status": q.status,
			"approval": q.custom_approval_status,
			"date": q.transaction_date,
			"assigned_on": getdate(q.assignment.assigned_on) if q.get("assignment") else None,
			"pending": bool(q.get("assignment") and q.assignment.pending and q.is_open),
		}
		for q in quotations
	]
	rows.sort(key=lambda r: str(r["date"] or ""), reverse=True)
	rows.sort(key=lambda r: not r["pending"])
	return {"kind": "quotation", "rows": rows}
