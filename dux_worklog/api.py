"""Endpoints used by the /worklog page and the Android app.

Everything is checked here: only "Work Log User" people can write their own logs,
only "Work Log Admin" people (and Administrator) can see the team and decide requests.
"""

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, get_fullname, getdate, now_datetime

from dux_worklog import emails
from dux_worklog.utils import (
	CATEGORIES,
	WORK_STATUSES,
	admin_users,
	day_state,
	fmt_time,
	get_settings,
	is_admin,
	is_logger,
	light,
	logger_users,
	today_date,
)


# ---------------------------------------------------------------- guards
def _login():
	if frappe.session.user == "Guest":
		frappe.throw(_("Please log in."), frappe.AuthenticationError)


def _logger():
	_login()
	if not is_logger():
		frappe.throw(_("You don't have rights to add work summaries. Ask an admin."), frappe.PermissionError)


def _admin():
	_login()
	if not is_admin():
		frappe.throw(_("Only WorkLog admins can do this."), frappe.PermissionError)


# ---------------------------------------------------------------- helpers
def _get_doc(user, d):
	name = frappe.db.get_value("DUX Work Log", {"user": user, "log_date": getdate(d)}, "name")
	return frappe.get_doc("DUX Work Log", name) if name else None


def _new_doc(user, d):
	doc = frappe.new_doc("DUX Work Log")
	doc.user = user
	doc.log_date = getdate(d)
	doc.status = "Draft"
	return doc


def _save(doc):
	doc.flags.ignore_lock = True
	doc.flags.ignore_permissions = True
	if doc.is_new():
		doc.insert()
	else:
		doc.save()
	return doc


def _payload(doc):
	if not doc:
		return None
	return {
		"name": doc.name,
		"status": doc.status,
		"items": [
			{
				"name": it.name,
				"category": it.category,
				"description": it.description,
				"from_time": fmt_time(it.from_time),
				"to_time": fmt_time(it.to_time),
				"hours": flt(it.hours),
				"work_status": it.work_status,
			}
			for it in doc.items
		],
		"total_hours": flt(doc.total_hours),
		"summary": doc.summary or "",
		"plan_tomorrow": doc.plan_tomorrow or "",
		"late_reason": doc.late_reason or "",
		"is_late": cint(doc.is_late),
		"approver_comment": doc.approver_comment or "",
		"approved_by": get_fullname(doc.approved_by) if doc.approved_by else "",
		"submitted_on": str(doc.submitted_on) if doc.submitted_on else "",
		"auto_submitted": cint(doc.auto_submitted),
		"edit_count": cint(doc.edit_count),
		"edit_requested": cint(doc.edit_requested),
		"edit_request_reason": doc.edit_request_reason or "",
		"reopened": cint(doc.reopened),
		"modified": str(doc.modified),
	}


def _day(user, d):
	doc = _get_doc(user, d)
	st = day_state(user, d, light(doc))
	return {"date": str(getdate(d)), "user": user, "full_name": get_fullname(user), "state": st, "log": _payload(doc)}


def _editable_doc(d):
	user = frappe.session.user
	doc = _get_doc(user, d)
	st = day_state(user, d, light(doc))
	if not st["editable"]:
		frappe.throw(_("This day can't be changed any more ({0}).").format(st["label"]))
	return (doc or _new_doc(user, d)), st


def _notify(users, subject, doc):
	for u in set(users or []):
		if not u or u == frappe.session.user:
			continue
		try:
			frappe.get_doc(
				{
					"doctype": "Notification Log",
					"for_user": u,
					"from_user": frappe.session.user,
					"type": "Alert",
					"document_type": "DUX Work Log",
					"document_name": doc.name,
					"subject": subject,
				}
			).insert(ignore_permissions=True)
		except Exception:
			frappe.log_error(title="WorkLog notification failed")


def _recipients():
	return [r.user for r in get_settings().recipients if r.user]


