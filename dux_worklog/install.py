import frappe

ROLES = ("Work Log User", "Work Log Admin")


def ensure_roles():
	for role in ROLES:
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(ignore_permissions=True)


def after_install():
	ensure_roles()
	frappe.db.commit()


def after_migrate():
	ensure_roles()
