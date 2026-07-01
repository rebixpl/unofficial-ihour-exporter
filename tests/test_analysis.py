from ihour_exporter.analysis import analyze_export, format_analysis
from ihour_exporter.export import save_export


def test_analyze_export_reports_totals_focus_split_and_short_sessions(tmp_path):
    pages = [
        {
            "commits": [
                {
                    "model_type": "2001",
                    "model_id": "entry-1",
                    "commit_id": "commit-1",
                    "commit_type": "UPDATE",
                    "committed_at": 1,
                    "data": {"a": {"2": "Deep Work"}, "r": {}},
                },
                {
                    "model_type": "2002",
                    "model_id": "record-1",
                    "commit_id": "commit-2",
                    "commit_type": "UPDATE",
                    "committed_at": 2,
                    "data": {"a": {"1": 20260702, "4": 600, "6": 1}, "r": {"1": ["entry-1"]}},
                },
                {
                    "model_type": "2002",
                    "model_id": "record-2",
                    "commit_id": "commit-3",
                    "commit_type": "UPDATE",
                    "committed_at": 3,
                    "data": {"a": {"1": 20260703, "4": 3600, "6": 0}, "r": {"1": ["entry-1"]}},
                },
            ]
        }
    ]
    save_export(tmp_path, None, pages)

    analysis = analyze_export(tmp_path)
    rendered = format_analysis(analysis)

    assert analysis["record_count"] == 2
    assert analysis["total_hours"] == 1.1667
    assert analysis["focus_hours"] == 0.1667
    assert analysis["manual_hours"] == 1.0
    assert analysis["short_record_count_under_15m"] == 1
    assert "Top entries" in rendered
