"""Scheduled jobs. send_daily_digest runs every day at 06:00 (site time zone, IST)."""

import frappe
from frappe.utils import add_days, cint, get_fullname, getdate, now_datetime

from dux_worklog import emails
from dux_worklog.utils import (
	cutoff,
	get_settings,
	is_off_day,
	is_on_leave,
	logger_users,
	today_date,
)


def _person(doc, status_label, tone):
	return {
		"full_name": doc.full_name or get_fullname(doc.user),
		"status_label": status_label,
		"tone": tone,
		"total_hours": doc.total_hours,
		"items": [it.as_dict() for it in doc.items],
		"summary": doc.summary,
		"late_reason": doc.late_reason if doc.is_late else None,
	}


def send_daily_digest(for_date=None, test_recipients=None):
	"""Mail the daily digest and queue a single missed-work alert to the HOD.

	test_recipients: list of emails. When given, every mail goes only to them, subjects are
	marked [TEST] and work log records are left untouched.
	"""
	test = bool(test_recipients)
	s = frappe.get_single("DUX Work Log Settings")
	if not cint(s.enabled) and not test:
		return {"skipped": "disabled"}

	d = getdate(for_date) if for_date else add_days(today_date(), -1)
	if not test and now_datetime() < cutoff(d):
		return {"skipped": "day still open"}
	if s.live_from and d < getdate(s.live_from) and not test:
		return {"skipped": "before live date"}

	people = logger_users()
	submitted, missing, leave, off = [], [], [], []
	now = now_datetime()

	for u in people:
		name = frappe.db.get_value("DUX Work Log", {"user": u.name, "log_date": d}, "name")
		doc = frappe.get_doc("DUX Work Log", name) if name else None

		if doc and doc.items and doc.status in ("Draft", "Submitted", "Approved", "Pending Approval"):
			if doc.status == "Draft":
				label, tone = "Sent at 6 AM", "ok"
				if not test:
					doc.status = "Submitted"
					doc.auto_submitted = 1
					doc.submitted_on = now
			elif doc.status == "Pending Approval":
				label, tone = "Late · awaiting approval", "pending"
			elif doc.status == "Approved":
				label, tone = "Late · approved", "pending"
			else:
				label, tone = "Submitted", "ok"
			submitted.append(_person(doc, label, tone))
			if not test:
				doc.digest_sent_on = now
				doc.flags.ignore_lock = True
				doc.flags.ignore_permissions = True
				doc.save()
			continue

		entry = {"name": u.name, "full_name": u.full_name or u.name}
		if is_on_leave(u.name, d):
			leave.append(entry)
		elif is_off_day(u.name, d, s):
			off.append(entry)
		else:
			missing.append(entry)

	# A day off where nobody worked needs no mail.
	if not submitted and not missing:
		return {"skipped": "nothing to report", "date": str(d)}

	recipients = list(test_recipients) if test else [r.user for r in s.recipients if r.user]
	subject = f"Daily work summary · {emails.nice_date(d)} · {len(submitted)} of {len(people)} submitted"
	if test:
		subject = "[TEST] " + subject

	sent = []
	if recipients:
		frappe.sendmail(
			recipients=recipients,
			subject=subject,
			message=emails.digest_html(d, submitted, missing, leave, off, len(people), test=test),
			now=test,
			reference_doctype="DUX Work Log Settings",
			reference_name="DUX Work Log Settings",
		)
		sent.append({"to": recipients, "subject": subject})

	if cint(s.notify_defaulters) and missing and (test or s.hod_user):
		fill_by = add_days(d, cint(s.missed_day_window) or 7)
		to = list(test_recipients) if test else [s.hod_user]
		msubject = f"Missed: work summary for {emails.nice_date(d)}"
		if test:
			msubject = "[TEST] " + msubject
		frappe.sendmail(
			recipients=to,
			subject=msubject,
			message=emails.missed_html(missing, d, fill_by, test=test),
			now=test,
			reference_doctype="DUX Work Log Settings",
			reference_name="DUX Work Log Settings",
		)
		sent.append({"to": to, "cc": [], "subject": msubject})

	if not test:
		frappe.db.commit()
	return {"date": str(d), "submitted": len(submitted), "missing": len(missing), "sent": sent}
