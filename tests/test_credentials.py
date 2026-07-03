import argparse
import builtins

import pytest

from ihour_exporter.credentials import (
    MemoryCredentialStore,
    SavedCredentials,
    resolve_sync_credentials,
)
from ihour_exporter.errors import IHourExportError


def test_resolve_sync_credentials_uses_saved_login_without_prompting():
    store = MemoryCredentialStore(SavedCredentials("saved@example.com", "secret"))
    args = argparse.Namespace(
        email=None,
        password=None,
        password_env=None,
        use_saved_auth=True,
    )

    email, password = resolve_sync_credentials(args, store=store)

    assert email == "saved@example.com"
    assert password == "secret"


def test_resolve_sync_credentials_requires_email_without_saved_login(monkeypatch):
    args = argparse.Namespace(
        email=None,
        password=None,
        password_env=None,
        use_saved_auth=False,
    )
    monkeypatch.setattr("getpass.getpass", lambda _prompt: "secret")

    with pytest.raises(IHourExportError, match="Pass --email"):
        resolve_sync_credentials(args, store=MemoryCredentialStore())


def test_auth_save_command_stores_prompted_credentials(monkeypatch, capsys):
    from ihour_exporter.cli import run_auth

    store = MemoryCredentialStore()
    answers = iter(["saved@example.com"])
    monkeypatch.setattr(builtins, "input", lambda _prompt="": next(answers))
    monkeypatch.setattr("getpass.getpass", lambda _prompt: "secret")
    args = argparse.Namespace(auth_command="save", email=None, password=None)

    assert run_auth(args, store=store) == 0

    assert store.read() == SavedCredentials("saved@example.com", "secret")
    assert "Saved iHour/iCity login" in capsys.readouterr().out
