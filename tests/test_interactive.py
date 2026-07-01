import builtins
from pathlib import Path

from ihour_exporter.cli import _prompt_path, main
from ihour_exporter.export import save_export


def _make_export(folder):
    save_export(
        folder,
        None,
        [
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
                        "data": {"a": {"1": 20260702, "4": 3600}, "r": {"1": ["entry-1"]}},
                    },
                ]
            }
        ],
    )


def test_interactive_menu_can_analyze_export_folder(tmp_path, monkeypatch, capsys):
    _make_export(tmp_path)
    answers = iter(["4", str(tmp_path), "q"])
    monkeypatch.setattr(builtins, "input", lambda _prompt="": next(answers))

    assert main(["interactive"]) == 0

    output = capsys.readouterr().out
    assert "iHour Exporter" in output
    assert "Analyze an export folder" in output
    assert "Total hours: 1.0" in output


def test_no_args_opens_interactive_menu_and_quits(monkeypatch, capsys):
    answers = iter(["q"])
    monkeypatch.setattr(builtins, "input", lambda _prompt="": next(answers))

    assert main([]) == 0

    output = capsys.readouterr().out
    assert "iHour Exporter" in output
    assert "Quit" in output


def test_interactive_menu_uses_polished_boxed_layout(monkeypatch, capsys):
    answers = iter(["q"])
    monkeypatch.setattr(builtins, "input", lambda _prompt="": next(answers))

    assert main(["interactive"]) == 0

    output = capsys.readouterr().out
    assert any(corner in output for corner in ("╭", "┌"))
    assert "Your own time data, back in your hands" in output
    assert "Local-first" in output


def test_path_prompt_explains_enter_uses_default(monkeypatch):
    prompts = []
    monkeypatch.setattr(builtins, "input", lambda prompt="": prompts.append(prompt) or "")

    chosen = _prompt_path("Output folder", default=Path("C:/tmp/ihour_export"))

    assert chosen == Path("C:/tmp/ihour_export")
    assert "press Enter to use this" in prompts[0]
