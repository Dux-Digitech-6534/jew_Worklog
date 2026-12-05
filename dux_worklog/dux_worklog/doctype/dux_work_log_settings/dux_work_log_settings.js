// Copyright (c) 2026, DUX Digitech and contributors
// For license information, please see license.txt

frappe.ui.form.on("DUX Work Log Settings", {
	refresh(frm) {
		frm.add_custom_button(__("Send test mail to me"), () => {
			frappe.prompt(
				{ fieldname: "for_date", fieldtype: "Date", label: __("Day to summarise"), default: frappe.datetime.add_days(frappe.datetime.get_today(), -1), reqd: 1 },
				(v) => {
					frappe.call({
						method: "dux_worklog.api.send_test_digest",
						args: { for_date: v.for_date },
						freeze: true,
						callback: (r) => frappe.msgprint(r.message || __("Sent")),
					});
				},
				__("Test daily mail"),
				__("Send")
			);
		});
		frm.add_custom_button(__("Open WorkLog app"), () => window.open("/worklog", "_blank"));
	},
});
