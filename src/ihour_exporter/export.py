from __future__ import annotations

import csv
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .client import redact_secrets
from .crypto import compact_json
from .normalize import MODEL_TYPES, apply_commits, as_float, collect_commits


def write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            flat = {}
            for field in fields:
                value = row.get(field)
                if isinstance(value, (dict, list)):
                    value = compact_json(value)
                elif isinstance(value, float) and value.is_integer():
                    value = int(value)
                flat[field] = value
            writer.writerow(flat)


def build_derived_tables(normalized: dict[str, list[dict[str, Any]]]) -> dict[str, list[dict[str, Any]]]:
    entries = normalized.get("entries", [])
    records = normalized.get("records", [])
    timelines = normalized.get("record_timelines", [])
    entry_by_id = {str(row.get("id")): row for row in entries}

    enriched_records = []
    for record in records:
        row = dict(record)
        entry_id = str(row.get("entry_id") or "")
        entry = entry_by_id.get(entry_id, {})
        row["entry_title"] = entry.get("title")
        row["entry_iconName"] = entry.get("iconName")
        row["entry_theme"] = entry.get("theme")
        enriched_records.append(row)

    daily_totals_map: dict[tuple[str, str], dict[str, Any]] = {}
    entry_totals_map: dict[str, dict[str, Any]] = {}
    for record in enriched_records:
        seconds = as_float(record.get("duration_seconds"), as_float(record.get("minute")))
        entry_id = str(record.get("entry_id") or "")
        date_iso = record.get("date_iso") or ""
        entry_title = record.get("entry_title") or entry_id
        day_key = (str(date_iso), entry_id)
        if day_key not in daily_totals_map:
            daily_totals_map[day_key] = {
                "date": date_iso,
                "entry_id": entry_id,
                "entry_title": entry_title,
                "seconds": 0.0,
                "minutes": 0.0,
                "hours": 0.0,
                "record_count": 0,
            }
        daily_totals_map[day_key]["seconds"] += seconds
        daily_totals_map[day_key]["record_count"] += 1

        if entry_id not in entry_totals_map:
            entry_totals_map[entry_id] = {
                "entry_id": entry_id,
                "entry_title": entry_title,
                "seconds": 0.0,
                "minutes": 0.0,
                "hours": 0.0,
                "record_count": 0,
            }
        entry_totals_map[entry_id]["seconds"] += seconds
        entry_totals_map[entry_id]["record_count"] += 1

    for row in list(daily_totals_map.values()) + list(entry_totals_map.values()):
        seconds = as_float(row.get("seconds"))
        row["seconds"] = round(seconds, 4)
        row["minutes"] = round(seconds / 60.0, 4)
        row["hours"] = round(seconds / 3600.0, 4)

    daily_totals = sorted(daily_totals_map.values(), key=lambda row: (str(row.get("date")), str(row.get("entry_title"))))
    entry_totals = sorted(entry_totals_map.values(), key=lambda row: (-as_float(row.get("seconds")), str(row.get("entry_title"))))
    return {
        "records_enriched": enriched_records,
        "daily_totals": daily_totals,
        "entry_totals": entry_totals,
        "record_timelines": timelines,
    }


def build_summary(
    pages: list[Any],
    commits: list[dict[str, Any]],
    normalized: dict[str, list[dict[str, Any]]],
    derived: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    commit_counts = Counter(str(commit.get("model_type") or "") for commit in commits)
    records = derived.get("records_enriched", [])
    total_seconds = sum(as_float(row.get("duration_seconds"), as_float(row.get("minute"))) for row in records)
    dates = sorted(str(row.get("date_iso")) for row in records if row.get("date_iso"))
    return {
        "exported_at_utc": datetime.now(timezone.utc).isoformat(),
        "page_count": len(pages),
        "commit_count": len(commits),
        "commit_counts_by_model_type": {
            MODEL_TYPES.get(model_type, model_type): count
            for model_type, count in sorted(commit_counts.items())
        },
        "active_counts": {name: len(rows) for name, rows in sorted(normalized.items())},
        "record_count": len(records),
        "total_seconds": round(total_seconds, 4),
        "total_minutes": round(total_seconds / 60.0, 4),
        "total_hours": round(total_seconds / 3600.0, 4),
        "first_record_date": dates[0] if dates else None,
        "last_record_date": dates[-1] if dates else None,
        "top_entries_by_hours": derived.get("entry_totals", [])[:25],
    }


def save_export(out_dir: Path, signin_response: Any | None, pages: list[Any]) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    commits = collect_commits(pages)
    normalized = apply_commits(commits)
    derived = build_derived_tables(normalized)
    summary = build_summary(pages, commits, normalized, derived)

    if signin_response is not None:
        write_json(out_dir / "signin_response_redacted.json", redact_secrets(signin_response))
    write_json(out_dir / "sync_pages_raw.json", pages)
    write_json(out_dir / "commits_raw.json", commits)
    write_json(out_dir / "summary.json", summary)

    for name, rows in normalized.items():
        write_json(out_dir / f"{name}.json", rows)
    for name, rows in derived.items():
        write_json(out_dir / f"{name}.json", rows)

    write_json(
        out_dir / "ihour_readable_export.json",
        {
            "summary": summary,
            "entries": normalized.get("entries", []),
            "records": derived.get("records_enriched", []),
            "record_timelines": derived.get("record_timelines", []),
            "daily_totals": derived.get("daily_totals", []),
            "entry_totals": derived.get("entry_totals", []),
        },
    )

    write_csv(
        out_dir / "entries.csv",
        normalized.get("entries", []),
        ["id", "title", "iconName", "startTime", "startTime_iso_utc", "paused", "planningType", "planningMinutes", "displayIndex", "theme", "allowMood"],
    )
    write_csv(
        out_dir / "records.csv",
        derived.get("records_enriched", []),
        [
            "id",
            "entry_id",
            "entry_title",
            "date",
            "date_iso",
            "minute",
            "duration_seconds",
            "duration_minutes",
            "duration_hours",
            "hours",
            "timeStamp",
            "timeStamp_iso_utc",
            "isFocus",
            "is_focus",
            "focusInterval",
            "pauseInterval",
            "leaveInterval",
            "moodType",
            "moodWord",
        ],
    )
    write_csv(
        out_dir / "record_timelines.csv",
        derived.get("record_timelines", []),
        [
            "id",
            "record_id",
            "interval",
            "type",
            "startTimestamp",
            "startTimestamp_iso_utc",
            "startTimezoneName",
            "startTimezoneOffset",
            "endTimestamp",
            "endTimestamp_iso_utc",
            "endTimezoneName",
            "endTimezoneOffset",
        ],
    )
    write_csv(out_dir / "daily_totals.csv", derived.get("daily_totals", []), ["date", "entry_id", "entry_title", "seconds", "minutes", "hours", "record_count"])
    write_csv(out_dir / "entry_totals.csv", derived.get("entry_totals", []), ["entry_id", "entry_title", "seconds", "minutes", "hours", "record_count"])
    return summary


def reprocess_sync_pages(sync_pages_path: Path, out_dir: Path) -> dict[str, Any]:
    return save_export(out_dir, None, json.loads(sync_pages_path.read_text(encoding="utf-8-sig")))
