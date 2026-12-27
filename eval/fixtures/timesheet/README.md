# Timesheet

Turns a CSV file with working hours into one invoice for each client.

```
python -m timesheet hours.csv 2026-03              write the invoices for March
python -m timesheet hours.csv 2026-03 --upload     and send them to the accounting service
python -m timesheet hours.csv 2026-03 --mail       and mail them to the clients
```

`hours.csv` has the columns `day` (2026-03-14), `client`, `task`, `start` and `end` (09:30). `settings.toml` holds the hourly
rate and the email address of each client, and the address of the accounting service. Clients fill in `hours.csv`
together with us in a shared folder.