def _mail_single(doc, heading, note=""):
	to = _recipients()
	if not to:
		return
	p = {
		"full_name": doc.full_name or get_fullname(doc.user),
		"status_label": "Late · approved" if doc.status == "Approved" else doc.status,
		"tone": "pending" if doc.is_late else "ok",
		"total_hours": doc.total_hours,
		"items": [it.as_dict() for it in doc.items],
		"summary": doc.summary,
		"late_reason": doc.late_reason if doc.is_late else None,
	}
	frappe.sendmail(
		recipients=to,
		subject=f"{heading} · {p['full_name']} · {emails.nice_date(doc.log_date)}",
		message=emails.single_summary_html(p, doc.log_date, heading, note),
		reference_doctype="DUX Work Log",
		reference_name=doc.name,
	)


# ---------------------------------------------------------------- everyone
@frappe.whitelist()
def bootstrap():
	_login()
	user = frappe.session.user
	s = get_settings()
	out = {
		"user": user,
		"full_name": get_fullname(user),
		"is_logger": is_logger(),
		"is_admin": is_admin(),
		"today": str(today_date()),
		"now": str(now_datetime()),
		"window": cint(s.missed_day_window) or 7,
		"live_from": str(s.live_from) if s.live_from else "",
		"categories": CATEGORIES,
		"statuses": WORK_STATUSES,
		"company": emails.company_name(),
		"recipients": [{"user": r.user, "full_name": r.full_name or get_fullname(r.user)} for r in s.recipients],
		"hod": get_fullname(s.hod_user) if s.hod_user else "",
	}
	if out["is_logger"]:
		hist = _history(user, 21)
		out["needs_action"] = [h for h in hist if h["state"]["state"] in ("missed", "rejected") and h["state"]["editable"]]
	if out["is_admin"]:
		out["pending_requests"] = frappe.db.count("DUX Work Log", {"status": "Pending Approval"}) + frappe.db.count(
			"DUX Work Log", {"edit_requested": 1}
		)
	return out


@frappe.whitelist()
def get_day(log_date=None, user=None):
	_login()
	target = user or frappe.session.user
	if target != frappe.session.user:
		_admin()
	elif not is_logger() and not is_admin():
		frappe.throw(_("You don't have rights to add work summaries."), frappe.PermissionError)
	return _day(target, getdate(log_date) if log_date else today_date())


def _history(user, days):
	s = get_settings()
	end = today_date()
	start = add_days(end, -(cint(days) - 1))
	if s.live_from and getdate(s.live_from) > start:
		start = getdate(s.live_from)
	logs = {
		str(r.log_date): r
		for r in frappe.get_all(
			"DUX Work Log",
			filters={"user": user, "log_date": ("between", [start, end])},
			fields=["name", "log_date", "status", "total_hours", "auto_submitted", "is_late", "reopened", "edit_requested", "submitted_on"],
		)
	}
	counts = {
		r.parent: r.n
		for r in frappe.db.sql(
			"""select parent, count(*) as n from `tabDUX Work Log Item`
			where parenttype='DUX Work Log' and parent in %(names)s group by parent""",
			{"names": [r.name for r in logs.values()] or [""]},
			as_dict=True,
		)
	}
	out = []
	d = end
	while d >= start:
		r = logs.get(str(d))
		lg = None
		if r:
			lg = frappe._dict(r)
			lg.n_items = counts.get(r.name, 0)
		out.append(
			{
				"date": str(d),
				"state": day_state(user, d, lg, s),
				"hours": flt(r.total_hours) if r else 0,
				"items": counts.get(r.name, 0) if r else 0,
			}
		)
		d = add_days(d, -1)
	return out


@frappe.whitelist()
def history(days=45, user=None):
	_login()
	target = user or frappe.session.user
	if target != frappe.session.user:
		_admin()
	elif not is_logger():
		frappe.throw(_("You don't have rights to add work summaries."), frappe.PermissionError)
	return {"user": target, "full_name": get_fullname(target), "days": _history(target, min(cint(days) or 45, 120))}


