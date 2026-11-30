# Copyright (c) 2026, mohamed sayed and contributors
# For license information, please see license.txt

"""ملخص دفتر الاستاذ للعميل والمشروع: ERPNext's Customer Ledger Summary with a row for each
customer and project.

The figures are ERPNext's own (PartyLedgerSummaryReport), each ledger entry counted under its
own project, so an entry of several projects is split by its lines. What has no project is on
a row of its own for the customer: a customer's rows add up to their row in the original.

Adjustments (the expense account columns) are found for each customer as in the original,
then shared among the customer's projects on the voucher (share_adjustment).
"""

import frappe
from frappe import _, qb
from frappe.query_builder import Tuple
from frappe.query_builder.functions import IfNull
from frappe.utils import flt

from erpnext.accounts.report.customer_ledger_summary.customer_ledger_summary import PartyLedgerSummaryReport


class CustomerProjectLedgerSummary(PartyLedgerSummaryReport):
	def prepare_conditions(self, query):
		# Both of the report's ledger queries pass here: each also reads the project.
		return super().prepare_conditions(query).select(qb.DocType("GL Entry").project)

	def get_gl_entries(self):
		"""The entries' party becomes (customer, project), which the rest of the report groups by."""
		super().get_gl_entries()
		names = get_project_names({gle.project for gle in self.gl_entries if gle.project})
		for gle in self.gl_entries:
			project = gle.project or ""
			key = (gle.party, project)
			if key not in self.party_details:
				self.party_details[key] = frappe._dict(
					self.party_details[gle.party], project=project, project_name=names.get(project, "")
				)
			gle.party = key

	def get_party_adjustment_amounts(self):
		self.party_adjustment_details = {}
		self.party_adjustment_accounts = set()

		vouchers = {}
		for gle in self.gl_entries:
			if gle.is_opening != "Yes" and gle.posting_date >= self.filters.from_date:
				vouchers.setdefault((gle.voucher_type, gle.voucher_no), []).append(gle)
		if not vouchers:
			return

		others = {}
		for gle in self.get_other_entries(set(vouchers)):
			others.setdefault((gle.voucher_type, gle.voucher_no), []).append(gle)

		round_off_account = frappe.get_cached_value("Company", self.filters.company, "round_off_account")
		for voucher, entries in vouchers.items():
			self.add_voucher_adjustments(entries, others.get(voucher, []), round_off_account)

	def get_other_entries(self, vouchers):
		"""The vouchers' entries that have no party."""
		gl = qb.DocType("GL Entry")
		query = (
			qb.from_(gl)
			.select(gl.account, gl.voucher_type, gl.voucher_no, gl.debit, gl.credit)
			.where(
				(gl.docstatus < 2)
				& (gl.is_cancelled == 0)
				& (gl.posting_date.gte(self.filters.from_date))
				& (gl.posting_date.lte(self.filters.to_date))
				& (Tuple((gl.voucher_type, gl.voucher_no)).isin(vouchers))
				& (IfNull(gl.party, "") == "")
			)
		)
		return self.prepare_conditions(query).run(as_dict=True)

	def add_voucher_adjustments(self, entries, others, round_off_account):
		parties = {}  # (customer, project): credited, less debited
		for gle in entries:
			parties[gle.party] = parties.get(gle.party, 0) + flt(gle.credit) - flt(gle.debit)

		accounts = {}  # account: {project: debited, less credited}
		has_irrelevant_entry = False
		for gle in others:
			if gle.account == round_off_account:
				continue
			if frappe.get_cached_value("Account", gle.account, "account_type") == "Expense Account":
				projects = accounts.setdefault(gle.account, {})
				project = gle.project or ""
				projects[project] = projects.get(project, 0) + flt(gle.debit) - flt(gle.credit)
			else:
				has_irrelevant_entry = True

		if not (parties and accounts):
			return
		if len({customer for customer, _project in parties}) == 1:
			for account, projects in accounts.items():
				for key, amount in share_adjustment(projects, parties).items():
					self.add_adjustment(key, account, amount)
		elif len(accounts) == 1 and not has_irrelevant_entry:
			account = next(iter(accounts))
			for key, amount in parties.items():
				self.add_adjustment(key, account, amount)

	def add_adjustment(self, key, account, amount):
		self.party_adjustment_accounts.add(account)
		details = self.party_adjustment_details.setdefault(key, {})
		details[account] = details.get(account, 0) + amount

	def get_columns(self):
		columns = super().get_columns()
		position = next(i for i, column in enumerate(columns) if column["fieldname"] == "customer_group")
		columns[position:position] = [
			{
				"label": _("Project"),
				"fieldname": "project",
				"fieldtype": "Link",
				"options": "Project",
				"width": 120,
			},
			{
				"label": _("Project Name"),
				"fieldname": "project_name",
				"fieldtype": "Data",
				"width": 250,
			},
		]
		return columns

	def get_data(self):
		"""A customer's projects together, what has no project last."""
		return sorted(super().get_data(), key=lambda row: (row.party, not row.project, row.project))


def share_adjustment(projects, parties):
	"""One account's adjustment among a customer's projects on the voucher: {key: amount}.

	A line of one of those projects is that project's. The rest is shared by what each
	project was credited; if none was, the first one takes it. Nothing is lost to rounding.
	"""
	by_project = {key[1]: key for key in parties}
	shares = {}
	rest = 0
	for project, amount in projects.items():
		if project in by_project:
			shares[by_project[project]] = amount
		else:
			rest += amount
	if not rest:
		return shares

	weights = {key: credited for key, credited in parties.items() if credited > 0} or {next(iter(parties)): 1}
	total = sum(weights.values())
	left = rest
	for i, (key, weight) in enumerate(weights.items(), 1):
		part = left if i == len(weights) else flt(rest * weight / total, 2)
		shares[key] = shares.get(key, 0) + part
		left -= part
	return shares


def get_project_names(projects):
	if not projects:
		return {}
	return dict(
		frappe.get_all(
			"Project", filters={"name": ("in", list(projects))}, fields=["name", "project_name"], as_list=True
		)
	)


def execute(filters=None):
	return CustomerProjectLedgerSummary(filters).run(
		{"party_type": "Customer", "naming_by": ["Selling Settings", "cust_master_name"]}
	)
