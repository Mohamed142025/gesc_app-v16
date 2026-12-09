"""Quotation fields read by the GESC quotation print formats.

On each item: an alternative name printed in place of the item's name, notes printed under
its description, and whether it is grouped with the items of the same title in the grouped
print format. On the quotation: the customer's name as printed; left empty, the customer is
not printed. Which attachments are printed, and the item each belongs to, are on the
Quotation Attachment rows; an item's extra files (beyond its main custom_attachment) are
rows linked to its item and to its row (custom_row_key).
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

MODULE = "Gesc App"


def setup():
	create_custom_fields(
		{
			"Quotation": [
				{
					"fieldname": "custom_print_customer_name",
					"label": "اسم العميل في الطباعة",
					"fieldtype": "Data",
					"insert_after": "custom_submitted_to",
					"description": "فارغ = لا يُطبع العميل.",
					"module": MODULE,
				},
			],
			"Quotation Item": [
				# Ties the item's extra files (Quotation Attachment rows, row_key) to this row,
				# also when the same item is quoted twice. Kept on amendment.
				{
					"fieldname": "custom_row_key",
					"label": "Item Row Key",
					"fieldtype": "Data",
					"insert_after": "custom_attachment",
					"hidden": 1,
					"read_only": 1,
					"print_hide": 1,
					"report_hide": 1,
					"module": MODULE,
				},
				{
					"fieldname": "custom_alternative_item_name",
					"label": "الاسم البديل للصنف",
					"fieldtype": "Data",
					"insert_after": "custom_attachment",
					"description": "يُطبع مكان اسم الصنف. اتركه فارغاً فيُطبع اسم الصنف.",
					"module": MODULE,
				},
				{
					"fieldname": "custom_group_in_print",
					"label": "تجميع في الطباعة",
					"fieldtype": "Check",
					"insert_after": "custom_alternative_item_name",
					"description": "في نموذج الطباعة المجمّع: يُطبع تحت عنوان واحد مع البنود المعلَّمة التي لها نفس الاسم.",
					"module": MODULE,
				},
				{
					"fieldname": "custom_item_notes",
					"label": "ملاحظات",
					"fieldtype": "Text Editor",
					"insert_after": "description",
					"description": "تُطبع تحت توصيف البند.",
					"module": MODULE,
				},
			],
		},
		update=True,
	)
	# The quotation's head in three even columns: the party | the dates and the CRM deal |
	# the order type, "مقدمة الى" and the printed customer name (fixtures place "مقدمة الى").
	# The CRM deal field comes from the Frappe CRM integration; it is only moved here.
	if frappe.db.exists("Custom Field", "Quotation-crm_deal"):
		frappe.db.set_value("Custom Field", "Quotation-crm_deal", "insert_after", "valid_till")
		frappe.clear_cache(doctype="Quotation")
	set_item_grid_columns()


# The quotation's items grid shows the same columns as its proposals' (Quotation Option Item):
# field and width, in this order (the grid has 10 width units).
ITEM_GRID = (
	("item_code", 2),
	("custom_alternative_item_name", 1),
	("custom_group_in_print", 1),
	("custom_attachment", 1),
	("uom", 1),
	("qty", 1),
	("rate", 1),
	("amount", 2),
)


def set_item_grid_columns():
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	changed = False
	meta = frappe.get_meta("Quotation Item")
	for fieldname, columns in ITEM_GRID:
		field = meta.get_field(fieldname)
		if not field:
			continue
		for prop, value in (("in_list_view", 1), ("columns", columns)):
			if frappe.utils.cint(field.get(prop)) != value:
				make_property_setter(
					"Quotation Item", fieldname, prop, value, "Int" if prop == "columns" else "Check",
					validate_fields_for_doctype=False,
				)
				changed = True
	if changed:
		frappe.clear_cache(doctype="Quotation Item")
		frappe.clear_cache(doctype="Quotation")
