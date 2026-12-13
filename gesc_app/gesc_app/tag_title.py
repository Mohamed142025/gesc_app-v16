"""A tag added to a document with a long title (a ToDo's description) is refused: Frappe
copies the document's title into the Tag Link, whose title holds 140 characters. The title
there is only shown in tag search, so it is shortened to fit, as plain text."""

import frappe
from frappe.utils import strip_html


def shorten_title(doc, method=None):
	if not doc.title:
		return
	limit = frappe.get_meta("Tag Link").get_field("title").length or 140
	title = " ".join(strip_html(doc.title).split())
	if len(title) > limit:
		title = title[: limit - 1].rstrip() + "…"
	doc.title = title
