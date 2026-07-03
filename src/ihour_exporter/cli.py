from __future__ import annotations

import argparse
import getpass
import json
import sys
import uuid
from datetime import datetime
from pathlib import Path

import requests
from rich import box
from rich.panel import Panel

from .analysis import analyze_export, format_analysis
from .android_backup import AndroidBackupError, decode_android_backup_file
from .client import pull_sync_pages, sign_in
from .credentials import CredentialStore, SavedCredentials, default_credential_store, resolve_sync_credentials
from .errors import IHourExportError
from .export import reprocess_sync_pages, save_export
from .ui import make_console, print_error_panel, print_export_summary_panel, print_menu


def default_out_dir() -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return Path.home() / "Downloads" / f"ihour_export_{stamp}"


def _add_sync_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--locale", default="en", help="IC-Locale header")
    parser.add_argument("--last-synced", default="0", help="Sync cursor. 0 requests a full pull.")
    parser.add_argument("--migration-policy", default="merge", help="Sync migration_policy value")
    parser.add_argument("--unique", action="store_true", help="Set sync unique=true")
    parser.add_argument("--max-pages", type=int, default=200, help="Safety cap for paginated sync pulls")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Export iHour/iCity sync data to local JSON/CSV files.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("interactive", help="Open an easy terminal menu")

    sync = subparsers.add_parser("sync", help="Sign in and fetch a fresh iHour/iCity sync export")
    sync.add_argument("--email", help="iCity/iHour login email or username")
    sync.add_argument("--password", help="Password. Prefer --password-env or the interactive prompt.")
    sync.add_argument("--use-saved-auth", action="store_true", help="Use login saved by `ihour-exporter auth save`")
    sync.add_argument("--password-env", help="Read password from this environment variable")
    sync.add_argument("--token", help="Existing IC-Auth-Token; skips sign-in")
    sync.add_argument("--out-dir", type=Path, default=default_out_dir(), help="Output folder")
    sync.add_argument("--device-uuid", default=str(uuid.uuid4()), help="Device UUID sent during login")
    sync.add_argument("--device-name", default="PythonWindows", help="Device name sent during login")
    sync.add_argument("--pro-hint", action="store_true", help="Send device.client_info.pro=true during login")
    _add_sync_options(sync)

    reprocess = subparsers.add_parser("reprocess", help="Rebuild cleaned files from an existing sync_pages_raw.json")
    reprocess.add_argument("--sync-pages", required=True, type=Path, help="Path to sync_pages_raw.json")
    reprocess.add_argument("--out-dir", required=True, type=Path, help="Output folder")

    decode = subparsers.add_parser("decode-backup", help="Decode an Android-style .ihbak backup")
    decode.add_argument("backup", type=Path, help="Android-exported .ihbak file")
    decode.add_argument("--out", type=Path, help="Output JSON path. Defaults to <backup>.json")
    decode.add_argument("--summary-out", type=Path, help="Output summary JSON path")

    analyze = subparsers.add_parser("analyze", help="Analyze a local export folder")
    analyze.add_argument("export_dir", type=Path, help="Folder containing cleaned export files")
    analyze.add_argument("--json", action="store_true", help="Print analysis as JSON")

    auth = subparsers.add_parser("auth", help="Manage saved iHour/iCity login in Windows Credential Manager")
    auth_subparsers = auth.add_subparsers(dest="auth_command", required=True)
    auth_save = auth_subparsers.add_parser("save", help="Save login securely in Windows Credential Manager")
    auth_save.add_argument("--email", help="iCity/iHour login email or username")
    auth_save.add_argument("--password", help="Password. Prefer the secure prompt.")
    auth_subparsers.add_parser("status", help="Show whether a saved login exists")
    auth_subparsers.add_parser("delete", help="Delete saved login")

    self_test = subparsers.add_parser("self-test", help="Run local crypto and backup self-tests")
    self_test.set_defaults(command="self-test")
    return parser


