# unofficial-ihour-exporter

Unofficial local exporter for iHour/iCity time-tracking data. Export your own iHour data to CSV and JSON, reprocess raw iCity sync data, and decode Android `.ihbak` backups.

This project is not affiliated with iHour, iCity, Clover, or 2q10. It is intended for exporting your own account data locally. Do not use it with accounts you do not own.

![Terminal UI running a fresh iHour sync export](docs/assets/terminal-ui-sync.png)

## What It Does

- Signs in to iHour/iCity and pulls your cloud sync data.
- Exports iHour time tracking data to AI-readable JSON and CSV files.
- Reprocesses an existing `sync_pages_raw.json` without logging in again.
- Decodes Android-style iHour `.ihbak` backup files.
- Runs a small local analysis of an export folder.

The older binary/iOS-looking `.ihbak` backup format is not supported in v1.

## Search Terms

This project may be useful if you are looking for:

- iHour export to CSV
- iHour export to JSON
- iHour backup decoder
- iHour `.ihbak` decoder
- iCity sync export
- iHour time tracking data export
- unofficial iHour data exporter

Suggested GitHub topics:

`ihour`, `icity`, `time-tracking`, `data-export`, `csv-export`, `json-export`, `backup-decoder`, `productivity`

## Install

```powershell
python -m pip install -e .
```

For tests:

```powershell
python -m pip install -e ".[test]"
python -m pytest -q
```

## Usage

Open the easy terminal menu:

```powershell
ihour-exporter
```

or:

```powershell
ihour-exporter interactive
```

The menu uses Rich for a friendlier terminal UI. Direct commands still work when you want scripting or automation.

Fetch a fresh cloud sync export:

```powershell
ihour-exporter sync --email you@example.com --out-dir .\exports\latest
```

The command prompts locally:

```text
iCity/iHour password (not echoed):
```

The auth token is kept in memory only. Do not paste passwords or tokens into chat logs, issues, or commits.

Save your login locally in Windows Credential Manager or macOS Keychain:

```powershell
ihour-exporter auth save
```

Then future syncs can use the saved login:

```powershell
ihour-exporter sync --use-saved-auth --out-dir .\exports\latest
```

You can check or delete the saved login:

```powershell
ihour-exporter auth status
ihour-exporter auth delete
```

Reprocess an existing raw sync file:

```powershell
ihour-exporter reprocess --sync-pages .\exports\latest\sync_pages_raw.json --out-dir .\exports\reprocessed
```

Decode an Android `.ihbak` export:

```powershell
ihour-exporter decode-backup .\backup.ihbak --out .\backup.json
```

Analyze an export folder:

```powershell
ihour-exporter analyze .\exports\latest
```

## Output Files

The cloud sync exporter writes:

- `summary.json`
- `ihour_readable_export.json`
- `records.csv`
- `entries.csv`
- `daily_totals.csv`
- `entry_totals.csv`
- `record_timelines.csv`
- `sync_pages_raw.json`
- `commits_raw.json`

Important: in the raw sync payload, the field named `minute` behaves like seconds. Use the cleaned fields `duration_seconds`, `duration_minutes`, and `duration_hours`.

## License

MIT.

