"""Setup for execution items, pre-quotation inspections and submittals on Task: fields,
roles, permissions, workflow, task types and attachment types.

Runs after every migrate. Custom fields follow the code. Roles, permission rules, task
types and attachment types are only created when missing, and the workflow only gets the
states and transitions it lacks, so changes made to them from the UI are kept. The two
workflow changes made by the code itself (submittal conditions widened to the drawing and
calculation kinds, and the inspection finished by its Quotation) apply only to the rows
as the code first made them.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from gesc_app.gesc_app.task_execution import (
	ACTION_APPROVE,
	ACTION_EXECUTED,
	ACTION_INSPECTED,
	ACTION_NOTES,
	ACTION_NOTES_DONE,
	ACTION_SEND,
	ACTION_START,
	ACTION_START_NOTES,
	INSPECTION_TYPE_NAME,
	SITE_ENGINEER,
	SITE_PHOTOS_TYPE,
	STATE_APPROVED,
	STATE_DONE,
	STATE_EXECUTED,
	STATE_IN_PROGRESS,
	STATE_INSPECTED,
	STATE_NOTES,
	STATE_NOTES_DONE,
	STATE_NOTES_IN_PROGRESS,
	STATE_OPEN,
	STATE_PENDING_REVIEW,
	TASK_TYPE_NAME,
	TECHNICAL_OFFICE,
	WORKFLOW_NAME,
)
from gesc_app.gesc_app.material_submittal import (
	ACTION_CANCEL,
	ACTION_CODE_APPROVED,
	ACTION_CODE_COMMENTS,
	ACTION_CODE_CORRECTIONS,
	ACTION_CODE_REWORK,
	ACTION_RESUBMIT,
	ACTION_START_CORRECTIONS,
	ACTION_SUBMIT,
	CALCULATION_TYPE_NAME,
	DOCUMENT_CONTROLLER,
	DRAWING_TYPE_NAME,
	OPERATIONS,
	PROJECTS_MANAGER,
	STATE_APPROVED_COMMENTS,
	STATE_CANCELLED,
	STATE_CORRECTIONS,
	STATE_REWORK,
	STATE_SUBMITTED,
	SUBMITTAL_TYPE_NAME,
)

MODULE = "Gesc App"
USES_ITEMS = "eval:doc.custom_has_work_items || doc.custom_is_pre_quotation_inspection || doc.custom_is_material_submittal"
IN_WORKFLOW = "eval:doc.custom_has_work_items || doc.custom_is_pre_quotation_inspection || doc.custom_is_material_submittal || doc.custom_is_drawing_submittal || doc.custom_is_calculation_submittal"
IS_INSPECTION = "eval:doc.custom_is_pre_quotation_inspection"
SUBMITTAL_JS = "doc.custom_is_material_submittal || doc.custom_is_drawing_submittal || doc.custom_is_calculation_submittal"
IS_SUBMITTAL = f"eval:{SUBMITTAL_JS}"
IS_MATERIAL_SUBMITTAL = "eval:doc.custom_is_material_submittal"

# Transition conditions keep the kinds of task apart.
EXECUTION = "doc.custom_has_work_items"
INSPECTION = "doc.custom_is_pre_quotation_inspection"
SUBMITTAL = "doc.custom_is_material_submittal or doc.custom_is_drawing_submittal or doc.custom_is_calculation_submittal"
# The submittal condition before drawing and calculation submittals shared the workflow.
MATERIAL_ONLY_SUBMITTAL = "doc.custom_is_material_submittal"
# The project is required on every kind but the pre-quotation inspection (task_execution).
PROJECT_REQUIRED = f"eval:doc.custom_has_work_items || {SUBMITTAL_JS}"

# Assigned pre-quotation inspections once marked inspected (Projects Settings).
INSPECTION_MANAGER = "Inspection Manager"

ROLE_TRANSLATIONS = {
	SITE_ENGINEER: "مهندس الموقع",
	TECHNICAL_OFFICE: "المكتب الفني",
	DOCUMENT_CONTROLLER: "مراقب الوثائق",
	OPERATIONS: "إدارة العمليات",
	INSPECTION_MANAGER: "مدير المعاينات",
}

# state, style, who may edit it, task status it sets
STATES = (
	(STATE_OPEN, "", "All", None),
	(STATE_PENDING_REVIEW, "Warning", TECHNICAL_OFFICE, "Open"),
	(STATE_IN_PROGRESS, "Primary", TECHNICAL_OFFICE, "Working"),
	(STATE_EXECUTED, "Info", SITE_ENGINEER, "Pending Review"),
	(STATE_NOTES, "Danger", TECHNICAL_OFFICE, "Working"),
	(STATE_NOTES_IN_PROGRESS, "Primary", TECHNICAL_OFFICE, "Working"),
	(STATE_NOTES_DONE, "Info", SITE_ENGINEER, "Pending Review"),
	(STATE_APPROVED, "Success", "System Manager", "Completed"),
	(STATE_INSPECTED, "Warning", TECHNICAL_OFFICE, "Open"),
	(STATE_DONE, "Success", "System Manager", "Completed"),
	(STATE_SUBMITTED, "Warning", DOCUMENT_CONTROLLER, "Pending Review"),
	(STATE_APPROVED_COMMENTS, "Success", "System Manager", "Completed"),
	(STATE_CORRECTIONS, "Danger", TECHNICAL_OFFICE, "Working"),
	(STATE_REWORK, "Danger", PROJECTS_MANAGER, "Working"),
	(STATE_CANCELLED, "Inverse", "System Manager", "Cancelled"),
)

# state, action, next state, who may do it, condition
TRANSITIONS = (
	(STATE_OPEN, ACTION_SEND, STATE_PENDING_REVIEW, SITE_ENGINEER, EXECUTION),
	(STATE_PENDING_REVIEW, ACTION_START, STATE_IN_PROGRESS, TECHNICAL_OFFICE, EXECUTION),
	(STATE_IN_PROGRESS, ACTION_EXECUTED, STATE_EXECUTED, TECHNICAL_OFFICE, EXECUTION),
	(STATE_EXECUTED, ACTION_APPROVE, STATE_APPROVED, SITE_ENGINEER, EXECUTION),
	(STATE_EXECUTED, ACTION_NOTES, STATE_NOTES, SITE_ENGINEER, EXECUTION),
	(STATE_NOTES, ACTION_START_NOTES, STATE_NOTES_IN_PROGRESS, TECHNICAL_OFFICE, EXECUTION),
	(STATE_NOTES_IN_PROGRESS, ACTION_NOTES_DONE, STATE_NOTES_DONE, TECHNICAL_OFFICE, EXECUTION),
	(STATE_NOTES_DONE, ACTION_APPROVE, STATE_APPROVED, SITE_ENGINEER, EXECUTION),
	(STATE_NOTES_DONE, ACTION_NOTES, STATE_NOTES, SITE_ENGINEER, EXECUTION),
	(STATE_OPEN, ACTION_INSPECTED, STATE_INSPECTED, SITE_ENGINEER, INSPECTION),
	(STATE_INSPECTED, ACTION_START, STATE_IN_PROGRESS, TECHNICAL_OFFICE, INSPECTION),
	(STATE_OPEN, ACTION_START, STATE_IN_PROGRESS, TECHNICAL_OFFICE, SUBMITTAL),
	(STATE_IN_PROGRESS, ACTION_SUBMIT, STATE_SUBMITTED, TECHNICAL_OFFICE, SUBMITTAL),
	(STATE_SUBMITTED, ACTION_CODE_APPROVED, STATE_APPROVED, DOCUMENT_CONTROLLER, SUBMITTAL),
	(STATE_SUBMITTED, ACTION_CODE_COMMENTS, STATE_APPROVED_COMMENTS, DOCUMENT_CONTROLLER, SUBMITTAL),
	(STATE_SUBMITTED, ACTION_CODE_CORRECTIONS, STATE_CORRECTIONS, DOCUMENT_CONTROLLER, SUBMITTAL),
	(STATE_SUBMITTED, ACTION_CODE_REWORK, STATE_REWORK, DOCUMENT_CONTROLLER, SUBMITTAL),
	(STATE_CORRECTIONS, ACTION_START_CORRECTIONS, STATE_IN_PROGRESS, TECHNICAL_OFFICE, SUBMITTAL),
	(STATE_REWORK, ACTION_RESUBMIT, STATE_IN_PROGRESS, PROJECTS_MANAGER, SUBMITTAL),
	(STATE_REWORK, ACTION_CANCEL, STATE_CANCELLED, PROJECTS_MANAGER, SUBMITTAL),
)

# Transitions the code no longer offers: an inspection is finished by submitting its
# Quotation, not by hand.
REMOVED_TRANSITIONS = ((STATE_IN_PROGRESS, ACTION_EXECUTED, STATE_DONE, INSPECTION),)

# Attachment types the code refers to, or existing records already use.
REQUIRED_ATTACHMENT_TYPES = (
	SITE_PHOTOS_TYPE,
	"مخطط / رسم هندسي",
	"جدول الكميات (BOQ)",
	"إثبات هوية",
	"أخرى",
)
# A starting list for submittals, created on the first setup only.
DEFAULT_ATTACHMENT_TYPES = (
	"Data Sheet",
	"كتالوج",
	"شهادة مطابقة / منشأ",
	"صورة عينة",
	"مواصفات فنية",
	"رسم تنفيذي (Shop Drawing)",
	"مذكرة حسابية",
)

# doctype, role, permlevel, rights
PERMISSIONS = (
	("Task", SITE_ENGINEER, 0, {"read": 1, "write": 1, "create": 1, "report": 1, "export": 1, "print": 1, "email": 1, "share": 1}),
	("Task", SITE_ENGINEER, 1, {"read": 1}),
	# Create: the Technical Office opens material submittals itself.
	("Task", TECHNICAL_OFFICE, 0, {"read": 1, "write": 1, "create": 1, "report": 1, "export": 1, "print": 1, "email": 1}),
	("Task", TECHNICAL_OFFICE, 1, {"read": 1, "write": 1}),
	("Task", "Projects User", 1, {"read": 1}),
	("Project", SITE_ENGINEER, 0, {"read": 1}),
	("Project", TECHNICAL_OFFICE, 0, {"read": 1}),
	("Task Type", SITE_ENGINEER, 0, {"read": 1}),
	("Task Type", TECHNICAL_OFFICE, 0, {"read": 1}),
	("Item", SITE_ENGINEER, 0, {"read": 1}),
	("Item", TECHNICAL_OFFICE, 0, {"read": 1}),
	("Material Request", SITE_ENGINEER, 0, {"read": 1}),
	("Material Request", TECHNICAL_OFFICE, 0, {"read": 1}),
	("Item Description", SITE_ENGINEER, 0, {"read": 1}),
	("Item Description", TECHNICAL_OFFICE, 0, {"read": 1}),
	("Customer", SITE_ENGINEER, 0, {"read": 1}),
	("Task", DOCUMENT_CONTROLLER, 0, {"read": 1, "write": 1, "report": 1, "export": 1, "print": 1, "email": 1}),
	("Task", DOCUMENT_CONTROLLER, 1, {"read": 1}),
	("Project", DOCUMENT_CONTROLLER, 0, {"read": 1}),
	("Item", DOCUMENT_CONTROLLER, 0, {"read": 1}),
	("Item Description", DOCUMENT_CONTROLLER, 0, {"read": 1}),
	# The Technical Office completes a missing customer before starting an inspection.
	("Customer", TECHNICAL_OFFICE, 0, {"read": 1}),
	# Attachment types are kept up to date by the people who upload the files.
	("Attachment Type", TECHNICAL_OFFICE, 0, {"read": 1, "write": 1, "create": 1, "report": 1}),
	("Attachment Type", DOCUMENT_CONTROLLER, 0, {"read": 1, "write": 1, "create": 1, "report": 1}),
	("Attachment Type", SITE_ENGINEER, 0, {"read": 1}),
)


def setup_task_execution():
	setup_custom_fields()
	setup_roles()
	setup_permissions()
	setup_workflow()
	setup_task_types()
	setup_submittal_settings()
	setup_attachment_types()
	setup_project_requirement()
	setup_attachment_limit()
	frappe.clear_cache(doctype="Task")


def setup_custom_fields():
	# The checklist moved from a section of the first tab to its own tab.
	frappe.delete_doc_if_exists("Custom Field", "Task-custom_inspection_checklist_section")
	create_custom_fields(
		{
			"Task Type": [
				{
					"fieldname": "custom_has_work_items",
					"label": "هل له بنود أعمال",
					"fieldtype": "Check",
					"insert_after": "weight",
					"module": MODULE,
				},
				{
					"fieldname": "custom_is_pre_quotation_inspection",
					"label": "معاينة ما قبل التسعير",
					"fieldtype": "Check",
					"insert_after": "custom_has_work_items",
					"module": MODULE,
				},
				{
					"fieldname": "custom_is_material_submittal",
					"label": "is Material Submittal",
					"fieldtype": "Check",
					"insert_after": "custom_is_pre_quotation_inspection",
					"description": "اعتماد مواد من الاستشاري أو المالك بالأكواد: Approved / Approved with Comments / Rejected – Corrections Required / Rejected – Rework Required.",
					"module": MODULE,
				},
				{
					"fieldname": "custom_is_drawing_submittal",
					"label": "اعتماد الرسومات التفصيلية",
					"fieldtype": "Check",
					"insert_after": "custom_is_material_submittal",
					"description": "نفس دورة اعتماد المواد، وبدل بنود التنفيذ جدول الرسومات (المرفق، نوع المرفق، ملاحظات).",
					"module": MODULE,
				},
				{
					"fieldname": "custom_is_calculation_submittal",
					"label": "اعتماد الحسابات الإنشائية - Calculation",
					"fieldtype": "Check",
					"insert_after": "custom_is_drawing_submittal",
					"description": "نفس دورة اعتماد المواد، وبدل بنود التنفيذ جدول الحسابات الإنشائية (المرفق، نوع المرفق، ملاحظات).",
					"module": MODULE,
				},
			],
			"Warehouse": [
				{
					"fieldname": "custom_is_project_warehouse",
					"label": "هل هو مخزن مشروع",
					"fieldtype": "Check",
					"insert_after": "customer",
					"module": MODULE,
				},
				{
					"fieldname": "custom_project",
					"label": "المشروع",
					"fieldtype": "Link",
					"options": "Project",
					"insert_after": "custom_is_project_warehouse",
					"depends_on": "eval:doc.custom_is_project_warehouse",
					"mandatory_depends_on": "eval:doc.custom_is_project_warehouse",
					"module": MODULE,
				},
			],
			"Task": [
				{
					"fieldname": "custom_has_work_items",
					"label": "له بنود أعمال",
					"fieldtype": "Check",
					"fetch_from": "type.custom_has_work_items",
					"insert_after": "type",
					"read_only": 1,
					"hidden": 1,
					"module": MODULE,
				},
				{
					"fieldname": "custom_is_pre_quotation_inspection",
					"label": "معاينة ما قبل التسعير",
					"fieldtype": "Check",
					"fetch_from": "type.custom_is_pre_quotation_inspection",
					"insert_after": "custom_has_work_items",
					"read_only": 1,
					"hidden": 1,
					"module": MODULE,
				},
				{
					"fieldname": "custom_is_material_submittal",
					"label": "is Material Submittal",
					"fieldtype": "Check",
					"fetch_from": "type.custom_is_material_submittal",
					"insert_after": "custom_is_pre_quotation_inspection",
					"read_only": 1,
					"hidden": 1,
					"module": MODULE,
				},
				{
					"fieldname": "custom_is_drawing_submittal",
					"label": "اعتماد الرسومات التفصيلية",
					"fieldtype": "Check",
					"fetch_from": "type.custom_is_drawing_submittal",
					"insert_after": "custom_is_material_submittal",
					"read_only": 1,
					"hidden": 1,
					"module": MODULE,
				},
				{
					"fieldname": "custom_is_calculation_submittal",
					"label": "اعتماد الحسابات الإنشائية",
					"fieldtype": "Check",
					"fetch_from": "type.custom_is_calculation_submittal",
					"insert_after": "custom_is_drawing_submittal",
					"read_only": 1,
					"hidden": 1,
					"module": MODULE,
				},
				# Project and site details, named as on the Quotation so they carry over. The
				# section goes before the Details section: Frappe moves a section placed after
				# "description" past the next tab break.
				{
					"fieldname": "custom_project_site_section",
					"label": "بيانات المشروع / الموقع",
					"fieldtype": "Section Break",
					"insert_after": "is_milestone",
					"depends_on": IS_INSPECTION,
					"module": MODULE,
				},
				{
					"fieldname": "custom_customer",
					"label": "العميل",
					"fieldtype": "Link",
					"options": "Customer",
					"insert_after": "custom_project_site_section",
					"module": MODULE,
				},
				{
					"fieldname": "custom_project_name",
					"label": "اسم المشروع",
					"fieldtype": "Data",
					"insert_after": "custom_customer",
					"module": MODULE,
				},
				{
					"fieldname": "custom_city",
					"label": "اسم المدينة",
					"fieldtype": "Data",
					"insert_after": "custom_project_name",
					"module": MODULE,
				},
				{
					"fieldname": "custom_project_site_column",
					"fieldtype": "Column Break",
					"insert_after": "custom_city",
					"module": MODULE,
				},
				{
					"fieldname": "custom_district_street",
					"label": "اسم المجموعة / الشارع",
					"fieldtype": "Data",
					"insert_after": "custom_project_site_column",
					"module": MODULE,
				},
				{
					"fieldname": "custom_villa_apartment_no",
					"label": "رقم الفيلا / الشقة",
					"fieldtype": "Data",
					"insert_after": "custom_district_street",
					"module": MODULE,
				},
				# The Site Engineer's checklist (inspection_checklist), on its own tab after the
				# items tab: shown as tap cards in the HTML field, kept in the hidden table.
				{
					"fieldname": "custom_inspection_checklist_tab",
					"label": "قائمة مراجعة المعاينة",
					"fieldtype": "Tab Break",
					"insert_after": "custom_execution_documents",
					"depends_on": IS_INSPECTION,
					"module": MODULE,
				},
				{
					"fieldname": "custom_inspection_checklist_html",
					"fieldtype": "HTML",
					"insert_after": "custom_inspection_checklist_tab",
					"module": MODULE,
				},
				{
					"fieldname": "custom_inspection_checklist",
					"label": "قائمة مراجعة المعاينة",
					"fieldtype": "Table",
					"options": "Task Inspection Checklist Item",
					"insert_after": "custom_inspection_checklist_html",
					"hidden": 1,
					"no_copy": 1,
					"module": MODULE,
				},
				{
					"fieldname": "custom_execution_tab",
					"label": "بنود التنفيذ",
					"fieldtype": "Tab Break",
					"insert_after": "description",
					"depends_on": IN_WORKFLOW,
					"module": MODULE,
				},
				{
					"fieldname": "custom_execution_items",
					"label": "بنود التنفيذ",
					"fieldtype": "Table",
					"options": "Task Execution Item",
					"insert_after": "custom_execution_tab",
					"depends_on": USES_ITEMS,
					"no_copy": 1,
					"module": MODULE,
				},
				# The files of each item, several from each side; managed from the items grid.
				{
					"fieldname": "custom_execution_item_attachments",
					"label": "مرفقات بنود التنفيذ",
					"fieldtype": "Table",
					"options": "Task Execution Item Attachment",
					"insert_after": "custom_execution_items",
					"hidden": 1,
					"no_copy": 1,
					"module": MODULE,
				},
				# Drawing and calculation submittals send files instead of items; the
				# Technical Office writes them (field level 1).
				{
					"fieldname": "custom_drawings",
					"label": "جدول الرسومات",
					"fieldtype": "Table",
					"options": "Task Submittal Attachment",
					"insert_after": "custom_execution_items",
					"depends_on": "eval:doc.custom_is_drawing_submittal",
					"permlevel": 1,
					"no_copy": 1,
					"module": MODULE,
				},
				{
					"fieldname": "custom_calculations",
					"label": "جدول الحسابات الإنشائية",
					"fieldtype": "Table",
					"options": "Task Submittal Attachment",
					"insert_after": "custom_drawings",
					"depends_on": "eval:doc.custom_is_calculation_submittal",
					"permlevel": 1,
					"no_copy": 1,
					"module": MODULE,
				},
				{
					"fieldname": "custom_technical_office_attachments_section",
					"label": "مرفقات المكتب الفني على مستوى المهمة",
					"fieldtype": "Section Break",
					"insert_after": "custom_calculations",
					"depends_on": IS_MATERIAL_SUBMITTAL,
					"module": MODULE,
				},
				{
					"fieldname": "custom_technical_office_attachments",
					"label": "مرفقات المكتب الفني",
					"fieldtype": "Table",
					"options": "Task Submittal Attachment",
					"insert_after": "custom_technical_office_attachments_section",
					"description": "ملف واحد هنا على الأقل يجعل مرفق المكتب الفني في كل بند اختيارياً؛ بدونه يلزم مرفق لكل البنود.",
					"permlevel": 1,
					"no_copy": 1,
					"module": MODULE,
				},
				{
					"fieldname": "custom_execution_approval_section",
					"label": "الاعتماد",
					"fieldtype": "Section Break",
					"insert_after": "custom_technical_office_attachments",
					"module": MODULE,
				},
				{
					"fieldname": "custom_required_by_date",
					"label": "تاريخ الاحتياج",
					"fieldtype": "Date",
					"insert_after": "custom_execution_approval_section",
					"read_only": 1,
					"no_copy": 1,
					"module": MODULE,
				},
				{
					"fieldname": "custom_review_round",
					"label": "عدد جولات الملاحظات",
					"fieldtype": "Int",
					"insert_after": "custom_required_by_date",
					"depends_on": "eval:doc.custom_review_round",
					"read_only": 1,
					"no_copy": 1,
					"module": MODULE,
				},
				{
					"fieldname": "custom_execution_approval_column",
					"fieldtype": "Column Break",
					"insert_after": "custom_review_round",
					"module": MODULE,
				},
				{
					"fieldname": "custom_material_request",
					"label": "طلب المواد",
					"fieldtype": "Link",
					"options": "Material Request",
					"insert_after": "custom_execution_approval_column",
					"read_only": 1,
					"no_copy": 1,
					"module": MODULE,
				},
				*submittal_task_fields("custom_material_request"),
				{
					"fieldname": "custom_execution_documents_section",
					"label": "سجل المستندات",
					"fieldtype": "Section Break",
					"insert_after": "custom_submittal_acknowledgements",
					"collapsible": 1,
					"module": MODULE,
				},
				{
					"fieldname": "custom_execution_documents",
					"label": "سجل المستندات",
					"fieldtype": "Table",
					"options": "Task Execution Document",
					"insert_after": "custom_execution_documents_section",
					"read_only": 1,
					"no_copy": 1,
					"module": MODULE,
				},
			],
			"Material Request": [
				{
					"fieldname": "custom_task",
					"label": "المهمة",
					"fieldtype": "Link",
					"options": "Task",
					"insert_after": "schedule_date",
					"read_only": 1,
					"no_copy": 1,
					"module": MODULE,
				},
			],
			"ToDo": [
				# The acknowledgement row a code 2 ToDo stands for.
				{
					"fieldname": "custom_submittal_ack",
					"label": "Submittal Acknowledgement",
					"fieldtype": "Data",
					"insert_after": "reference_name",
					"read_only": 1,
					"hidden": 1,
					"module": MODULE,
				},
			],
			"Projects Settings": [
				{
					"fieldname": "custom_submittal_section",
					"label": "اعتمادات المواد (Material Submittal)",
					"fieldtype": "Section Break",
					"insert_after": "fetch_timesheet_in_sales_invoice",
					"module": MODULE,
				},
				{
					"fieldname": "custom_submittal_execution_role",
					"label": "دور إدارة التنفيذ",
					"fieldtype": "Link",
					"options": "Role",
					"insert_after": "custom_submittal_section",
					"description": "يصلهم ToDo بملاحظات الكود 2 (Approved with Comments).",
					"module": MODULE,
				},
				{
					"fieldname": "custom_submittal_operations_role",
					"label": "دور إدارة العمليات",
					"fieldtype": "Link",
					"options": "Role",
					"insert_after": "custom_submittal_execution_role",
					"module": MODULE,
				},
				{
					"fieldname": "custom_submittal_response_days",
					"label": "مدة رد الاستشاري (أيام)",
					"fieldtype": "Int",
					"default": "14",
					"insert_after": "custom_submittal_operations_role",
					"module": MODULE,
				},
				{
					"fieldname": "custom_execution_section",
					"label": "تنفيذ بنود المهام",
					"fieldtype": "Section Break",
					"insert_after": "custom_submittal_response_days",
					"module": MODULE,
				},
				{
					"fieldname": "custom_execution_send_notify_role",
					"label": "الدور الذي يُبلَّغ عند الإرسال للمكتب الفني",
					"fieldtype": "Link",
					"options": "Role",
					"insert_after": "custom_execution_section",
					"description": "عند إرسال مهمة «أعمال تنفيذ بنود» للمكتب الفني يصل إشعار تلقائي لكل مستخدم له هذا الدور. اتركه فارغاً لإيقاف الإشعار.",
					"module": MODULE,
				},
				{
					"fieldname": "custom_inspection_assign_role",
					"label": "الدور الذي تُعيَّن له المعاينات",
					"fieldtype": "Link",
					"options": "Role",
					"insert_after": "custom_execution_send_notify_role",
					"description": "عند «تم المعاينة» في مهمة «معاينة ما قبل عرض السعر» تُعيَّن المهمة تلقائياً لكل مستخدم له هذا الدور، وتُغلق تعييناتهم عند «بدء العمل» أو الإلغاء. اتركه فارغاً لإيقاف التعيين.",
					"module": MODULE,
				},
			],
			# A file for each item: the drawing or document it is priced on. Sales Orders made
			# from the Quotation carry it (same fieldname).
			"Quotation Item": [
				{
					"fieldname": "custom_attachment",
					"label": "مرفق الصنف",
					"fieldtype": "Attach",
					"insert_after": "item_name",
					"in_list_view": 1,
					"columns": 1,
					"module": MODULE,
				},
			],
			"Sales Order Item": [
				{
					"fieldname": "custom_attachment",
					"label": "مرفق الصنف",
					"fieldtype": "Attach",
					"insert_after": "item_name",
					"module": MODULE,
				},
			],
			"Quotation": [
				# Kept on amendment, so every revision stays linked to the inspection.
				{
					"fieldname": "custom_task",
					"label": "مهمة المعاينة",
					"fieldtype": "Link",
					"options": "Task",
					"insert_after": "custom_villa_apartment_no",
					"read_only": 1,
					"module": MODULE,
				},
			],
		},
		update=True,
	)


def setup_roles():
	for role, translation in ROLE_TRANSLATIONS.items():
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(
				ignore_permissions=True
			)

		if not frappe.db.exists("Translation", {"language": "ar", "source_text": role}):
			frappe.get_doc(
				{
					"doctype": "Translation",
					"language": "ar",
					"source_text": role,
					"translated_text": translation,
				}
			).insert(ignore_permissions=True)


def setup_permissions():
	from frappe.core.doctype.doctype.doctype import validate_permissions_for_doctype
	from frappe.permissions import setup_custom_perms

	changed = set()
	for doctype, role, permlevel, rights in PERMISSIONS:
		setup_custom_perms(doctype)
		# Any rule for the role at this level, "Only If Creator" too, is the admin's to keep:
		# the defaults go in on the first setup only.
		if frappe.db.exists("Custom DocPerm", {"parent": doctype, "role": role, "permlevel": permlevel}):
			continue

		frappe.get_doc(
			{
				"doctype": "Custom DocPerm",
				"parent": doctype,
				"parenttype": "DocType",
				"parentfield": "permissions",
				"role": role,
				"permlevel": permlevel,
				**rights,
			}
		).insert(ignore_permissions=True)
		changed.add(doctype)

	for doctype in changed:
		validate_permissions_for_doctype(doctype)


def setup_workflow():
	for state, style, _allow_edit, _status in STATES:
		if not frappe.db.exists("Workflow State", state):
			frappe.get_doc({"doctype": "Workflow State", "workflow_state_name": state, "style": style}).insert(
				ignore_permissions=True
			)

	for action in {t[1] for t in TRANSITIONS}:
		if not frappe.db.exists("Workflow Action Master", action):
			frappe.get_doc({"doctype": "Workflow Action Master", "workflow_action_name": action}).insert(
				ignore_permissions=True
			)

	if frappe.db.exists("Workflow", WORKFLOW_NAME):
		workflow = frappe.get_doc("Workflow", WORKFLOW_NAME)
	else:
		workflow = frappe.new_doc("Workflow")
		workflow.update(
			{
				"workflow_name": WORKFLOW_NAME,
				"document_type": "Task",
				"workflow_state_field": "workflow_state",
				"is_active": 1,
				"send_email_alert": 0,
			}
		)

	added = False
	# Submittal transitions as first made cover materials only; drawings and calculations
	# share them now.
	for row in workflow.transitions:
		if row.condition == MATERIAL_ONLY_SUBMITTAL:
			row.condition = SUBMITTAL
			added = True
	for row in list(workflow.transitions):
		if (row.state, row.action, row.next_state, row.condition) in REMOVED_TRANSITIONS:
			workflow.remove(row)
			added = True

	# Only what is missing is added; rows already there, and changes to them, stay.
	states = {row.state for row in workflow.states}
	transitions = {(row.state, row.action, row.next_state, row.condition) for row in workflow.transitions}
	for state, _style, allow_edit, status in STATES:
		if state in states:
			continue
		workflow.append(
			"states",
			{
				"state": state,
				"doc_status": "0",
				"allow_edit": allow_edit,
				"update_field": "status" if status else None,
				"update_value": status,
				# Ordinary tasks never leave the first state, so they keep showing their own status.
				"avoid_status_override": 1 if state == STATE_OPEN else 0,
			},
		)
		added = True
	for state, action, next_state, allowed, condition in TRANSITIONS:
		if (state, action, next_state, condition) in transitions:
			continue
		workflow.append(
			"transitions",
			{
				"state": state,
				"action": action,
				"next_state": next_state,
				"allowed": allowed,
				"allow_self_approval": 1,
				"condition": condition,
			},
		)
		added = True

	if workflow.is_new():
		workflow.insert(ignore_permissions=True)
	elif added:
		workflow.save(ignore_permissions=True)


def setup_submittal_settings():
	defaults = {
		"custom_submittal_execution_role": SITE_ENGINEER,
		"custom_submittal_operations_role": OPERATIONS,
		"custom_submittal_response_days": 14,
	}
	for field, value in defaults.items():
		if not frappe.db.get_single_value("Projects Settings", field):
			frappe.db.set_single_value("Projects Settings", field, value)


def submittal_task_fields(insert_after):
	"""Submittal number and dates, the consultant's answer, the decision on a full
	rejection, and the revision and acknowledgement records."""
	fields = [
		("custom_submittal_section", "بيانات الـ Submittal", "Section Break", {"depends_on": IS_SUBMITTAL}),
		("custom_submittal_no", "رقم الـ Submittal", "Data", {"read_only": 1, "no_copy": 1}),
		("custom_submittal_revision", "المراجعة الحالية (Rev)", "Int", {"read_only": 1, "no_copy": 1, "depends_on": "eval:doc.custom_submittal_no"}),
		("custom_transmittal_no", "رقم خطاب الإرسال", "Data", {"no_copy": 1}),
		("custom_submittal_column", None, "Column Break", {}),
		("custom_submitted_on", "تاريخ الإرسال", "Date", {"read_only": 1, "no_copy": 1}),
		("custom_response_due_date", "تاريخ الرد المتوقع", "Date", {"read_only": 1, "no_copy": 1}),
		("custom_response_section", "رد الاستشاري", "Section Break",
			{"depends_on": f'eval:({SUBMITTAL_JS}) && doc.workflow_state == "{STATE_SUBMITTED}"'}),
		("custom_response_file", "الملف المختوم", "Attach", {"no_copy": 1}),
		("custom_response_date", "تاريخ الرد", "Date", {"no_copy": 1}),
		("custom_response_column", None, "Column Break", {}),
		("custom_consultant_ref", "رقم خطاب الاستشاري", "Data", {"no_copy": 1}),
		("custom_response_comments", "ملاحظات الاستشاري", "Small Text", {"no_copy": 1,
			"description": "نص أو ملف؛ أحدهما مطلوب مع الكودين 2 و4. مع الكود 3 تُكتب الملاحظات على البنود المرفوضة."}),
		("custom_response_comments_file", "ملف ملاحظات الاستشاري", "Attach", {"no_copy": 1}),
		("custom_rework_section", "قرار الإدارة", "Section Break",
			{"depends_on": f'eval:({SUBMITTAL_JS}) && doc.workflow_state == "{STATE_REWORK}"'}),
		("custom_rework_decision", "القرار (اجتماع، تغيير آلية التنفيذ أو المواصفات)", "Small Text", {"no_copy": 1}),
		("custom_submittal_revisions_section", "سجل المراجعات", "Section Break", {"depends_on": IS_SUBMITTAL}),
		("custom_submittal_revisions", "سجل المراجعات", "Table",
			{"options": "Task Submittal Revision", "read_only": 1, "no_copy": 1}),
		("custom_submittal_ack_section", "الاطلاع على ملاحظات الكود 2", "Section Break",
			{"depends_on": "eval:(doc.custom_submittal_acknowledgements || []).length"}),
		("custom_submittal_acknowledgements", "الاطلاع على الملاحظات", "Table",
			{"options": "Task Submittal Acknowledgement", "read_only": 1, "no_copy": 1}),
	]
	out = []
	for fieldname, label, fieldtype, extra in fields:
		out.append({"fieldname": fieldname, "label": label, "fieldtype": fieldtype, "insert_after": insert_after, "module": MODULE, **extra})
		insert_after = fieldname
	return out


def setup_task_types():
	for name, flag in (
		(TASK_TYPE_NAME, "custom_has_work_items"),
		(INSPECTION_TYPE_NAME, "custom_is_pre_quotation_inspection"),
		(SUBMITTAL_TYPE_NAME, "custom_is_material_submittal"),
		(DRAWING_TYPE_NAME, "custom_is_drawing_submittal"),
		(CALCULATION_TYPE_NAME, "custom_is_calculation_submittal"),
	):
		if not frappe.db.exists("Task Type", name):
			frappe.get_doc({"doctype": "Task Type", flag: 1}).insert(ignore_permissions=True, set_name=name)


def setup_project_requirement():
	"""Mark the task's project as required in the form once its type needs one."""
	current = frappe.db.get_value(
		"Property Setter",
		{"doc_type": "Task", "field_name": "project", "property": "mandatory_depends_on"},
		"value",
	)
	if current != PROJECT_REQUIRED:
		from frappe.custom.doctype.property_setter.property_setter import make_property_setter

		make_property_setter("Task", "project", "mandatory_depends_on", PROJECT_REQUIRED, "Code")


