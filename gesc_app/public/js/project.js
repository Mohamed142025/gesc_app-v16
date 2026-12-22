frappe.ui.form.on("Project", {
	setup(frm) {
		frm.set_query("custom_task_template", function () {
			return {
				filters: {
					project_type: frm.doc.project_type,
					is_active: 1,
				},
			};
		});
	},

	refresh(frm) {
		frm.toggle_display("custom_task_template", !!frm.doc.project_type);
		// A project that took its template before «خطة المشروع» existed: its plan is empty.
		if (frm.doc.custom_task_template && !(frm.doc.custom_project_plan || []).length && !frm.is_new()) {
			frm.add_custom_button(__("تحميل خطة المشروع من النموذج"), () => add_template_to_plan(frm));
		}
	},

	// «خطة المشروع»: the template's rows, to change for this project before it is saved.
	custom_task_template(frm) {
		if (frm.doc.custom_task_template) add_template_to_plan(frm);
	},

	project_type(frm) {
		frm.toggle_display("custom_task_template", !!frm.doc.project_type);

		if (frm.doc.custom_task_template) {
			frm.set_value("custom_task_template", "");
		}
	},
});

async function add_template_to_plan(frm) {
	const template = frm.doc.custom_task_template;
	const rows = await frappe.xcall("gesc_app.gesc_app.project_plan.get_template_plan_rows", {
		template,
		current_rows: (frm.doc.custom_project_plan || []).map((row) => ({ idx: row.idx, subject: row.subject })),
	});
	if (template !== frm.doc.custom_task_template) return;
	rows.forEach((row) => frm.add_child("custom_project_plan", row));
	frm.refresh_field("custom_project_plan");
	frm.refresh_fields();
	if (rows.length) {
		frm.scroll_to_field("custom_project_plan");
		frappe.show_alert({
			message: __("اتضاف {0} سطر لخطة المشروع. عدّل فيها لو محتاج، والتاسكات هتتعمل منها لما تحفظ.", [rows.length]),
			indicator: "green",
		});
	} else {
		frappe.show_alert({ message: __("كل سطور النموذج موجودة في خطة المشروع."), indicator: "blue" });
	}
}
