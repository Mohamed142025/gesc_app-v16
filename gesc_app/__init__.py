__version__ = "0.0.1"


def patch_sales_order_analysis_report():
	"""Add Project filtering to ERPNext's Sales Order Analysis report (Script Report) without editing core."""
	try:
		from erpnext.selling.report.sales_order_analysis import sales_order_analysis
	except Exception:
		return

	if getattr(sales_order_analysis, "__gesc_project_filter_patched__", False):
		return

	# In v16.61+, get_conditions doesn't exist; patch get_data instead if project filter is needed
	if not hasattr(sales_order_analysis, 'get_conditions'):
		# Project filtering would need to be integrated into get_data/get_permitted_sales_orders
		# For now, skip the patch as the new query builder approach handles it differently
		sales_order_analysis.__gesc_project_filter_patched__ = True
		return

	original_get_conditions = sales_order_analysis.get_conditions

	def get_conditions(filters):
		conditions = original_get_conditions(filters)
		if filters.get("project"):
			conditions += " and so.project = %(project)s"
		return conditions

	sales_order_analysis.get_conditions = get_conditions
	sales_order_analysis.__gesc_project_filter_patched__ = True


patch_sales_order_analysis_report()


def patch_trial_balance_for_party():
	"""ERPNext's Trial Balance for Party nets a party's opening into one column. Its
	"show_opening_both_sides" checkbox (public/js/trial_balance_for_party.js) shows the debit
	and the credit instead, without editing core. The closing is the net either way."""
	try:
		from erpnext.accounts.report.trial_balance_for_party import trial_balance_for_party
	except Exception:
		return

	if getattr(trial_balance_for_party, "__gesc_gross_opening_patched__", False):
		return

	original_get_opening_balances = trial_balance_for_party.get_opening_balances

	def get_opening_balances(filters, account_filter=None):
		if not filters.get("show_opening_both_sides"):
			return original_get_opening_balances(filters, account_filter)

		import frappe
		from frappe.query_builder.functions import Sum

		gl_entry = frappe.qb.DocType("GL Entry")
		query = (
			frappe.qb.from_(gl_entry)
			.select(gl_entry.party, Sum(gl_entry.debit).as_("debit"), Sum(gl_entry.credit).as_("credit"))
			.where(
				(gl_entry.company == filters.company)
				& (gl_entry.is_cancelled == 0)
				& (gl_entry.party_type == filters.party_type)
				& (gl_entry.party != "")
				& (
					(gl_entry.posting_date < filters.from_date)
					| ((gl_entry.is_opening == "Yes") & (gl_entry.posting_date <= filters.to_date))
				)
			)
			.groupby(gl_entry.party)
		)
		if account_filter:
			query = query.where(gl_entry.account.isin(account_filter))
		return frappe._dict({row.party: [row.debit, row.credit] for row in query.run(as_dict=True)})

	trial_balance_for_party.get_opening_balances = get_opening_balances
	trial_balance_for_party.__gesc_gross_opening_patched__ = True


patch_trial_balance_for_party()


def patch_item_search():
	"""Item search that forgives Arabic spelling (gesc_app.gesc_app.item_search)."""
	try:
		from gesc_app.gesc_app import item_search
	except Exception:
		return
	item_search.patch()


patch_item_search()


def patch_frappe_compat():
	"""Two gaps in this frappe version that ms_hrms runs into, closed without editing either app.

	- `frappe.N_`: newer ms_hrms does `from frappe import N_` (mark a string for translation and
	  translate it later, in the recipient's language). This frappe has no N_, so provide the
	  standard no-op: it returns the string untranslated.
	- `follow_document` is typed `doc_name: str`, but autoincrement doctypes (PWA Notification)
	  have int names, so inserting one as a user with "Follow documents I create" raised a type
	  error and the notification was lost. Pass the name as text.
	"""
	import frappe

	if not hasattr(frappe, "N_"):

		def N_(message):
			return message

		frappe.N_ = N_

	try:
		from frappe.desk.form import document_follow
	except Exception:
		return
	original = document_follow.follow_document
	if getattr(original, "__gesc_str_name__", False):
		return

	def follow_document(doctype, doc_name, user):
		return original(doctype, str(doc_name) if doc_name is not None else doc_name, user)

	follow_document.__gesc_str_name__ = True
	document_follow.follow_document = follow_document
	for path in ("frappe.model.document", "frappe.share", "frappe.desk.like", "frappe.desk.form.utils"):
		try:
			module = __import__(path, fromlist=["follow_document"])
		except Exception:
			continue
		if getattr(module, "follow_document", None) is original:
			module.follow_document = follow_document


patch_frappe_compat()