# ---------------------------------------------------------------- loggers
@frappe.whitelist(methods=["POST"])
def save_entry(log_date, entry):
	_logger()
	d = getdate(log_date)
	entry = frappe.parse_json(entry) or {}
	doc, st = _editable_doc(d)

	desc = (entry.get("description") or "").strip()
	if not desc:
		frappe.throw(_("Write what you worked on."))

	if entry.get("name"):
		row = next((r for r in doc.items if r.name == entry.get("name")), None)
		if not row:
			frappe.throw(_("That entry no longer exists. Refresh and try again."))
	else:
		row = doc.append("items", {})

	cat = entry.get("category") or "Other"
	row.category = cat if cat in CATEGORIES else "Other"
	row.description = desc[:3000]
	row.from_time = entry.get("from_time") or None
	row.to_time = entry.get("to_time") or None
	row.hours = max(flt(entry.get("hours")), 0)
	ws = entry.get("work_status") or "Done"
	row.work_status = ws if ws in WORK_STATUSES else "Done"

	if st["mode"] == "late":
		doc.is_late = 1
	if not doc.is_new():
		doc.edit_count = cint(doc.edit_count) + 1
	_save(doc)
	return _day(frappe.session.user, d)


@frappe.whitelist(methods=["POST"])
def delete_entry(log_date, row_name):
	_logger()
	d = getdate(log_date)
	doc, _st = _editable_doc(d)
	if doc.is_new():
		frappe.throw(_("Nothing to delete."))
	keep = [r for r in doc.items if r.name != row_name]
	if len(keep) == len(doc.items):
		frappe.throw(_("That entry no longer exists. Refresh and try again."))
	doc.set("items", keep)
	doc.edit_count = cint(doc.edit_count) + 1
	_save(doc)
	return _day(frappe.session.user, d)


@frappe.whitelist(methods=["POST"])
def save_text(log_date, summary=None, plan_tomorrow=None, late_reason=None):
	_logger()
	d = getdate(log_date)
	doc, _st = _editable_doc(d)
	if summary is not None:
		doc.summary = summary[:5000]
	if plan_tomorrow is not None:
		doc.plan_tomorrow = plan_tomorrow[:3000]
	if late_reason is not None:
		doc.late_reason = late_reason[:2000]
	_save(doc)
	return {"ok": True, "modified": str(doc.modified)}


@frappe.whitelist(methods=["POST"])
def submit_day(log_date, summary=None, plan_tomorrow=None, late_reason=None):
	_logger()
	d = getdate(log_date)
	doc, st = _editable_doc(d)
	if doc.is_new() or not doc.items:
		frappe.throw(_("Add at least one entry before submitting."))
	if summary is not None:
		doc.summary = summary[:5000]
	if plan_tomorrow is not None:
		doc.plan_tomorrow = plan_tomorrow[:3000]

	if st["mode"] == "late":
		reason = (late_reason or doc.late_reason or "").strip()
		if not reason:
			frappe.throw(_("Write why this day was missed."))
		doc.late_reason = reason[:2000]
		doc.is_late = 1
		doc.status = "Pending Approval"
		doc.submitted_on = now_datetime()
		_save(doc)
		_notify(
			[a.name for a in admin_users()],
			_("{0} filled in a missed day ({1}) — needs approval").format(doc.full_name, emails.nice_date(d)),
			doc,
		)
	elif st["mode"] == "reopened":
		doc.status = "Approved" if cint(doc.is_late) else "Submitted"
		doc.reopened = 0
		doc.submitted_on = now_datetime()
		_save(doc)
		if doc.digest_sent_on:
			_mail_single(doc, "Updated work summary", "This day was reopened by an admin and submitted again.")
	else:
		doc.status = "Submitted"
		doc.submitted_on = now_datetime()
		_save(doc)
	return _day(frappe.session.user, d)