def run_sync(args: argparse.Namespace, *, store: CredentialStore | None = None) -> int:
    signin_response = None
    token = args.token
    with requests.Session() as session:
        if not token:
            email, password = resolve_sync_credentials(args, store=store)
            print(f"Signing in as {email}...", file=sys.stderr)
            token, signin_response = sign_in(
                session,
                email,
                password,
                locale=args.locale,
                device_uuid=args.device_uuid,
                device_name=args.device_name,
                pro_hint=args.pro_hint,
            )
            print("Sign-in ok; auth token kept in memory only.", file=sys.stderr)

        pages = pull_sync_pages(
            session,
            token,
            locale=args.locale,
            last_synced=args.last_synced,
            migration_policy=args.migration_policy,
            unique=args.unique,
            max_pages=args.max_pages,
        )

    summary = save_export(args.out_dir, signin_response, pages)
    print_export_summary(args.out_dir, summary)
    return 0


def run_auth(args: argparse.Namespace, *, store: CredentialStore | None = None) -> int:
    credential_store = store or default_credential_store()
    if args.auth_command == "save":
        email = args.email or input("iHour/iCity email: ").strip()
        if not email:
            raise IHourExportError("Email is required.")
        password = args.password or getpass.getpass("iCity/iHour password (not echoed): ")
        if not password:
            raise IHourExportError("Password is required.")
        credential_store.write(SavedCredentials(email=email, password=password))
        print(f"Saved iHour/iCity login for {email}.")
        return 0
    if args.auth_command == "status":
        saved = credential_store.read()
        if saved:
            print(f"Saved iHour/iCity login found for {saved.email}.")
        else:
            print("No saved iHour/iCity login found.")
        return 0
    if args.auth_command == "delete":
        deleted = credential_store.delete()
        print("Deleted saved iHour/iCity login." if deleted else "No saved iHour/iCity login found.")
        return 0
    raise IHourExportError(f"Unknown auth command: {args.auth_command}")


def print_export_summary(out_dir: Path, summary: dict) -> None:
    print(f"Export folder: {out_dir}")
    print(f"Records: {summary['record_count']}")
    print(f"Total hours: {summary['total_hours']}")
    print(f"Date range: {summary['first_record_date']} -> {summary['last_record_date']}")


def run_self_test() -> None:
    from .crypto import aes_cbc_decrypt, aes_cbc_encrypt, api_salt, compact_json, decode_encrypted_response, encode_request, magic_key
    from .android_backup import decrypt_android_backup, ANDROID_BACKUP_KEY
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    import zlib

    payload = {"hello": "world", "n": 123, "unicode": "ok"}
    request_ts = 1_770_000_000
    encoded = encode_request("cloud_sync", payload, request_ts)
    plain = zlib.decompress(aes_cbc_decrypt(magic_key("cloud_sync", str(request_ts)), encoded))
    assert json.loads(plain.decode("utf-8")) == payload

    response_time = 1_770_000_123
    response_body = aes_cbc_encrypt(
        magic_key("cloud_sync", api_salt(response_time)),
        zlib.compress(compact_json(payload).encode("utf-8")),
    )
    assert json.loads(decode_encrypted_response("cloud_sync", response_body, str(response_time), "CL-SYNC-Time")) == payload

    sample = {"mEntries": [{"title": "test", "records": [{"minute": 30}]}]}
    raw = compact_json(sample).encode("utf-8")
    raw += b"\x00" * ((16 - (len(raw) % 16)) % 16)
    cipher = Cipher(algorithms.AES(ANDROID_BACKUP_KEY), modes.ECB())
    encryptor = cipher.encryptor()
    encrypted = encryptor.update(raw) + encryptor.finalize()
    assert decrypt_android_backup(encrypted.hex().upper().encode("ascii")) == sample
    print("self-test ok")


def _prompt_path(prompt: str, *, required: bool = True, default: Path | None = None) -> Path | None:
    if default is not None:
        suffix = f" [{default} - press Enter to use this]"
    elif not required:
        suffix = " [optional - press Enter to skip]"
    else:
        suffix = ""
    while True:
        raw = input(f"{prompt}{suffix}: ").strip().strip('"')
        if raw:
            return Path(raw)
        if default is not None:
            return default
        if not required:
            return None
        print("Please enter a path.")


