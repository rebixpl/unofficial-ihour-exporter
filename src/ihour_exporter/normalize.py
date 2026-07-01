from __future__ import annotations

import re
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

MODEL_TYPES = {
    "2001": "entries",
    "2002": "records",
    "2003": "reminds",
    "2004": "archived_achievements",
    "2005": "record_timelines",
    "2006": "focus_achievements",
    "2007": "entry_relations",
    "2008": "prizes",
}

ENTRY_FIELDS = {
    "2": "title",
    "3": "iconName",
    "4": "startTime",
    "5": "paused",
    "6": "shouldRemind",
    "7": "planningType",
    "8": "planningMinutes",
    "9": "lastTimer",
    "10": "displayIndex",
    "11": "theme",
    "12": "allowMood",
}

RECORD_FIELDS = {
    "1": "date",
    "2": "week",
    "3": "month",
    "4": "minute",
    "5": "timeStamp",
    "6": "isFocus",
    "7": "focusInterval",
    "8": "pauseInterval",
    "9": "leaveInterval",
    "10": "moodType",
    "11": "moodWord",
}

TIMELINE_FIELDS = {
    "1": "interval",
    "2": "type",
    "3": "startTimestamp",
    "4": "startTimezoneName",
    "5": "startTimezoneOffset",
    "6": "endTimestamp",
    "7": "endTimezoneName",
    "8": "endTimezoneOffset",
}

ENTRY_RELATION_FIELDS = {
    "1": "mainID",
    "2": "subID",
    "3": "timeStamp",
    "4": "id",
}

BOOL_FIELDS = {"paused", "shouldRemind", "allowMood"}


def get_from(data: Any, *keys: str, default: Any = None) -> Any:
    if not isinstance(data, dict):
        return default
    for key in keys:
        if key in data:
            return data[key]
    return default


def as_int(value: Any, default: int = 0) -> int:
    if value is None:
        return default
    try:
        return int(float(value))
    except Exception:
        return default


def as_float(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    try:
        return float(value)
    except Exception:
        return default


def first_list_value(value: Any) -> Any:
    if isinstance(value, list) and value:
        return value[0]
    return value


def coerce_bool(value: Any) -> bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"1", "true", "yes"}:
            return True
        if lowered in {"0", "false", "no"}:
            return False
    return None


def map_fields(raw: dict[str, Any], mapping: dict[str, str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    reverse = {name: name for name in mapping.values()}
    for key, value in raw.items():
        name = mapping.get(str(key)) or reverse.get(str(key)) or str(key)
        out[name] = value
    for field in BOOL_FIELDS:
        if field in out:
            out[field] = coerce_bool(out[field])
    return out


def date_iso_from_yyyymmdd(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value)
    if re.fullmatch(r"\d{8}", text):
        return f"{text[0:4]}-{text[4:6]}-{text[6:8]}"
    return None


def timestamp_iso_utc(value: Any) -> str | None:
    if value is None:
        return None
    try:
        ts = float(value)
    except Exception:
        return None
    if ts > 10_000_000_000:
        ts /= 1000.0
    try:
        return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
    except Exception:
        return None


def commit_sort_key(commit: dict[str, Any]) -> tuple[float, str]:
    return (as_float(commit.get("committed_at")), str(commit.get("commit_id") or ""))


def data_parts(commit: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    data = commit.get("data") or {}
    if not isinstance(data, dict):
        return {}, {}
    attr = data.get("a") or data.get("attribute") or data.get("mAttribute") or {}
    rel = data.get("r") or data.get("relationship") or data.get("mRelationship") or {}
    return (attr if isinstance(attr, dict) else {}, rel if isinstance(rel, dict) else {})


def normalize_commit(commit: dict[str, Any]) -> dict[str, Any]:
    model_type = str(commit.get("model_type") or commit.get("modelType") or "")
    attr, rel = data_parts(commit)
    model_id = str(commit.get("model_id") or commit.get("modelId") or get_from(commit.get("data") or {}, "id") or "")
    base: dict[str, Any] = {
        "id": model_id,
        "_model_type": model_type,
        "_model_name": MODEL_TYPES.get(model_type, model_type),
        "_commit_id": commit.get("commit_id"),
        "_commit_type": commit.get("commit_type"),
        "_committed_at": commit.get("committed_at"),
        "_committed_at_iso_utc": timestamp_iso_utc(commit.get("committed_at")),
    }

    if model_type == "2001":
        base.update(map_fields(attr, ENTRY_FIELDS))
        if "startTime" in base:
            base["startTime_iso_utc"] = timestamp_iso_utc(base["startTime"])
    elif model_type == "2002":
        base.update(map_fields(attr, RECORD_FIELDS))
        base["entry_id"] = first_list_value(get_from(rel, "1", "entryId"))
        base["record_timeline_ids"] = get_from(rel, "2", "recordTimelines", default=[])
        base["date_iso"] = date_iso_from_yyyymmdd(base.get("date"))
        base["timeStamp_iso_utc"] = timestamp_iso_utc(base.get("timeStamp"))
        duration_seconds = as_float(base.get("minute"))
        base["duration_seconds"] = round(duration_seconds, 4)
        base["duration_minutes"] = round(duration_seconds / 60.0, 4)
        base["duration_hours"] = round(duration_seconds / 3600.0, 4)
        base["hours"] = base["duration_hours"]
        if "isFocus" in base:
            base["is_focus"] = as_int(base.get("isFocus")) == 1
    elif model_type == "2005":
        base.update(map_fields(attr, TIMELINE_FIELDS))
        base["record_id"] = first_list_value(get_from(rel, "1", "record"))
        base["startTimestamp_iso_utc"] = timestamp_iso_utc(base.get("startTimestamp"))
        base["endTimestamp_iso_utc"] = timestamp_iso_utc(base.get("endTimestamp"))
    elif model_type == "2007":
        base.update(map_fields(attr, ENTRY_RELATION_FIELDS))
    else:
        base["attribute"] = attr
        base["relationship"] = rel
    return base


def collect_commits(pages: list[Any]) -> list[dict[str, Any]]:
    commits: list[dict[str, Any]] = []
    for page in pages:
        page_commits = get_from(page, "commits", default=[])
        if isinstance(page_commits, list):
            commits.extend(item for item in page_commits if isinstance(item, dict))
    return commits


def apply_commits(commits: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    state: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for commit in sorted(commits, key=commit_sort_key):
        model_type = str(commit.get("model_type") or commit.get("modelType") or "")
        normalized = normalize_commit(commit)
        model_id = normalized.get("id")
        if not model_type or not model_id:
            continue
        commit_type = str(commit.get("commit_type") or "").upper()
        if commit_type in {"DELETE", "DESTROY"}:
            state[model_type].pop(str(model_id), None)
            continue
        previous = state[model_type].get(str(model_id), {})
        state[model_type][str(model_id)] = {**previous, **normalized}

    named: dict[str, list[dict[str, Any]]] = {}
    for model_type, rows_by_id in state.items():
        name = MODEL_TYPES.get(model_type, f"model_{model_type}")
        named[name] = sorted(rows_by_id.values(), key=lambda row: str(row.get("id") or ""))
    return named
