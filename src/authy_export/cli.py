"""Command-line interface."""

import argparse
import io
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from authy_export import __version__, menu
from authy_export.capture import parse_capture
from authy_export.decryption import DecryptionResult, decrypt_capture, find_shared_seeds
from authy_export.errors import AuthyExportError, ExportError, InputError
from authy_export.exporters import FORMATS, find_format
from authy_export.labels import format_label
from authy_export.models import Account
from authy_export.passwords import check_export_password, generate_password, prompt_password
from authy_export.samples import SAMPLE_ACCOUNTS, SAMPLE_PASSWORD
from authy_export.storage import check_destination, read_json, write_new_file
from authy_export.sync_folders import describe_sync_risk
from authy_export.totp import generate_code

AUTHY_FILE_HELP = "encrypted account list saved from mitmproxy (authenticator_tokens.json)"

EXIT_OK = 0
EXIT_FAILURE = 1
EXIT_USAGE = 2
EXIT_INTERRUPTED = 130


def main(arguments: Sequence[str] | None = None) -> int:
    """Run the tool and return its exit status."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            # Account names can contain characters that an old console cannot show.
            stream.reconfigure(errors="replace")
    return _run(_build_parser().parse_args(arguments))


def _run(options: argparse.Namespace) -> int:
    try:
        status: int = options.run(options)
    except AuthyExportError as error:
        print(f"Error: {error}", file=sys.stderr)
        return EXIT_FAILURE
    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        return EXIT_INTERRUPTED
    return status


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="authy-export",
        description="Move your own Authy accounts to another authenticator. "
        "Decrypted seeds stay in memory and are never written to disk.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(title="commands", metavar="COMMAND")
    # Without a command, the tool asks what to do.
    parser.set_defaults(run=lambda _options: _run_menu(parser), guided=False)

    check = commands.add_parser("check", help="test the backup password without writing a file")
    check.add_argument("capture", type=Path, metavar="AUTHY_FILE", help=AUTHY_FILE_HELP)
    check.set_defaults(run=_run_check)

    for command, backup_format in FORMATS.items():
        export = commands.add_parser(
            command, help=f"create an encrypted backup for {backup_format.app}"
        )
        export.add_argument("capture", type=Path, metavar="AUTHY_FILE", help=AUTHY_FILE_HELP)
        export.add_argument(
            "-o", "--output", type=Path, required=True, help=f"new {backup_format.suffix} file"
        )
        export.add_argument(
            "--choose-password",
            action="store_true",
            help="type the export password yourself instead of using a generated one",
        )
        export.add_argument(
            "--skip-failed",
            action="store_true",
            help="export the other accounts if some cannot be decrypted",
        )
        export.set_defaults(run=_run_export, format=backup_format)

    codes = commands.add_parser(
        "codes", help="show current time-based codes to compare with your apps"
    )
    codes.add_argument("file", type=Path, help="authenticator_tokens.json or an encrypted backup")
    codes.set_defaults(run=_run_codes)

    sample = commands.add_parser("sample", help="create a backup with invented accounts")
    sample.add_argument("-o", "--output", type=Path, required=True, help="new backup file")
    sample.add_argument("--app", choices=FORMATS, default="2fas", help="default: %(default)s")
    sample.set_defaults(run=_run_sample)

    gui = commands.add_parser("gui", help="open a window instead of using the terminal")
    gui.set_defaults(run=_run_gui)
    return parser


def _run_menu(parser: argparse.ArgumentParser) -> int:
    if not (_is_terminal() and sys.stdin.isatty()):
        parser.print_help()
        return EXIT_USAGE
    print("Seeds stay in memory. Press Ctrl+C to stop.")
    while (arguments := menu.ask_command()) is not None:
        options = parser.parse_args(arguments)
        options.guided = True
        print()
        _run(options)
    return EXIT_OK


def _run_gui(_options: argparse.Namespace) -> int:
    try:
        # Some Linux distributions install Python without Tk.
        from authy_export import gui
    except ImportError:
        raise AuthyExportError(
            "This Python has no Tk. Install it (python3-tk on Debian and Ubuntu), or run "
            "authy-export without a command to use the menu."
        ) from None
    gui.run()
    return EXIT_OK


def _run_check(options: argparse.Namespace) -> int:
    result = _decrypt_capture(_read_file(options.capture))
    print("No file was written.")
    return EXIT_FAILURE if result.failures else EXIT_OK


def _run_export(options: argparse.Namespace) -> int:
    check_destination(options.output, options.format.suffix)
    if not options.choose_password and not _is_terminal():
        raise ExportError(
            "A generated password is only shown in a terminal. "
            "Do not redirect the output, or use --choose-password."
        )
    result = _decrypt_capture(_read_file(options.capture))
    if result.failures and not (options.skip_failed or _confirm_skip(options)):
        raise ExportError("Nothing was exported. Use --skip-failed to leave these accounts out.")

    password = _choose_password() if options.choose_password else generate_password()
    write_new_file(options.output, options.format.export(result.accounts, password))
    print(f"\nSaved {len(result.accounts)} accounts to {options.output}")
    _warn_about_sync(options.output)
    if not options.choose_password:
        print(f"\nExport password: {password}\n")
        print("Store it in your password manager. It is not saved and cannot be recovered.")
    print(f"Keep Authy until you have compared every account in {options.format.app}.")
    print(f'To list the current codes, run: authy-export codes "{options.output}"')
    return EXIT_OK


def _run_codes(options: argparse.Namespace) -> int:
    if not _is_terminal():
        raise ExportError("Codes are only shown in a terminal. Do not redirect the output.")
    loaded = _load_accounts(_read_file(options.file))
    if not loaded.accounts:
        raise InputError("The file has no usable account.")
    _print_codes(loaded.accounts)
    while True:
        try:
            input("\nPress Enter for new codes or Ctrl+C to stop. ")
        except (EOFError, KeyboardInterrupt):
            # Leaving the list is the normal way to end this command.
            print()
            break
        _print_codes(loaded.accounts)
    return EXIT_FAILURE if loaded.failures else EXIT_OK


def _run_sample(options: argparse.Namespace) -> int:
    backup_format = FORMATS[options.app]
    check_destination(options.output, backup_format.suffix)
    write_new_file(options.output, backup_format.export(SAMPLE_ACCOUNTS, SAMPLE_PASSWORD))
    print(f"Saved {len(SAMPLE_ACCOUNTS)} invented accounts to {options.output}")
    print(f"Password: {SAMPLE_PASSWORD}")
    _print_codes(SAMPLE_ACCOUNTS)
    return EXIT_OK


def _read_file(path: Path) -> dict[str, Any]:
    document = read_json(path)
    _warn_about_sync(path)
    return document


def _warn_about_sync(path: Path) -> None:
    if risk := describe_sync_risk(path):
        print(f"Warning: {risk}", file=sys.stderr)


def _confirm_skip(options: argparse.Namespace) -> bool:
    return options.guided and menu.confirm("Leave these accounts out and continue?")


def _load_accounts(document: dict[str, Any]) -> DecryptionResult:
    """Decrypt a capture or a backup, whichever the document is."""
    backup_format = find_format(document)
    if backup_format is None:
        return _decrypt_capture(document)
    return DecryptionResult(backup_format.read(document, prompt_password("Export password: ")), [])


def _decrypt_capture(document: dict[str, Any]) -> DecryptionResult:
    capture = parse_capture(document)
    total = len(capture.tokens) + len(capture.failures)
    print(f"Found {total} accounts.")
    result = decrypt_capture(capture, prompt_password("Authy backup password: "))
    print(f"Decrypted {len(result.accounts)} of {total} accounts.")
    for failure in result.failures:
        print(f"  Failed: {failure.label}: {failure.reason}", file=sys.stderr)
    for names in find_shared_seeds(result.accounts):
        print(f"  Same seed: {', '.join(names)}. Your new app may keep only one of them.")
    return result


def _print_codes(accounts: Sequence[Account]) -> None:
    now = time.time()
    remaining = min(account.period - int(now) % account.period for account in accounts)
    print(f"\nValid for {remaining} more seconds:")
    for number, account in enumerate(accounts, start=1):
        code = generate_code(account, now)
        middle = len(code) // 2
        label = format_label(account.title, account.detail)
        print(f"{number:>4}  {code[:middle]:>4} {code[middle:]:<4}  {label}")


def _choose_password() -> str:
    password = prompt_password("New export password: ")
    check_export_password(password)
    if prompt_password("Repeat the export password: ") != password:
        raise ExportError("The two passwords are different.")
    return password


def _is_terminal() -> bool:
    return sys.stdout.isatty()
