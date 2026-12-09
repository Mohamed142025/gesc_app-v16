"""Absent for the working days HRMS's auto attendance leaves unmarked.

HRMS marks an Absent only for the shift one day before a shift type's last sync, and
only while the assignment is still Active. With rotating assignments (Early Sun-Wed,
TH on Thursday, SA on Saturday) the single-day shifts and the last day of each block are
never reached, and late-entered schedules turn Inactive before they are processed.

This goes over every submitted assignment (Active or not) and marks Absent on a day
that has none of: attendance, a check-in in the shift's window, a leave, an attendance
request, a permission, a holiday, or a submitted salary slip. It waits two days, as
HRMS does, for late check-ins and manual records.

Off unless the site config has "gesc_mark_missing_absent": 1.
"""

import frappe
from frappe import _
from frappe.utils import add_days, cint, get_datetime, getdate, today
from datetime import datetime, timedelta

LOOKBACK_DAYS = 35
WAIT_DAYS = 2


def daily():
	if cint(frappe.conf.get("gesc_mark_missing_absent")):
		run()


def run(dry_run=False, from_date=None, to_date=None):
	"""Marks (or with dry_run, lists) the missing absents; returns [(employee, date, shift)]."""
	end = getdate(to_date or add_days(today(), -WAIT_DAYS))
	start = getdate(from_date or add_days(end, -LOOKBACK_DAYS))
	shift_types = {
		s.name: s
		for s in frappe.get_all(
			"Shift Type",
			filters={"enable_auto_attendance": 1},
			fields=["name", "start_time", "end_time", "holiday_list", "process_attendance_after",
				"mark_auto_attendance_on_holidays", "begin_check_in_before_shift_start_time",
				"allow_check_out_after_shift_end_time"],
		)
	}
	if not shift_types:
		return []

	assignments = frappe.db.sql(
		"""select sa.employee, sa.shift_type, sa.start_date, sa.end_date, sa.status,
			e.date_of_joining, e.relieving_date, e.holiday_list
		from `tabShift Assignment` sa join `tabEmployee` e on e.name = sa.employee
		where sa.docstatus = 1 and e.status = 'Active' and sa.shift_type in %(types)s
			and sa.start_date <= %(end)s and ifnull(sa.end_date, %(end)s) >= %(start)s
		order by sa.employee, sa.status = 'Active' desc, sa.creation desc""",
		{"types": tuple(shift_types), "start": start, "end": end},
		as_dict=True,
	)

	days = {}  # (employee, date) -> (assignment, shift type); the first (Active, newest) wins
	for a in assignments:
		st = shift_types[a.shift_type]
		first = max(start, getdate(a.start_date), getdate(st.process_attendance_after or start),
			getdate(a.date_of_joining or start))
		last = min(end, getdate(a.end_date or end), getdate(a.relieving_date or end))
		d = first
		while d <= last:
			days.setdefault((a.employee, d), (a, st))
			d = add_days(d, 1)

	marked = []
	for (employee, day), (a, st) in sorted(days.items(), key=lambda x: (x[0][1], x[0][0])):
		if not should_be_absent(employee, day, a, st):
			continue
		marked.append((employee, day, st.name))
		if not dry_run:
			mark_absent(employee, day, st.name)
	return marked


def should_be_absent(employee, day, assignment, shift_type):
	if not shift_type.mark_auto_attendance_on_holidays:
		holiday_list = shift_type.holiday_list or assignment.holiday_list or frappe.get_cached_value(
			"Company", frappe.db.get_value("Employee", employee, "company"), "default_holiday_list")
		if holiday_list and frappe.db.exists("Holiday", {"parent": holiday_list, "holiday_date": day}):
			return False
	if frappe.db.exists("Attendance", {"employee": employee, "attendance_date": day, "docstatus": ("<", 2)}):
		return False
	if frappe.db.sql(
		"""select 1 from `tabLeave Application` where employee = %s and docstatus < 2
		and status not in ('Rejected', 'Cancelled') and %s between from_date and to_date limit 1""",
		(employee, day),
	):
		return False
	if frappe.db.sql(
		"""select 1 from `tabAttendance Request` where employee = %s and docstatus < 2
		and %s between from_date and to_date limit 1""",
		(employee, day),
	):
		return False
	if frappe.db.exists("Permission Request", {"employee": employee, "permission_date": day,
			"docstatus": ("<", 2), "status": ("not in", ("Rejected", "Cancelled"))}):
		return False
	if frappe.db.sql(
		"""select 1 from `tabSalary Slip` where employee = %s and docstatus = 1
		and %s between start_date and end_date limit 1""",
		(employee, day),
	):
		return False
	window_start, window_end = shift_window(day, shift_type)
	if frappe.db.exists("Employee Checkin", {"employee": employee, "time": ("between", (window_start, window_end))}):
		return False
	return True


def shift_window(day, shift_type):
	start = datetime.combine(getdate(day), datetime.min.time()) + shift_type.start_time
	end = datetime.combine(getdate(day), datetime.min.time()) + shift_type.end_time
	if end <= start:
		end += timedelta(days=1)
	start -= timedelta(minutes=cint(shift_type.begin_check_in_before_shift_start_time))
	end += timedelta(minutes=cint(shift_type.allow_check_out_after_shift_end_time))
	return get_datetime(start), get_datetime(end)


def mark_absent(employee, day, shift):
	from hrms.hr.doctype.attendance.attendance import mark_attendance

	attendance = mark_attendance(employee, day, "Absent", shift)
	if attendance:
		frappe.get_doc({
			"doctype": "Comment",
			"comment_type": "Comment",
			"reference_doctype": "Attendance",
			"reference_name": attendance,
			"content": _("Employee was marked Absent due to missing Employee Checkins."),
		}).insert(ignore_permissions=True)
	return attendance
