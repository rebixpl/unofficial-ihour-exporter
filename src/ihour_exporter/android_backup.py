from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

try:
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
except Exception as exc:  # pragma: no cover - dependency import guard
    raise SystemExit(
        "Missing Python package 'cryptography'. Install it with:\n"
        "  python -m pip install cryptography\n"
        f"Original error: {exc!r}"
    )

ANDROID_BACKUP_KEY = bytes.fromhex("13017806e85543560076c4a07c5a1ac6")


class AndroidBackupError(ValueError):
    """Raised when a file is not a supported Android iHour backup."""


def decrypt_android_backup(data: bytes) -> Any:
    text = data.decode("ascii", errors="ignore")
    compact = re.sub(r"\s+", "", text)
    if not compact or len(compact) % 2:
        raise AndroidBackupError("Input is not even-length hex text; probably not an Android iHour backup.")
    if not re.fullmatch(r"[0-9a-fA-F]+", compact):
        raise AndroidBackupError("Input contains non-hex bytes; probably not an Android iHour backup.")

    encrypted = bytes.fromhex(compact)
    if len(encrypted) % 16:
        raise AndroidBackupError("Encrypted payload length is not a multiple of 16 bytes.")

    cipher = Cipher(algorithms.AES(ANDROID_BACKUP_KEY), modes.ECB())
    decryptor = cipher.decryptor()
    plain = decryptor.update(encrypted) + decryptor.finalize()
    plain = plain.rstrip(b"\x00")
    try:
        return json.loads(plain.decode("utf-8-sig"))
    except Exception as exc:
        raise AndroidBackupError("Decoded bytes were not valid Android iHour backup JSON.") from exc


def summarize_android_backup(data: Any) -> dict[str, Any]:
    summary: dict[str, Any] = {}
    if not isinstance(data, dict):
        return summary

    summary["top_level_keys"] = sorted(data.keys())
    for key, value in data.items():
        if isinstance(value, list):
            summary[f"{key}_count"] = len(value)

    entries = data.get("mEntries") or data.get("entries") or []
    if isinstance(entries, list):
        record_count = 0
        total_minutes = 0
        title_counter: Counter[str] = Counter()
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            title = str(entry.get("title") or entry.get("mTitle") or entry.get("name") or entry.get("id") or "")
            records = entry.get("records") or entry.get("mRecords") or []
            if isinstance(records, list):
                record_count += len(records)
                for record in records:
                    if isinstance(record, dict):
                        try:
                            total_minutes += int(record.get("minute") or record.get("mMinute") or 0)
                        except Exception:
                            pass
                if title:
                    title_counter[title] += len(records)
        summary["record_count_estimate"] = record_count
        summary["total_hours_estimate"] = round(total_minutes / 60.0, 4)
        summary["top_entries_by_record_count"] = title_counter.most_common(20)
    return summary


def decode_android_backup_file(backup: Path, out: Path | None = None, summary_out: Path | None = None) -> tuple[Path, Path, dict[str, Any]]:
    data = decrypt_android_backup(backup.read_bytes())
    json_out = out or backup.with_suffix(backup.suffix + ".json")
    json_out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    summary = summarize_android_backup(data)
    summary_path = summary_out or json_out.with_name(json_out.stem + "_summary.json")
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return json_out, summary_path, summary
