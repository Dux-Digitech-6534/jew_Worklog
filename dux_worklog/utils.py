"""Shared rules for DUX WorkLog: who may do what, and what state a day is in."""

import datetime

import frappe
from frappe.utils import add_days, cint, flt, get_datetime, getdate, now_datetime, nowdate

USER_ROLE = "Work Log User"
ADMIN_ROLE = "Work Log Admin"
CUTOFF_HOUR = 6  # a day's entries stay open until 6:00 AM the next morning

CATEGORIES = [
	"ERP Support",
	"Development",
	"Server / IT",
	"Network",
	"Meeting",
	"Support",
	"Documentation",
	"Training",
	"Site Visit",
	"Other",
]
WORK_STATUSES = ["Done", "In Progress", "Blocked"]


# ---------------------------------------------------------------- roles
def roles(user=None):
	return set(frappe.get_roles(user or frappe.session.user))


def is_admin(user=None):
	user = user or frappe.session.user
	return user == "Administrator" or ADMIN_ROLE in roles(user)


def is_logger(user=None):
	return USER_ROLE in roles(user)


def users_with_role(role):
	names = frappe.get_all("Has Role", filters={"role": role, "parenttype": "User"}, pluck="parent")
	if not names:
		return []
	return frappe.get_all(
		"User",
		filters={"name": ("in", list(set(names))), "enabled": 1},
		fields=["name", "full_name", "user_image"],
		order_by="full_name asc",
	)


def logger_users():
	return users_with_role(USER_ROLE)


def admin_users():
	return users_with_role(ADMIN_ROLE)


# ---------------------------------------------------------------- time
def today_date():
	return getdate(nowdate())


def cutoff(log_date):
	return get_datetime(f"{add_days(getdate(log_date), 1)} {CUTOFF_HOUR:02d}:00:00")


def _seconds(t):
	if t in (None, ""):
		return None
	if isinstance(t, datetime.timedelta):
		return t.total_seconds()
	if isinstance(t, datetime.time):
		return t.hour * 3600 + t.minute * 60 + t.second
	parts = str(t).strip().split(":")
	try:
		h = int(parts[0])
		m = int(parts[1]) if len(parts) > 1 else 0
		s = float(parts[2]) if len(parts) > 2 else 0
	except ValueError:
		return None
	return h * 3600 + m * 60 + s


def entry_hours(from_time, to_time, hours=None):
	a, b = _seconds(from_time), _seconds(to_time)
	if a is not None and b is not None and a != b:
		diff = b - a
		if diff < 0:
			diff += 24 * 3600
		return round(diff / 3600, 2)
	return round(max(flt(hours), 0), 2)


def fmt_time(t):
	s = _seconds(t)
	if s is None:
		return ""
	h, m = int(s // 3600) % 24, int((s % 3600) // 60)
	return f"{h:02d}:{m:02d}"


# ---------------------------------------------------------------- settings
def get_settings():
	return frappe.get_cached_doc("DUX Work Log Settings")


def live_from():
	s = get_settings()
	return getdate(s.live_from) if s.live_from else None


def is_off_day(user, d, settings=None):
	s = settings or get_settings()
	d = getdate(d)
	if cint(s.skip_sundays) and d.weekday() == 6:
		return True
	try:
		emp = frappe.db.get_value("Employee", {"user_id": user, "status": "Active"}, ["holiday_list", "company"], as_dict=True)
		hl = (emp and emp.holiday_list) or (emp and frappe.db.get_value("Company", emp.company, "default_holiday_list"))
		if hl and frappe.db.exists("Holiday", {"parent": hl, "holiday_date": d}):
			return True
	except Exception:
		pass
	return False


def is_on_leave(user, d):
	try:
		emp = frappe.db.get_value("Employee", {"user_id": user, "status": "Active"}, "name")
		if not emp:
			return False
		if frappe.db.exists(
			"Leave Application",
			{"employee": emp, "docstatus": 1, "status": "Approved", "from_date": ("<=", d), "to_date": (">=", d)},
		):
			return True
		if frappe.db.exists("Attendance", {"employee": emp, "docstatus": 1, "attendance_date": d, "status": "On Leave"}):
			return True
	except Exception:
		pass
	return False


# ---------------------------------------------------------------- day state
def light(doc):
	"""Small dict describing a saved log (or None)."""
	if not doc:
		return None
	return frappe._dict(
		name=doc.name,
		status=doc.status,
		n_items=len(doc.items),
		total_hours=flt(doc.total_hours),
		submitted_on=doc.submitted_on,
		auto_submitted=cint(doc.auto_submitted),
		is_late=cint(doc.is_late),
		reopened=cint(doc.reopened),
		edit_requested=cint(doc.edit_requested),
	)


def day_state(user, d, log=None, settings=None):
	"""Return what a day looks like for one person and whether they can still change it.

	mode: "open" (normal editing), "late" (filling a missed day, needs approval),
	      "reopened" (admin reopened a submitted log) or None (read-only).
	"""
	s = settings or get_settings()
	d = getdate(d)
	today = today_date()
	window = cint(s.missed_day_window) or 7
	start = getdate(s.live_from) if s.live_from else None
	closed = now_datetime() >= cutoff(d)
	fill_by = add_days(d, window)

	def out(state, label, tone, mode=None, note=""):
		return {
			"state": state,
			"label": label,
			"tone": tone,
			"mode": mode,
			"editable": bool(mode),
			"note": note,
			"closes_at": str(cutoff(d)),
			"fill_by": str(fill_by),
		}

	if d > today:
		return out("future", "Upcoming", "muted")

	if log:
		if log.status == "Submitted":
			label = "Sent at 6 AM" if log.auto_submitted else "Submitted"
			return out("submitted", label, "ok", note="Locked. Use Request edit to change it.")
		if log.status == "Pending Approval":
			return out("pending", "Waiting for approval", "pending", note="An admin will approve or reject it.")
		if log.status == "Approved":
			return out("late_ok", "Late · approved", "pending")
		if log.status == "Rejected":
			if today <= fill_by:
				return out("rejected", "Rejected", "err", "late", "You can fix it and send again.")
			return out("rejected", "Rejected", "err")
		# Draft
		if log.reopened:
			return out("reopened", "Reopened", "iris", "reopened", "An admin reopened this day. Make your changes and submit again.")
		n_items = cint(log.get("n_items"))
		if not closed:
			if n_items:
				return out("draft", "Draft", "muted", "open", "Edit as many times as you like until you submit.")
			return out("empty", "Not started", "muted", "open")
		if n_items:
			# closed but the 6 AM job has not picked it up yet
			if today <= fill_by:
				return out("missed", "Not submitted", "err", "late", "Send it with a reason. An admin approves it.")
			return out("missed", "Missed", "err")

	if not closed:
		return out("empty", "Not started", "muted", "open")
	if start and d < start:
		return out("before", "Before go-live", "muted")
	if is_on_leave(user, d):
		return out("leave", "On leave", "iris")
	if is_off_day(user, d, s):
		return out("off", "Day off", "muted")
	if today <= fill_by:
		return out("missed", "Missed", "err", "late", "Fill it in with a reason. An admin approves it.")
	return out("missed", "Missed", "err")
