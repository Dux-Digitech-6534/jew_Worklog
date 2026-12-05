import frappe
from frappe.utils import get_fullname

no_cache = 1


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=/worklog"
		raise frappe.Redirect
	context.no_cache = 1
	context.csrf_token = frappe.sessions.get_csrf_token()
	context.full_name = get_fullname(frappe.session.user)
	context.is_system_user = frappe.db.get_value("User", frappe.session.user, "user_type") == "System User"
	return context
