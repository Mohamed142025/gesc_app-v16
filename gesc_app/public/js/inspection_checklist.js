// The Site Engineer's checklist on a pre-quotation inspection, as tap cards made for the
// phone: tap an item to tick it; a note and a photo/file per item are optional. The rows
// live in the hidden table custom_inspection_checklist (gesc_app.inspection_checklist,
// which also refuses "تم المعاينة" until every item is ticked).
(() => {
	const TABLE = "custom_inspection_checklist";
	const HTML_FIELD = "custom_inspection_checklist_html";
	const ROW_DOCTYPE = "Task Inspection Checklist Item";
	const EDITABLE_STATES = ["مفتوحة", "تم المعاينة"];
	const open_notes = new Set();

	frappe.ui.form.on("Task", {
		refresh: (frm) => prepare(frm),
		custom_is_pre_quotation_inspection: (frm) => prepare(frm),
		type: (frm) => setTimeout(() => prepare(frm), 400),
	});
	frappe.ui.form.on(ROW_DOCTYPE, {
		done: (frm) => render(frm),
		notes: (frm) => render(frm),
		attachment: (frm) => render(frm),
	});

	const is_inspection = (frm) => !!frm.doc.custom_is_pre_quotation_inspection;
	const editable = (frm) =>
		is_inspection(frm) &&
		!!frm.perm?.[0]?.write &&
		EDITABLE_STATES.includes(frm.doc.workflow_state || "مفتوحة");

	async function prepare(frm) {
		if (!frm.fields_dict[HTML_FIELD]) return;
		if (is_inspection(frm) && !(frm.doc[TABLE] || []).length && editable(frm)) {
			const r = await frappe.call("gesc_app.gesc_app.inspection_checklist.get_template");
			(r.message || []).forEach(([item_no, item]) => frm.add_child(TABLE, { item_no, item }));
			frm.refresh_field(TABLE);
		}
		render(frm);
	}

	function render(frm) {
		const field = frm.fields_dict[HTML_FIELD];
		if (!field) return;
		add_style();
		const rows = frm.doc[TABLE] || [];
		if (!is_inspection(frm) || !rows.length) {
			field.$wrapper.empty();
			return;
		}
		const can_edit = editable(frm);
		const done = rows.filter((r) => r.done).length;
		const pct = Math.round((done / rows.length) * 100);
		const complete = done === rows.length;
		const e = frappe.utils.escape_html;

		const cards = rows
			.map((r) => {
				const has_note = !!(r.notes || "").trim();
				const note_open = open_notes.has(r.name);
				const file_name = r.attachment ? decodeURIComponent(r.attachment.split("/").pop()) : "";
				return `
				<div class="gic-item ${r.done ? "is-done" : ""} ${can_edit ? "can-edit" : ""}" data-row="${r.name}">
					<div class="gic-main" data-act="toggle" role="checkbox" aria-checked="${r.done ? "true" : "false"}" tabindex="0">
						<span class="gic-box">${r.done ? frappe.utils.icon("tick", "xs") : ""}</span>
						<span class="gic-no">${e(r.item_no)}</span>
						<span class="gic-text">${e(r.item)}</span>
					</div>
					${
						has_note && !note_open
							? `<div class="gic-note-view">${frappe.utils.icon("edit", "xs")} ${e(r.notes)}</div>`
							: ""
					}
					${
						r.attachment
							? `<div class="gic-file">
								<a href="${e(r.attachment)}" target="_blank" rel="noopener">${frappe.utils.icon("attachment", "xs")} ${e(file_name)}</a>
								${can_edit ? `<button class="gic-file-remove" data-act="remove-file" title="${__("حذف")}">✕</button>` : ""}
							</div>`
							: ""
					}
					${
						note_open && can_edit
							? `<div class="gic-note-edit">
								<textarea rows="2" placeholder="${__("اكتب ملاحظة (اختياري)")}">${e(r.notes || "")}</textarea>
								<button class="btn btn-xs btn-primary" data-act="note-save">${__("حفظ الملاحظة")}</button>
							</div>`
							: ""
					}
					${
						can_edit
							? `<div class="gic-actions">
								<button class="gic-act" data-act="note">${frappe.utils.icon("edit", "xs")} ${has_note ? __("تعديل الملاحظة") : __("ملاحظة")}</button>
								<button class="gic-act" data-act="file">${frappe.utils.icon("attachment", "xs")} ${r.attachment ? __("تغيير المرفق") : __("صورة / مرفق")}</button>
							</div>`
							: ""
					}
				</div>`;
			})
			.join("");

		field.$wrapper.html(`
			<div class="gic">
				<div class="gic-head ${complete ? "is-complete" : ""}">
					<div class="gic-count">
						${
							complete
								? `${frappe.utils.icon("tick", "sm")} ${__("اكتملت قائمة المعاينة")}`
								: __("تم {0} من {1}", [done, rows.length])
						}
					</div>
					<div class="gic-bar"><span style="width:${pct}%"></span></div>
					<div class="gic-hint">${
						can_edit
							? __("اضغط على البند للتعليم عليه، ويتم الحفظ تلقائيًا. الملاحظة والمرفق اختياريان، والتعليم على كل البنود إلزامي قبل «تم المعاينة».")
							: __("القائمة للعرض فقط في هذه المرحلة.")
					}</div>
				</div>
				<div class="gic-list">${cards}</div>
			</div>`);

		if (!can_edit) return;
		field.$wrapper.find("[data-act]").on("click", function (ev) {
			ev.preventDefault();
			ev.stopPropagation();
			const name = $(this).closest(".gic-item").data("row");
			act(frm, $(this).data("act"), locals[ROW_DOCTYPE][name], $(this));
		});
		field.$wrapper.find(".gic-main").on("keydown", function (ev) {
			if (ev.key === " " || ev.key === "Enter") $(this).trigger("click");
		});
	}

	// Frappe hides the workflow actions while the form has unsaved changes, and the save
	// button is easy to miss on a phone: each change to the list is saved by itself.
	let save_timer = null;
	function autosave(frm) {
		if (frm.is_new()) return;
		clearTimeout(save_timer);
		save_timer = setTimeout(() => {
			if (frappe.ui.form.is_saving) return autosave(frm);
			if (frm.is_dirty() && editable(frm)) frm.save();
		}, 1000);
	}

	function act(frm, action, row, $el) {
		if (!row) return;
		const set = (fieldname, value) =>
			frappe.model.set_value(ROW_DOCTYPE, row.name, fieldname, value).then(() => autosave(frm));
		if (action === "toggle") {
			set("done", row.done ? 0 : 1);
		} else if (action === "note") {
			open_notes.has(row.name) ? open_notes.delete(row.name) : open_notes.add(row.name);
			render(frm);
			frm.fields_dict[HTML_FIELD].$wrapper.find(`[data-row="${row.name}"] textarea`).trigger("focus");
		} else if (action === "note-save") {
			const value = $el.closest(".gic-note-edit").find("textarea").val().trim();
			open_notes.delete(row.name);
			value === (row.notes || "") ? render(frm) : set("notes", value);
		} else if (action === "file") {
			new frappe.ui.FileUploader({
				...(frm.is_new() ? {} : { doctype: frm.doctype, docname: frm.docname }),
				allow_take_photo: true,
				allow_multiple: false,
				on_success: (file) => set("attachment", file.file_url),
			});
		} else if (action === "remove-file") {
			set("attachment", "");
		}
	}

	function add_style() {
		if (document.getElementById("gic-style")) return;
		const style = document.createElement("style");
		style.id = "gic-style";
		style.textContent = `
			.gic { margin: 4px 0 8px; }
			.gic-head { position: sticky; top: var(--navbar-height, 48px); z-index: 2; background: var(--card-bg);
				border: 1px solid var(--border-color); border-radius: 12px; padding: 12px 14px; margin-bottom: 10px; }
			.gic-count { font-weight: 600; font-size: 15px; color: var(--heading-color); display: flex; gap: 6px; align-items: center; }
			.gic-head.is-complete .gic-count { color: var(--green-600); }
			.gic-bar { height: 8px; background: var(--gray-200); border-radius: 99px; overflow: hidden; margin: 8px 0 6px; }
			.gic-bar span { display: block; height: 100%; background: var(--primary); border-radius: 99px; transition: width .25s; }
			.gic-head.is-complete .gic-bar span { background: var(--green-500); }
			.gic-hint { font-size: 12px; color: var(--text-muted); }
			.gic-list { display: grid; gap: 8px; }
			.gic-item { border: 1px solid var(--border-color); border-radius: 12px; background: var(--card-bg); overflow: hidden; transition: border-color .15s, background .15s; }
			.gic-item.is-done { border-color: var(--green-300, #86efac); background: var(--green-50, #f0fdf4); }
			.gic-main { display: flex; align-items: flex-start; gap: 10px; padding: 14px; min-height: 52px; }
			.gic-item.can-edit .gic-main { cursor: pointer; -webkit-tap-highlight-color: transparent; }
			.gic-item.can-edit .gic-main:active { background: var(--subtle-fg); }
			.gic-box { flex: 0 0 26px; height: 26px; border-radius: 8px; border: 2px solid var(--gray-400);
				display: flex; align-items: center; justify-content: center; background: var(--card-bg); }
			.gic-item.is-done .gic-box { background: var(--green-500); border-color: var(--green-500); }
			.gic-item.is-done .gic-box svg { stroke: #fff; color: #fff; }
			.gic-no { flex: 0 0 auto; min-width: 34px; height: 24px; padding: 0 6px; border-radius: 6px; background: var(--subtle-fg);
				color: var(--text-muted); font-size: 12px; font-weight: 600; display: flex; align-items: center; justify-content: center; }
			.gic-text { flex: 1; font-size: 14px; line-height: 1.55; color: var(--text-color); padding-top: 2px; }
			.gic-item.is-done .gic-text { color: var(--text-muted); }
			.gic-note-view, .gic-file { margin: -4px 14px 8px; font-size: 12.5px; color: var(--text-muted);
				background: var(--subtle-fg); border-radius: 8px; padding: 6px 10px; display: flex; gap: 6px; align-items: center; }
			.gic-file a { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
			.gic-file-remove { border: 0; background: none; color: var(--red-500); font-size: 14px; padding: 2px 6px; }
			.gic-note-edit { padding: 0 14px 10px; display: grid; gap: 6px; }
			.gic-note-edit textarea { width: 100%; border: 1px solid var(--border-color); border-radius: 8px; padding: 8px; font-size: 14px; background: var(--control-bg); }
			.gic-note-edit .btn { justify-self: start; }
			.gic-actions { display: flex; border-top: 1px solid var(--border-color); }
			.gic-act { flex: 1; border: 0; background: none; padding: 10px 6px; font-size: 13px; color: var(--text-muted);
				display: flex; gap: 6px; align-items: center; justify-content: center; min-height: 42px; }
			.gic-act + .gic-act { border-inline-start: 1px solid var(--border-color); }
			.gic-act:active { background: var(--subtle-fg); }
		`;
		document.head.appendChild(style);
	}
})();