@frappe.whitelist(methods=["POST"])
def request_edit(log_date, reason):
	_logger()
	d = getdate(log_date)
	doc = _get_doc(frappe.session.user, d)
	if not doc or doc.status not in ("Submitted", "Approved"):
		frappe.throw(_("Only a submitted day can be reopened."))
	if not (reason or "").strip():
		frappe.throw(_("Write what you need to change."))
	doc.edit_requested = 1
	doc.edit_request_reason = reason.strip()[:2000]
	_save(doc)
	_notify(
		[a.name for a in admin_users()],
		_("{0} asked to edit {1}").format(doc.full_name, emails.nice_date(d)),
		doc,
	)
	return _day(frappe.session.user, d)


# ---------------------------------------------------------------- admins
@frappe.whitelist()
def team_day(log_date=None):
	_admin()
	d = getdate(log_date) if log_date else today_date()
	people = []
	for u in logger_users():
		info = _day(u.name, d)
		info["user_image"] = u.user_image
		people.append(info)
	order = {"missed": 0, "rejected": 1, "pending": 2, "empty": 3, "draft": 4, "reopened": 5, "submitted": 6, "late_ok": 7}
	people.sort(key=lambda p: (order.get(p["state"]["state"], 9), p["full_name"] or ""))
	return {"date": str(d), "people": people}


@frappe.whitelist()
def requests():
	_admin()
	names = frappe.get_all(
		"DUX Work Log",
		filters=[["status", "=", "Pending Approval"]],
		or_filters=None,
		pluck="name",
		order_by="log_date desc",
	) + frappe.get_all("DUX Work Log", filters={"edit_requested": 1}, pluck="name", order_by="log_date desc")
	out = []
	for n in dict.fromkeys(names):
		doc = frappe.get_doc("DUX Work Log", n)
		out.append(
			{
				"kind": "late" if doc.status == "Pending Approval" else "edit",
				"date": str(doc.log_date),
				"user": doc.user,
				"full_name": doc.full_name,
				"log": _payload(doc),
			}
		)
	return out


@frappe.whitelist(methods=["POST"])
def decide(name, action, comment=None):
	_admin()
	doc = frappe.get_doc("DUX Work Log", name)
	comment = (comment or "").strip()
	me = frappe.session.user

	if action == "approve":
		if doc.status != "Pending Approval":
			frappe.throw(_("This request was already handled."))
		doc.status = "Approved"
		doc.approved_by = me
		doc.approver_comment = comment
		_save(doc)
		_notify([doc.user], _("Your filled-in day ({0}) was approved").format(emails.nice_date(doc.log_date)), doc)
		_mail_single(doc, "Late work summary", f"Filled in later and approved by {get_fullname(me)}.")
	elif action == "reject":
		if not comment:
			frappe.throw(_("Add a short comment so the person knows why."))
		if doc.status == "Pending Approval":
			doc.status = "Rejected"
		elif cint(doc.edit_requested):
			doc.edit_requested = 0
		else:
			frappe.throw(_("This request was already handled."))
		doc.approved_by = me
		doc.approver_comment = comment
		_save(doc)
		_notify([doc.user], _("Your request for {0} was rejected: {1}").format(emails.nice_date(doc.log_date), comment), doc)
	elif action == "reopen":
		if not cint(doc.edit_requested) and doc.status not in ("Submitted", "Approved"):
			frappe.throw(_("Only a submitted day can be reopened."))
		doc.status = "Draft"
		doc.reopened = 1
		doc.edit_requested = 0
		doc.approved_by = me
		doc.approver_comment = comment
		_save(doc)
		_notify([doc.user], _("{0} is reopened — make your changes and submit again").format(emails.nice_date(doc.log_date)), doc)
	else:
		frappe.throw(_("Unknown action."))
	return {"ok": True}


@frappe.whitelist(methods=["POST"])
def send_test_digest(for_date=None):
	"""Send the 6 AM mail for a day, but only to the person clicking (nothing is changed)."""
	_admin()
	from dux_worklog.tasks import send_daily_digest

	res = send_daily_digest(for_date=for_date or add_days(today_date(), -1), test_recipients=[frappe.session.user])
	if res.get("skipped"):
		return _("Nothing to send for that day ({0}).").format(res["skipped"])
	return _("Test mail sent to {0}.").format(frappe.session.user)