def _prompt_text(prompt: str, *, required: bool = True, default: str | None = None) -> str | None:
    if default is not None:
        suffix = f" [{default} - press Enter to use this]"
    elif not required:
        suffix = " [optional - press Enter to skip]"
    else:
        suffix = ""
    while True:
        raw = input(f"{prompt}{suffix}: ").strip()
        if raw:
            return raw
        if default is not None:
            return default
        if not required:
            return None
        print("Please enter a value.")


def run_interactive() -> int:
    console = make_console()
    while True:
        print_menu(console)
        choice = input("Choose an option: ").strip().lower()

        if choice in {"q", "quit", "exit"}:
            return 0

        try:
            if choice == "1":
                email = _prompt_text("iHour/iCity email")
                out_dir = _prompt_path("Output folder", default=default_out_dir())
                args = argparse.Namespace(
                    email=email,
                    password=None,
                    password_env=None,
                    use_saved_auth=False,
                    token=None,
                    out_dir=out_dir,
                    locale="en",
                    device_uuid=str(uuid.uuid4()),
                    device_name="PythonWindows",
                    pro_hint=False,
                    last_synced="0",
                    migration_policy="merge",
                    unique=False,
                    max_pages=200,
                )
                return run_sync(args)
            if choice == "2":
                sync_pages = _prompt_path("Path to sync_pages_raw.json")
                out_dir = _prompt_path("Output folder")
                summary = reprocess_sync_pages(sync_pages, out_dir)
                print_export_summary_panel(console, out_dir, summary)
            elif choice == "3":
                backup = _prompt_path("Path to Android .ihbak backup")
                out = _prompt_path("Output JSON path", required=False)
                summary_out = _prompt_path("Output summary JSON path", required=False)
                decoded, summary_path, summary = decode_android_backup_file(backup, out, summary_out)
                print(f"Decoded JSON: {decoded}")
                print(f"Summary JSON: {summary_path}")
                if "total_hours_estimate" in summary:
                    print(f"Estimated total hours: {summary['total_hours_estimate']}")
            elif choice == "4":
                export_dir = _prompt_path("Export folder")
                console.print(Panel(format_analysis(analyze_export(export_dir)), title="Analysis", border_style="magenta", box=box.ROUNDED))
            elif choice == "5":
                run_self_test()
            elif choice == "6":
                print("1. Save login")
                print("2. Check saved login")
                print("3. Delete saved login")
                auth_choice = input("Choose auth option: ").strip().lower()
                if auth_choice == "1":
                    run_auth(argparse.Namespace(auth_command="save", email=None, password=None))
                elif auth_choice == "2":
                    run_auth(argparse.Namespace(auth_command="status"))
                elif auth_choice == "3":
                    run_auth(argparse.Namespace(auth_command="delete"))
                else:
                    console.print("[yellow]Unknown auth option.[/yellow]")
            else:
                console.print("[yellow]Unknown option. Choose 1, 2, 3, 4, 5, 6, or q.[/yellow]")
        except (IHourExportError, AndroidBackupError, OSError, ValueError) as exc:
            print_error_panel(console, exc)


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    if not argv:
        return run_interactive()

    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "interactive":
            return run_interactive()
        if args.command == "sync":
            return run_sync(args)
        if args.command == "auth":
            return run_auth(args)
        if args.command == "reprocess":
            summary = reprocess_sync_pages(args.sync_pages, args.out_dir)
            print_export_summary(args.out_dir, summary)
            return 0
        if args.command == "decode-backup":
            out, summary_out, summary = decode_android_backup_file(args.backup, args.out, args.summary_out)
            print(f"Decoded JSON: {out}")
            print(f"Summary JSON: {summary_out}")
            if "total_hours_estimate" in summary:
                print(f"Estimated total hours: {summary['total_hours_estimate']}")
            return 0
        if args.command == "analyze":
            analysis = analyze_export(args.export_dir)
            print(json.dumps(analysis, ensure_ascii=False, indent=2) if args.json else format_analysis(analysis))
            return 0
        if args.command == "self-test":
            run_self_test()
            return 0
    except (IHourExportError, AndroidBackupError, OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())







