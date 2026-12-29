"""Ask for a task step by step and turn the answers into command-line arguments."""

from collections.abc import Sequence
from pathlib import Path

from authy_export.exporters import FORMATS

DEFAULT_CAPTURE = "authenticator_tokens.json"


def ask_command() -> list[str] | None:
    """Return the arguments for the chosen command, or None to leave the menu."""
    exports = list(FORMATS)
    choice = _choose(
        "What do you want to do?",
        [
            "Test an Authy file and your backup password",
            *(f"Create an encrypted backup for {FORMATS[name].app}" for name in exports),
            "Show the current codes of a file",
            "Create a backup with invented accounts for a trial import",
            "Open the window",
            "Quit",
        ],
    )
    commands = ["check", *exports, "codes", "sample", "gui", None]
    command = commands[choice]
    if command in FORMATS:
        return [command, _ask_input_file("Authy file"), "--output", _ask_output_file(command)]
    if command == "check":
        return [command, _ask_input_file("Authy file")]
    if command == "codes":
        return [command, _ask_input_file("Authy file or backup")]
    if command == "sample":
        app = exports[_choose("For which app?", [FORMATS[name].app for name in exports])]
        return [command, "--app", app, "--output", _ask_output_file(app, "sample")]
    return [command] if command else None


def confirm(question: str) -> bool:
    """Ask a question whose default answer is no."""
    return input(f"{question} [y/N] ").strip().casefold() in {"y", "yes"}


def _choose(question: str, choices: Sequence[str]) -> int:
    print(f"\n{question}")
    for number, choice in enumerate(choices, start=1):
        print(f"  {number}  {choice}")
    while True:
        answer = input("Number: ").strip()
        if answer.isdecimal() and 1 <= int(answer) <= len(choices):
            return int(answer) - 1
        print(f"Enter a number from 1 to {len(choices)}.")


def _ask_input_file(label: str) -> str:
    default = DEFAULT_CAPTURE if Path(DEFAULT_CAPTURE).is_file() else ""
    while True:
        path = _ask_path(label, default)
        if path.is_file():
            return str(path)
        print("There is no such file. Enter its full path, or drag the file into this window.")


def _ask_output_file(command: str, prefix: str = "accounts") -> str:
    suffix = FORMATS[command].suffix
    while True:
        path = _ask_path("New file", _find_free_name(f"{prefix}-{command}", suffix))
        if path.suffix != suffix:
            print(f'The file name must end in "{suffix}".')
        elif path.exists():
            print("This file already exists. Choose another name.")
        elif not path.parent.is_dir():
            print("This folder does not exist.")
        else:
            return str(path)


def _find_free_name(stem: str, suffix: str) -> str:
    name, number = f"{stem}{suffix}", 2
    while Path(name).exists():
        name, number = f"{stem}-{number}{suffix}", number + 1
    return name


def _ask_path(label: str, default: str) -> Path:
    hint = f" [{default}]" if default else ""
    answer = ""
    while not answer:
        answer = input(f"{label}{hint}: ").strip() or default
    # PowerShell writes "& 'path'" when a file is dragged into it.
    answer = answer.removeprefix("& ").strip("\"'")
    return Path(answer).expanduser().absolute()
