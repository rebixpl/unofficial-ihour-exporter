from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def _float(value: Any) -> float:
    try:
        return float(value)
    except Exception:
        return 0.0


def analyze_export(export_dir: Path) -> dict[str, Any]:
    summary_path = export_dir / "summary.json"
    records_path = export_dir / "records.csv"
    entry_totals_path = export_dir / "entry_totals.csv"
    if not summary_path.exists() or not records_path.exists():
        raise FileNotFoundError("Expected summary.json and records.csv in the export folder.")

    summary = _read_json(summary_path)
    records = _read_csv(records_path)
    entry_totals = _read_csv(entry_totals_path) if entry_totals_path.exists() else []

    daily_hours: dict[str, float] = defaultdict(float)
    monthly_hours: dict[str, float] = defaultdict(float)
    weekday_hours: Counter[str] = Counter()
    focus_hours = 0.0
    manual_hours = 0.0
    short_count = 0
    long_count = 0

    for record in records:
        hours = _float(record.get("duration_hours") or record.get("hours"))
        date_iso = record.get("date_iso") or ""
        if date_iso:
            daily_hours[date_iso] += hours
            monthly_hours[date_iso[:7]] += hours
            try:
                weekday_hours[date.fromisoformat(date_iso).strftime("%A")] += hours
            except ValueError:
                pass
        if str(record.get("is_focus")).lower() == "true" or str(record.get("isFocus")) == "1":
            focus_hours += hours
        else:
            manual_hours += hours
        if _float(record.get("duration_minutes")) < 15:
            short_count += 1
        if hours >= 2:
            long_count += 1

    top_entries = [
        {
            "entry_title": row.get("entry_title") or row.get("entry_id"),
            "hours": round(_float(row.get("hours")), 4),
            "record_count": int(_float(row.get("record_count"))),
        }
        for row in entry_totals[:10]
    ]
    best_days = sorted(
        ({"date": key, "hours": round(value, 4)} for key, value in daily_hours.items()),
        key=lambda row: (-row["hours"], row["date"]),
    )[:10]
    monthly = [
        {"month": key, "hours": round(value, 4)}
        for key, value in sorted(monthly_hours.items())
    ]
    weekdays = [
        {"weekday": key, "hours": round(value, 4)}
        for key, value in weekday_hours.most_common()
    ]

    return {
        "export_dir": str(export_dir),
        "record_count": int(summary.get("record_count") or len(records)),
        "total_hours": round(_float(summary.get("total_hours")), 4),
        "first_record_date": summary.get("first_record_date"),
        "last_record_date": summary.get("last_record_date"),
        "active_days": len(daily_hours),
        "average_hours_per_active_day": round(sum(daily_hours.values()) / len(daily_hours), 4) if daily_hours else 0.0,
        "focus_hours": round(focus_hours, 4),
        "manual_hours": round(manual_hours, 4),
        "focus_share": round(focus_hours / (focus_hours + manual_hours), 4) if focus_hours + manual_hours else 0.0,
        "short_record_count_under_15m": short_count,
        "long_record_count_at_least_2h": long_count,
        "top_entries": top_entries,
        "best_days": best_days,
        "monthly_hours": monthly,
        "weekday_hours": weekdays,
    }


def format_analysis(analysis: dict[str, Any]) -> str:
    lines = [
        "iHour export analysis",
        f"Export folder: {analysis['export_dir']}",
        f"Records: {analysis['record_count']}",
        f"Total hours: {analysis['total_hours']}",
        f"Date range: {analysis['first_record_date']} -> {analysis['last_record_date']}",
        f"Active days: {analysis['active_days']}",
        f"Average hours per active day: {analysis['average_hours_per_active_day']}",
        "",
        "Focus split",
        f"- Focus hours: {analysis['focus_hours']} ({analysis['focus_share']:.1%})",
        f"- Manual/non-focus hours: {analysis['manual_hours']}",
        "",
        "Session shape",
        f"- Records under 15 minutes: {analysis['short_record_count_under_15m']}",
        f"- Records at least 2 hours: {analysis['long_record_count_at_least_2h']}",
        "",
        "Top entries",
    ]
    for row in analysis["top_entries"][:10]:
        lines.append(f"- {row['entry_title']}: {row['hours']}h across {row['record_count']} records")

    lines.append("")
    lines.append("Best days")
    for row in analysis["best_days"][:5]:
        lines.append(f"- {row['date']}: {row['hours']}h")

    lines.append("")
    lines.append("Monthly hours")
    for row in analysis["monthly_hours"]:
        lines.append(f"- {row['month']}: {row['hours']}h")
    return "\n".join(lines)
