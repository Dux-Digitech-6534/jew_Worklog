## DUX WorkLog

Daily work log for ERPNext / Frappe v16.

- People with the **Work Log User** role add work entries through the day at `/worklog`
  and can edit or delete them any number of times until they submit.
- At **6:00 AM** every morning (site time zone) the previous day's work is mailed to the
  recipients in **DUX Work Log Settings**. Drafts still open at 6 AM are sent automatically.
- The configured HOD receives one combined alert listing everyone who missed the previous day.
  They can fill the day in within N days (default 7) with a reason; a **Work Log Admin**
  approves or rejects it at `/worklog#requests`.
- A submitted day is locked. The person can ask for an edit; an admin reopens it.

### Install

```bash
bench --site <site> install-app dux_worklog
```

Then in **DUX Work Log Settings** set the HOD, the recipients and "Live from", and give
people the **Work Log User** / **Work Log Admin** roles.

Test the morning mail without emailing anyone else:
`dux_worklog.tasks.send_daily_digest(for_date="YYYY-MM-DD", test_recipients=["you@example.com"])`
or use **Send test mail to me** on the Team screen.
