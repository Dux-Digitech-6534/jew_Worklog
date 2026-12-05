"""Email bodies for DUX WorkLog. Plain inline-styled HTML so they render in Gmail/Outlook."""

import frappe
from frappe.utils import escape_html, flt, get_url, getdate

from dux_worklog.utils import fmt_time

INK = "#1A2030"
INK2 = "#586273"
MUTED = "#8A93A3"
LINE = "#E7E9EE"
IRIS = "#5C4DE6"
CYAN = "#0E9C8B"
TONES = {
	"ok": ("#15916A", "rgba(21,145,106,.10)"),
	"pending": ("#B0741A", "rgba(176,116,26,.11)"),
	"err": ("#C8475E", "rgba(200,71,94,.09)"),
	"iris": ("#5C4DE6", "rgba(92,77,230,.10)"),
	"muted": ("#8A93A3", "#F0F1F5"),
}
FONT = "font-family:-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;"
MONO = "font-family:'SFMono-Regular',Consolas,'Liberation Mono',Menlo,monospace;"


def company_name():
	return frappe.defaults.get_global_default("company") or frappe.db.get_value("Company", {}, "name") or "WorkLog"


def nice_date(d):
	return getdate(d).strftime("%a, %d %b %Y")


def _txt(s):
	return escape_html(s or "").replace("\n", "<br>")


def chip(text, tone="muted"):
	fg, bg = TONES.get(tone, TONES["muted"])
	return (
		f'<span style="display:inline-block;padding:2px 9px;border-radius:999px;font-size:11px;font-weight:600;'
		f'color:{fg};background:{bg};white-space:nowrap">{escape_html(text)}</span>'
	)


def button(label, href):
	return (
		f'<a href="{href}" style="display:inline-block;background:{IRIS};color:#ffffff;text-decoration:none;'
		f'padding:10px 20px;border-radius:999px;font-weight:600;font-size:13.5px">{escape_html(label)}</a>'
	)


def shell(title, subtitle, body, test=False):
	banner = ""
	if test:
		banner = (
			f'<div style="background:#FFF6E5;color:#8A5A10;padding:10px 16px;border-radius:10px;font-size:12.5px;margin-bottom:14px">'
			"<b>Test mail.</b> Sent only to you to check the layout. The real mail goes to the configured recipients at 6:00 AM.</div>"
		)
	return f"""
<div style="background:#F3F4F7;padding:24px 12px;{FONT}color:{INK}">
 <div style="max-width:680px;margin:0 auto">
  {banner}
  <div style="background:#ffffff;border:1px solid {LINE};border-radius:16px;overflow:hidden">
   <div style="height:4px;background:linear-gradient(90deg,#5C4DE6,#4F9FD8 55%,#0E9C8B)"></div>
   <div style="padding:22px 24px 6px">
    <div style="font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:{MUTED};font-weight:600">{escape_html(company_name())} · WorkLog</div>
    <div style="font-size:22px;font-weight:700;letter-spacing:-.02em;margin-top:6px">{title}</div>
    <div style="font-size:13.5px;color:{INK2};margin-top:4px">{subtitle}</div>
   </div>
   <div style="padding:10px 24px 24px">{body}</div>
   <div style="padding:14px 24px;border-top:1px solid {LINE};background:#FAFAFC;font-size:11.5px;color:{MUTED}">
    Sent automatically by WorkLog · Powered by DUX Digitech
   </div>
  </div>
 </div>
</div>"""


def entries_table(items):
	rows = []
	for it in items:
		t = ""
		if it.get("from_time") and it.get("to_time"):
			t = f"{fmt_time(it.get('from_time'))}–{fmt_time(it.get('to_time'))}"
		tone = {"Done": "ok", "In Progress": "pending", "Blocked": "err"}.get(it.get("work_status"), "muted")
		rows.append(
			f'<tr>'
			f'<td style="padding:8px 10px;border-bottom:1px solid {LINE};font-size:13px;vertical-align:top">{_txt(it.get("description"))}'
			f'<div style="font-size:11.5px;color:{MUTED};margin-top:2px">{escape_html(it.get("category") or "")}{(" · " + t) if t else ""}</div></td>'
			f'<td style="padding:8px 10px;border-bottom:1px solid {LINE};font-size:13px;{MONO}color:{CYAN};text-align:right;vertical-align:top;white-space:nowrap">{flt(it.get("hours")):.1f} h</td>'
			f'<td style="padding:8px 10px;border-bottom:1px solid {LINE};vertical-align:top;text-align:right">{chip(it.get("work_status") or "", tone)}</td>'
			f"</tr>"
		)
	return (
		f'<table role="presentation" cellspacing="0" cellpadding="0" style="width:100%;border-collapse:collapse;border:1px solid {LINE};border-radius:12px">'
		+ "".join(rows)
		+ "</table>"
	)


