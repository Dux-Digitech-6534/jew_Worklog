# Copyright (c) 2026, DUX Digitech and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from dux_worklog.utils import entry_hours, is_admin


class DUXWorkLog(Document):
	def validate(self):
		self.validate_unique_day()
		self.set_hours()
		if not self.flags.ignore_lock:
			self.check_lock()

	def validate_unique_day(self):
		clash = frappe.db.exists(
			"DUX Work Log",
			{"user": self.user, "log_date": self.log_date, "name": ("!=", self.name or "")},
		)
		if clash:
			frappe.throw(_("{0} already has a work log for {1}.").format(self.full_name or self.user, self.log_date))

	def set_hours(self):
		total = 0
		for row in self.items:
			row.hours = entry_hours(row.from_time, row.to_time, row.hours)
			total += flt(row.hours)
		self.total_hours = round(total, 2)

	def check_lock(self):
		"""People can change their own log only while it is a draft (or was rejected).
		Admins can always change it."""
		if self.is_new() or is_admin():
			return
		before = self.get_doc_before_save()
		if before and before.status not in ("Draft", "Rejected"):
			frappe.throw(_("This work log is locked. Ask an admin to reopen it."), frappe.PermissionError)
