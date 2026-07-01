import csv
import json

from ihour_exporter.export import save_export


def test_save_export_reprocesses_sync_pages_into_clean_files(tmp_path):
    pages = [
        {
            "commits": [
                {
                    "model_type": "2001",
                    "model_id": "entry-1",
                    "commit_id": "commit-1",
                    "commit_type": "UPDATE",
                    "committed_at": 1_770_000_000,
                    "data": {
                        "a": {
                            "2": "Deep Work",
                            "3": "code",
                            "11": "#123456",
                        },
                        "r": {},
                    },
                },
                {
                    "model_type": "2002",
                    "model_id": "record-1",
                    "commit_id": "commit-2",
                    "commit_type": "UPDATE",
                    "committed_at": 1_770_000_001,
                    "data": {
                        "a": {
                            "1": 20260702,
                            "4": 5400,
                            "5": 1_770_000_001,
                            "6": 1,
                        },
                        "r": {
                            "1": ["entry-1"],
                            "2": [],
                        },
                    },
                },
            ],
            "next_page": None,
        }
    ]

    summary = save_export(tmp_path, None, pages)

    assert summary["record_count"] == 1
    assert summary["total_seconds"] == 5400
    assert summary["total_hours"] == 1.5
    assert summary["first_record_date"] == "2026-07-02"
    assert summary["last_record_date"] == "2026-07-02"

    readable = json.loads((tmp_path / "ihour_readable_export.json").read_text(encoding="utf-8"))
    assert readable["records"][0]["entry_title"] == "Deep Work"
    assert readable["records"][0]["duration_hours"] == 1.5

    with (tmp_path / "records.csv").open(encoding="utf-8-sig", newline="") as fh:
        records = list(csv.DictReader(fh))
    assert records[0]["entry_title"] == "Deep Work"
    assert records[0]["duration_seconds"] == "5400"


def test_save_export_applies_delete_commits(tmp_path):
    pages = [
        {
            "commits": [
                {
                    "model_type": "2002",
                    "model_id": "record-1",
                    "commit_id": "commit-1",
                    "commit_type": "UPDATE",
                    "committed_at": 1,
                    "data": {"a": {"1": 20260702, "4": 60}, "r": {}},
                },
                {
                    "model_type": "2002",
                    "model_id": "record-1",
                    "commit_id": "commit-2",
                    "commit_type": "DELETE",
                    "committed_at": 2,
                    "data": {"a": {}, "r": {}},
                },
            ]
        }
    ]

    summary = save_export(tmp_path, None, pages)

    assert summary["record_count"] == 0
    assert summary["total_hours"] == 0