def person_block(p):
	"""p: dict(full_name, status_label, tone, total_hours, items, summary, late_reason)"""
	extra = ""
	if p.get("summary"):
		extra += f'<div style="font-size:13px;margin-top:10px"><b>Summary:</b> {_txt(p.get("summary"))}</div>'
	if p.get("late_reason"):
		extra += f'<div style="font-size:13px;margin-top:6px;color:{INK2}"><b>Reason for late fill:</b> {_txt(p.get("late_reason"))}</div>'
	return f"""
<div style="margin-top:18px;padding-top:16px;border-top:1px solid {LINE}">
 <table role="presentation" style="width:100%;border-collapse:collapse"><tr>
  <td style="font-size:15px;font-weight:700">{escape_html(p.get("full_name"))}</td>
  <td style="text-align:right;white-space:nowrap">{chip(p.get("status_label"), p.get("tone"))}
   <span style="{MONO}color:{CYAN};font-size:13px;font-weight:600;margin-left:8px">{flt(p.get("total_hours")):.1f} h</span></td>
 </tr></table>
 <div style="margin-top:10px">{entries_table(p.get("items") or [])}</div>
 {extra}
</div>"""


def digest_html(d, submitted, missing, leave, off, total_people, test=False):
	hours = sum(flt(p.get("total_hours")) for p in submitted)
	kpis = f"""
<table role="presentation" style="width:100%;border-collapse:separate;border-spacing:8px 0;margin:8px -8px 4px"><tr>
 <td style="background:#FAFAFC;border:1px solid {LINE};border-radius:12px;padding:12px">
  <div style="font-size:10.5px;letter-spacing:.08em;text-transform:uppercase;color:{MUTED};font-weight:600">Submitted</div>
  <div style="{MONO}font-size:22px;font-weight:700;color:{CYAN}">{len(submitted)}<span style="font-size:13px;color:{MUTED}"> / {total_people}</span></div></td>
 <td style="background:#FAFAFC;border:1px solid {LINE};border-radius:12px;padding:12px">
  <div style="font-size:10.5px;letter-spacing:.08em;text-transform:uppercase;color:{MUTED};font-weight:600">Hours logged</div>
  <div style="{MONO}font-size:22px;font-weight:700;color:{CYAN}">{hours:.1f}</div></td>
 <td style="background:#FAFAFC;border:1px solid {LINE};border-radius:12px;padding:12px">
  <div style="font-size:10.5px;letter-spacing:.08em;text-transform:uppercase;color:{MUTED};font-weight:600">Missed</div>
  <div style="{MONO}font-size:22px;font-weight:700;color:{"#C8475E" if missing else CYAN}">{len(missing)}</div></td>
</tr></table>"""

	miss_html = ""
	if missing:
		names = "".join(
			f'<li style="margin:4px 0">{escape_html(m["full_name"])} <span style="color:{MUTED}">— no entries</span></li>' for m in missing
		)
		miss_html = (
			f'<div style="margin-top:18px;padding:14px 16px;border-radius:12px;background:rgba(200,71,94,.07)">'
			f'<div style="font-weight:700;color:#C8475E;font-size:13.5px">Did not submit</div>'
			f'<ul style="margin:8px 0 0;padding-left:18px;font-size:13px;color:{INK}">{names}</ul>'
			f'<div style="font-size:12px;color:{INK2};margin-top:8px">They can still fill the day in with a reason (admin approval needed).</div></div>'
		)
	other = ""
	if leave or off:
		bits = [f"{escape_html(x['full_name'])} (on leave)" for x in leave] + [f"{escape_html(x['full_name'])} (day off)" for x in off]
		other = f'<div style="font-size:12.5px;color:{INK2};margin-top:12px">Not expected: {", ".join(bits)}</div>'

	people = "".join(person_block(p) for p in submitted) or (
		f'<div style="margin-top:18px;font-size:13.5px;color:{INK2}">Nobody logged work for this day.</div>'
	)
	body = kpis + miss_html + other + people + f'<div style="margin-top:22px">{button("Open WorkLog", get_url("/worklog"))}</div>'
	return shell("Daily work summary", nice_date(d), body, test)


def missed_html(missing, d, fill_by, test=False):
	names = "".join(
		f'<li style="margin:4px 0">{escape_html(person["full_name"])}</li>' for person in missing
	)
	body = f"""
<div style="padding:12px 14px;border-radius:12px;background:rgba(200,71,94,.07);color:#8E2C3F;font-size:13.5px">
 No work entries were received for <b>{nice_date(d)}</b> from the following:
 <ul style="margin:8px 0 0;padding-left:18px">{names}</ul>
</div>
<p style="font-size:13.5px;line-height:1.6;margin:14px 0">Employees can fill in the missed day by <b>{nice_date(fill_by)}</b>.
They need to include their work entries and a short reason for admin approval.</p>
{button("Open WorkLog", get_url("/worklog"))}
"""
	return shell("Missed: work summary", nice_date(d), body, test)


def single_summary_html(p, d, heading, note=""):
	body = (f'<p style="font-size:13.5px;color:{INK2};margin:6px 0 0">{escape_html(note)}</p>' if note else "") + person_block(p)
	body += f'<div style="margin-top:22px">{button("Open WorkLog", get_url("/worklog"))}</div>'
	return shell(heading, f"{escape_html(p.get('full_name'))} · {nice_date(d)}", body)
