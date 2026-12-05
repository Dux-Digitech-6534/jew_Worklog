app_name = "dux_worklog"
app_title = "DUX WorkLog"
app_publisher = "DUX Digitech"
app_description = "Daily work log: add entries through the day, summary mail at 6 AM next morning"
app_email = "support@duxdigitech.in"
app_license = "mit"

# The app lives at /worklog (dux_worklog/www/worklog.html) — one responsive page used on
# phones, desktops and inside the Android app. All server calls go through dux_worklog.api.

add_to_apps_screen = [
	{
		"name": "dux_worklog",
		"logo": "/assets/dux_worklog/icon-192.png",
		"title": "WorkLog",
		"route": "/worklog",
	}
]

after_install = "dux_worklog.install.after_install"
after_migrate = "dux_worklog.install.after_migrate"

# Previous day's summary goes out every morning at 6:00 (site time zone: Asia/Kolkata).
scheduler_events = {
	"cron": {
		"0 6 * * *": ["dux_worklog.tasks.send_daily_digest"],
	}
}
