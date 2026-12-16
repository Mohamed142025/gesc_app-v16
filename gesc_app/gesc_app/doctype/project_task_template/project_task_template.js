// Copyright (c) 2026, mohamed sayed and contributors
// For license information, please see license.txt

frappe.ui.form.on("Project Task Template Item", {
	// The row's team, several employees at once: one per line, "ID: name".
	select_team(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		const current = (row.team_employees || "")
			.split("\n")
			.map((line) => line.split(":")[0].trim())
			.filter(Boolean);

		const dialog = new frappe.ui.Dialog({
			title: __("اختيار فريق العمل"),
			fields: [
				{
					fieldname: "employees",
					fieldtype: "MultiSelectList",
					label: __("الموظفون"),
					default: current,
					get_data(txt) {
						return frappe.db.get_link_options("Employee", txt, { status: "Active" });
					},
				},
			],
			primary_action_label: __("حفظ"),
			async primary_action(values) {
				const ids = values.employees || [];
				let lines = [];
				if (ids.length) {
					const employees = await frappe.db.get_list("Employee", {
						filters: { name: ["in", ids] },
						fields: ["name", "employee_name"],
						limit: ids.length,
					});
					const names = Object.fromEntries(employees.map((e) => [e.name, e.employee_name]));
					lines = ids.map((id) => `${id}: ${names[id] || ""}`);
				}
				frappe.model.set_value(cdt, cdn, "team_employees", lines.join("\n"));
				dialog.hide();
			},
		});
		dialog.show();
	},

	default_role(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (row.default_role !== "موظف" && row.employee) frappe.model.set_value(cdt, cdn, "employee", "");
		if (row.default_role !== "فريق عمل" && row.team_employees)
			frappe.model.set_value(cdt, cdn, "team_employees", "");
	},
});
