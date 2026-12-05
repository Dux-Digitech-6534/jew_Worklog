"""/m — short link for phones. Sends people straight to the WorkLog page."""

import frappe

no_cache = 1


def get_context(context):
	frappe.local.flags.redirect_location = "/worklog"
	raise frappe.Redirect
