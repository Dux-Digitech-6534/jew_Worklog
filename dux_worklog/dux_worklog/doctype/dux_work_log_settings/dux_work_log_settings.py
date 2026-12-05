# Copyright (c) 2026, DUX Digitech and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class DUXWorkLogSettings(Document):
	def validate(self):
		seen = set()
		for row in self.recipients:
			if row.user in seen:
				frappe.throw(_("{0} is listed twice in recipients.").format(row.user))
			seen.add(row.user)
