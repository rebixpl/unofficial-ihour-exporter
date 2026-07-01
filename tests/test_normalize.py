from ihour_exporter.normalize import normalize_commit


def test_record_minute_field_is_exported_as_seconds_duration():
    commit = {
        "model_type": "2002",
        "model_id": "record-1",
        "commit_id": "commit-1",
        "commit_type": "UPDATE",
        "committed_at": 1_770_000_000,
        "data": {
            "a": {
                "1": 20260702,
                "4": 5400,
                "5": 1_770_000_000,
                "6": 1,
            },
            "r": {
                "1": ["entry-1"],
                "2": [],
            },
        },
    }

    row = normalize_commit(commit)

    assert row["minute"] == 5400
    assert row["duration_seconds"] == 5400
    assert row["duration_minutes"] == 90
    assert row["duration_hours"] == 1.5
    assert row["hours"] == 1.5
    assert row["date_iso"] == "2026-07-02"
    assert row["entry_id"] == "entry-1"
    assert row["is_focus"] is True
