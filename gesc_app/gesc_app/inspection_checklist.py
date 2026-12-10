"""The Site Engineer's checklist on a pre-quotation inspection.

Every inspection task carries the checklist below. The engineer ticks each item (a note
and a file per item are optional) while the task is open, or back with them after being
inspected; "تم المعاينة" is refused until every item is ticked. The rows always follow
the list here: missing ones are added and their text kept as written here, with what the
engineer entered kept by item number.
"""

import frappe
from frappe import _
from frappe.utils import cint

from gesc_app.gesc_app.task_execution import STATE_INSPECTED, STATE_OPEN

TABLE = "custom_inspection_checklist"
FIELDS = ("done", "notes", "attachment")
EDITABLE_STATES = (STATE_OPEN, STATE_INSPECTED)

CHECKLIST = (
	("1", "التواصل مع العميل وتحديد موعد للمعاينة خلال يوم عمل"),
	("2", "التوصيف مع العميل وتوصيفه بدقة"),
	("3", "اعتماد الاتجاهات وآليات التثبيت المناسبة للعميل"),
	("4", "اعتماد الألوان والأشكال المناسبة للتصميم والعميل"),
	("5", "تصوير الفراغ"),
	("6", "تحديد الدور للوحدة"),
	("7", "رسم plan للفراغ مع رفع المقاسات المطلوبة الخاصة بالبند"),
	("8", "رسم plan key للوحدة في حالة وجود أكثر من فراغ"),
	("9", "كتابة بيانات العميل والعنوان الخاص بالوحدة"),
	("10", "تحديد شريحة العميل (عميل نهائي - مهندس تشطيب - شركة مقاولات أو مطور عقاري)"),
	("11", "كتابة الاحتياجات الخاصة (عمال تشوين - سقالات - ونش ... إلخ)"),
	("12.1", "توفير العينات الخاصة بالاكسسوار / القطاعات"),
	("12.2", "توفير العينات الخاصة بالزجاج / المرايات"),
	("13", "تحديد نوع الزجاج والمصنع إن لزم"),
	("14", "التأكد في حالة احتياج الموقع للتصاريح من عدمه"),
)


@frappe.whitelist()
def get_template():
	return CHECKLIST


def is_inspection(doc):
	if doc.get("custom_is_pre_quotation_inspection"):
		return True
	return bool(doc.type and frappe.get_cached_value("Task Type", doc.type, "custom_is_pre_quotation_inspection"))


def validate(doc, method=None):
	if not doc.meta.has_field(TABLE) or not is_inspection(doc):
		return
	before = doc.get_doc_before_save()
	old_state = (before and before.get("workflow_state")) or STATE_OPEN
	new_state = doc.get("workflow_state") or STATE_OPEN

	if old_state in EDITABLE_STATES:
		normalize(doc)
	elif _values(doc) != _values(before):
		frappe.throw(
			_("قائمة مراجعة المعاينة تُعدَّل والمهمة «{0}» أو «{1}» فقط (الحالة الحالية: {2}).").format(
				STATE_OPEN, STATE_INSPECTED, old_state
			)
		)

	if new_state == STATE_INSPECTED and old_state != STATE_INSPECTED:
		missing = [row for row in doc.get(TABLE) if not cint(row.done)]
		if missing:
			items = "".join(f"<li><b>{row.item_no}</b> — {frappe.utils.escape_html(row.item)}</li>" for row in missing)
			frappe.throw(
				_("علّم على كل بنود قائمة مراجعة المعاينة قبل «تم المعاينة». الباقي ({0}):").format(len(missing))
				+ f"<ul>{items}</ul>",
				title=_("قائمة المعاينة غير مكتملة"),
			)


def normalize(doc):
	"""The rows in the order and wording of CHECKLIST, keeping what was entered."""
	entered = {row.item_no: row for row in doc.get(TABLE)}
	rows = []
	for item_no, item in CHECKLIST:
		old = entered.get(item_no)
		rows.append(
			{
				"item_no": item_no,
				"item": item,
				**{field: old.get(field) if old else None for field in FIELDS},
				**({"name": old.name} if old else {}),
			}
		)
	if [(r.item_no, r.item) for r in doc.get(TABLE)] == [(r["item_no"], r["item"]) for r in rows]:
		return
	doc.set(TABLE, [])
	for row in rows:
		doc.append(TABLE, row)


def _values(doc):
	if not doc:
		return []
	return [(row.item_no, cint(row.done), (row.notes or "").strip(), row.attachment or "") for row in doc.get(TABLE)]


def backfill_open_tasks():
	"""Gives the checklist to inspection tasks still open that have none."""
	names = frappe.get_all(
		"Task",
		filters={"custom_is_pre_quotation_inspection": 1, "workflow_state": ("in", [STATE_OPEN, "", None])},
		pluck="name",
	)
	added = 0
	for name in names:
		if frappe.db.exists("Task Inspection Checklist Item", {"parent": name, "parenttype": "Task"}):
			continue
		for idx, (item_no, item) in enumerate(CHECKLIST, 1):
			row = frappe.new_doc("Task Inspection Checklist Item")
			row.update({"parent": name, "parenttype": "Task", "parentfield": TABLE, "idx": idx, "item_no": item_no, "item": item})
			row.db_insert()
		added += 1
	return added
