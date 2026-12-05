// Copyright (c) 2026, DUX Digitech and contributors
// For license information, please see license.txt

frappe.ui.form.on("DUX Work Log", {
	refresh(frm) {
		frm.add_custom_button(__("Open WorkLog app"), () => {
			window.open("/worklog", "_blank");
		});
	},
});
