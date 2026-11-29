// Copyright (c) 2026, mohamed sayed and contributors
// For license information, please see license.txt

const GESC_PF_REPORT = "متابعة المشاريع";
// Counts that open their list (the server's DETAIL_COLUMNS).
const GESC_PF_DETAILS = [
	"tasks_assigned",
	"tasks_open",
	"tasks_overdue",
	"tasks_completed",
	"quotations_assigned",
	"quotations_pending",
	"quotations_prepared",
	"quotations_won",
];
const GESC_PF_PROJECTS = { total: null, open: "Open", completed: "Completed", cancelled: "Cancelled" };

frappe.query_reports[GESC_PF_REPORT] = {
	filters: [
		{
			fieldname: "from_date",
			label: __("من تاريخ"),
			fieldtype: "Date",
			default: frappe.datetime.year_start(),
		},
		{ fieldname: "to_date", label: __("إلى تاريخ"), fieldtype: "Date", default: frappe.datetime.get_today() },
		{ fieldname: "department", label: __("القسم"), fieldtype: "Link", options: "Department" },
		{ fieldname: "employee", label: __("الاسم"), fieldtype: "Link", options: "Employee" },
		{ fieldname: "designation", label: __("الوظيفة"), fieldtype: "Link", options: "Designation" },
		{
			fieldname: "include_closed",
			label: __("إظهار المقفلة أيضاً"),
			fieldtype: "Check",
			default: 0,
			description: __("المهام المكتملة والملغاة وعروض الأسعار المقفلة مع المفتوحة"),
		},
	],

	formatter(value, row, column, data, default_formatter) {
		const formatted = default_formatter(value, row, column, data);
		if (!data || data.employee_name === undefined || (!data.user && !data.employee)) return formatted;
		const field = column.fieldname;

		if (GESC_PF_DETAILS.includes(field)) {
			if (!cint(value) || !data.user) return formatted;
			let style = "font-weight:600;";
			if (field === "tasks_overdue") style += "color:var(--red-600);";
			if (field === "quotations_pending") style += "color:var(--orange-600);";
			return `<a href="#" style="${style}" onclick="return gesc_pf_details(this)"
				data-user="${frappe.utils.escape_html(data.user)}" data-column="${field}"
				data-name="${frappe.utils.escape_html(data.employee_name || "")}"
				data-label="${frappe.utils.escape_html(column.name || column.label || "")}">${formatted}</a>`;
		}
		if (field in GESC_PF_PROJECTS && data.employee && cint(value)) {
			const route = { employee: data.employee };
			if (GESC_PF_PROJECTS[field]) route.status = GESC_PF_PROJECTS[field];
			return `<a href="/app/project?${new URLSearchParams(route)}">${formatted}</a>`;
		}
		if (field === "tasks_on_time" && value !== null && value !== undefined && value !== "") {
			const color = value >= 80 ? "green" : value >= 50 ? "orange" : "red";
			return `<span style="color:var(--${color}-600);font-weight:600;">${formatted}</span>`;
		}
		if (field === "workload" && cint(value)) {
			return `<span class="indicator-pill ${value > 10 ? "red" : value > 5 ? "orange" : "blue"}">${value}</span>`;
		}
		return formatted;
	},
};

// The documents behind a count, in a dialog.
window.gesc_pf_details = function (link) {
	const { user, column, name, label } = link.dataset;
	const filters = frappe.query_report.get_filter_values();
	frappe
		.call({
			method: "gesc_app.gesc_app.report.متابعة_المشاريع.متابعة_المشاريع.get_details",
			args: { user, column, filters },
			freeze: true,
		})
		.then(({ message }) => {
			const rows = (message && message.rows) || [];
			const d = new frappe.ui.Dialog({
				title: `${name} — ${label} (${rows.length})`,
				size: "extra-large",
				fields: [{ fieldtype: "HTML", fieldname: "list" }],
			});
			d.fields_dict.list.$wrapper.html(
				message.kind === "task" ? gesc_pf_task_table(rows) : gesc_pf_quotation_table(rows)
			);
			d.show();
		});
	return false;
};

function gesc_pf_table(headers, body) {
	if (!body.length) return `<div class="text-muted text-center p-4">${__("لا يوجد")}</div>`;
	return `<div style="max-height:65vh;overflow:auto;">
		<table class="table table-bordered table-hover table-sm" style="margin:0;">
			<thead style="position:sticky;top:0;background:var(--subtle-fg);">
				<tr>${headers.map((h) => `<th>${h}</th>`).join("")}</tr>
			</thead>
			<tbody>${body.join("")}</tbody>
		</table></div>`;
}

const gesc_pf_esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
const gesc_pf_date = (v) => (v ? frappe.datetime.str_to_user(v) : "");
const gesc_pf_link = (doctype, name) =>
	`<a href="/app/${frappe.router.slug(doctype)}/${encodeURIComponent(name)}" target="_blank">${gesc_pf_esc(name)}</a>`;

function gesc_pf_task_table(rows) {
	const body = rows.map((r) => {
		const state = r.overdue
			? `<span class="indicator-pill red">${__("متأخرة")}</span>`
			: r.late
			? `<span class="indicator-pill orange">${__("اكتملت متأخرة")}</span>`
			: "";
		return `<tr${r.overdue ? ' style="background:var(--bg-red);"' : ""}>
			<td>${gesc_pf_link("Task", r.name)}</td>
			<td>${gesc_pf_esc(r.title)}</td>
			<td>${gesc_pf_esc(r.project)}</td>
			<td>${gesc_pf_esc(__(r.status))}</td>
			<td>${gesc_pf_date(r.assigned_on)}</td>
			<td>${gesc_pf_date(r.due)}</td>
			<td>${gesc_pf_date(r.done)}</td>
			<td>${r.progress ? flt(r.progress, 0) + "%" : ""}</td>
			<td>${state}</td>
		</tr>`;
	});
	return gesc_pf_table(
		[__("المهمة"), __("الموضوع"), __("المشروع"), __("الحالة"), __("تاريخ التعيين"), __("الاستحقاق"), __("الإنجاز"), __("التقدم"), ""],
		body
	);
}

function gesc_pf_quotation_table(rows) {
	const body = rows.map(
		(r) => `<tr>
			<td>${gesc_pf_link("Quotation", r.name)}</td>
			<td>${gesc_pf_esc(r.title)}</td>
			<td>${gesc_pf_date(r.date)}</td>
			<td>${gesc_pf_esc(__(r.status))}</td>
			<td>${gesc_pf_esc(r.approval)}</td>
			<td>${gesc_pf_date(r.assigned_on)}</td>
			<td>${r.pending ? `<span class="indicator-pill orange">${__("بانتظار إجراء")}</span>` : ""}</td>
		</tr>`
	);
	return gesc_pf_table(
		[__("عرض السعر"), __("العميل"), __("التاريخ"), __("الحالة"), __("الاعتماد"), __("تاريخ التعيين"), ""],
		body
	);
}