def setup_attachment_limit():
	"""Each item takes several files from each side, past ERPNext's five files a task; no
	limit (0) instead."""
	current = frappe.db.get_value(
		"Property Setter", {"doc_type": "Task", "doctype_or_field": "DocType", "property": "max_attachments"}, "value"
	)
	if current != "0":
		from frappe.custom.doctype.property_setter.property_setter import make_property_setter

		make_property_setter("Task", None, "max_attachments", 0, "Int", for_doctype=True)


def setup_attachment_types():
	names = REQUIRED_ATTACHMENT_TYPES
	if not frappe.db.count("Attachment Type"):
		names += DEFAULT_ATTACHMENT_TYPES
	for name in names:
		if not frappe.db.exists("Attachment Type", name):
			frappe.get_doc({"doctype": "Attachment Type", "attachment_type_name": name}).insert(
				ignore_permissions=True
			)

	if not frappe.db.exists("Translation", {"language": "ar", "source_text": "Attachment Type"}):
		frappe.get_doc(
			{
				"doctype": "Translation",
				"language": "ar",
				"source_text": "Attachment Type",
				"translated_text": "نوع المرفق",
			}
		).insert(ignore_permissions=True)

	# The item's attachment column in the Quotation grid takes its width from the item code.
	if not frappe.db.exists(
		"Property Setter", {"doc_type": "Quotation Item", "field_name": "item_code", "property": "columns"}
	):
		from frappe.custom.doctype.property_setter.property_setter import make_property_setter

		make_property_setter("Quotation Item", "item_code", "columns", 3, "Int", validate_fields_for_doctype=False)
