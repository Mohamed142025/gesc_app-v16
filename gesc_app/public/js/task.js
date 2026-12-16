frappe.ui.form.on("Task", {
	setup(frm) {
		frm.set_query("custom_project_item", function () {
			return {
				filters: { project: frm.doc.project },
			};
		});
	},

	refresh(frm) {
		show_blocking_tasks(frm);
	},
});

// The tasks this one waits on (task_dependency): it is not started before they are closed.
function show_blocking_tasks(frm) {
	const blocking = (frm.doc.__onload || {}).blocking_tasks;
	if (!blocking || !blocking.tasks.length) return;

	const links = blocking.tasks
		.map(
			(t) =>
				`<a href="/app/task/${encodeURIComponent(t.name)}">${frappe.utils.escape_html(
					t.subject || t.name
				)}</a> (${__(t.status)})`
		)
		.join("، ");
	const note = blocking.can_override
		? __("لديك صلاحية البدء استثناءً، وسيُسجَّل ذلك على المهمة.")
		: __("لا يمكن بدء العمل عليها أو تغيير حالتها قبل إقفالها.");
	frm.dashboard.set_headline_alert(
		`<div>🔒 ${__("هذه المهمة تنتظر إقفال:")} ${links}<br><small>${note}</small></div>`,
		"orange"
	);
}
