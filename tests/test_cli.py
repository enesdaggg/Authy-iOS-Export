import json
import re
import sys

import pytest
from authy_fake import PASSWORD, SEED, make_capture, make_token

from authy_export import cli, passwords
from authy_export.errors import AuthyExportError
from authy_export.exporters import FORMATS, twofas

EXPORT_PASSWORD = "synthetic-export-password"


def open_backup(path, password):
    return twofas.read_backup(json.loads(path.read_bytes()), password)


_audit: list[tuple[str, str]] | None = None


def _record(event, arguments):
    if _audit is None:
        return
    if event == "open" and isinstance(arguments[0], str):
        mode, flags = arguments[1], arguments[2]
        if (mode and set(mode) & set("wxa+")) or (flags or 0) & 0b11:
            _audit.append(("write", arguments[0]))
    elif event.startswith("socket."):
        _audit.append(("network", event))


sys.addaudithook(_record)


@pytest.fixture
def audit(monkeypatch):
    global _audit
    # Python may otherwise cache a module it imports for the first time during a test.
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    _audit = []
    yield _audit
    _audit = None


@pytest.fixture
def capture(tmp_path):
    def write(*tokens):
        path = tmp_path / "capture.json"
        path.write_text(json.dumps(make_capture(*tokens)))
        return str(path)

    return write


@pytest.fixture
def answers(monkeypatch):
    def set_answers(*values):
        remaining = list(values)
        monkeypatch.setattr(cli, "prompt_password", lambda _prompt: remaining.pop(0))

    set_answers(PASSWORD)
    return set_answers


@pytest.fixture
def terminal(monkeypatch):
    monkeypatch.setattr(cli, "_is_terminal", lambda: True)


@pytest.fixture
def no_refresh(monkeypatch):
    def interrupt(_prompt):
        raise KeyboardInterrupt

    monkeypatch.setattr("builtins.input", interrupt)


@pytest.mark.parametrize("command", FORMATS)
def test_export_writes_one_encrypted_file_and_nothing_else(
    command, capture, answers, terminal, tmp_path, capsys, audit
):
    source = capture(make_token("First café"), make_token("Second", seed=SEED[:16]))
    audit.clear()
    output = tmp_path / f"out{FORMATS[command].suffix}"
    assert cli.main([command, source, "-o", str(output)]) == 0
    assert audit == [("write", str(output))]

    captured = capsys.readouterr()
    password = re.search(r"Export password: (\S+)", captured.out).group(1)
    accounts = FORMATS[command].read(json.loads(output.read_bytes()), password)
    assert [account.title for account in accounts] == ["First café", "Second"]
    for text in (SEED, SEED[:16], PASSWORD):
        assert text not in captured.out + captured.err


def test_generated_password_is_not_printed_into_a_file(capture, answers, tmp_path, capsys):
    output = tmp_path / "out.2fas"
    assert cli.main(["2fas", capture(make_token()), "-o", str(output)]) == 1
    assert "terminal" in capsys.readouterr().err
    assert not output.exists()


def test_chosen_password(capture, answers, tmp_path, capsys):
    answers(PASSWORD, EXPORT_PASSWORD, EXPORT_PASSWORD)
    output = tmp_path / "out.2fas"
    assert cli.main(["2fas", capture(make_token()), "-o", str(output), "--choose-password"]) == 0
    assert open_backup(output, EXPORT_PASSWORD)
    assert EXPORT_PASSWORD not in capsys.readouterr().out


def test_mistyped_chosen_password(capture, answers, tmp_path):
    answers(PASSWORD, EXPORT_PASSWORD, EXPORT_PASSWORD + "x")
    output = tmp_path / "out.2fas"
    assert cli.main(["2fas", capture(make_token()), "-o", str(output), "--choose-password"]) == 1
    assert not output.exists()


def test_failed_account_blocks_the_export_unless_skipped(
    capture, answers, terminal, tmp_path, capsys
):
    source = capture(
        make_token("Good"),
        make_token("Broken", unique_iv="ff" * 16),
        make_token("Damaged", digits=None),
    )
    output = tmp_path / "out.2fas"
    assert cli.main(["2fas", source, "-o", str(output)]) == 1
    errors = capsys.readouterr().err
    assert "Broken" in errors and "Damaged" in errors
    assert not output.exists()

    answers(PASSWORD)
    assert cli.main(["2fas", source, "-o", str(output), "--skip-failed"]) == 0
    assert "Decrypted 1 of 3" in capsys.readouterr().out
    assert output.exists()


def test_existing_output_is_rejected_before_the_password_prompt(
    capture, answers, terminal, tmp_path, capsys
):
    answers()
    output = tmp_path / "out.2fas"
    output.write_bytes(b"keep")
    assert cli.main(["2fas", capture(make_token()), "-o", str(output)]) == 1
    assert "already exists" in capsys.readouterr().err
    assert output.read_bytes() == b"keep"


def test_check_writes_nothing(capture, answers, capsys, audit):
    source = capture(make_token("Good"), make_token("Twin"))
    audit.clear()
    assert cli.main(["check", source]) == 0
    assert audit == []
    assert "Same seed: Good, Twin" in capsys.readouterr().out


def test_check_reports_a_wrong_password(capture, answers, capsys):
    answers("wrong")
    assert cli.main(["check", capture(*(make_token() for _ in range(10)))]) == 1
    assert "backup password" in capsys.readouterr().err


def test_control_characters_in_names_are_not_printed(capture, answers, capsys):
    cli.main(["check", capture(make_token("Bad\x1b[2J", unique_iv="ff" * 16), make_token())])
    assert "\x1b" not in capsys.readouterr().err


def test_interrupt(capture, monkeypatch):
    def interrupt(_prompt):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "prompt_password", interrupt)
    assert cli.main(["check", capture(make_token())]) == 130


@pytest.mark.parametrize("app", FORMATS)
def test_sample_backup_opens(app, answers, terminal, no_refresh, tmp_path, capsys):
    output = tmp_path / f"sample{FORMATS[app].suffix}"
    assert cli.main(["sample", "--app", app, "-o", str(output)]) == 0
    assert cli.SAMPLE_PASSWORD in capsys.readouterr().out

    answers(cli.SAMPLE_PASSWORD)
    assert cli.main(["codes", str(output)]) == 0
    assert "Sample with issuer / test@example.com" in capsys.readouterr().out


def test_codes_of_a_capture(capture, answers, terminal, no_refresh, monkeypatch, capsys, audit):
    monkeypatch.setattr(cli.time, "time", lambda: 59.0)
    source = capture(make_token("Six"), make_token("Eight", digits=8))
    audit.clear()
    assert cli.main(["codes", source]) == 0
    assert audit == []
    output = capsys.readouterr().out
    assert "Valid for 1 more seconds" in output
    # RFC 6238 test vector for this seed and time.
    assert re.search(r"1 +287 082 +Six", output)
    assert re.search(r"2 +9428 7082 +Eight", output)
    assert SEED not in output


def test_codes_are_refreshed_until_interrupted(capture, answers, terminal, monkeypatch, capsys):
    replies = iter(["", KeyboardInterrupt()])

    def reply(_prompt):
        value = next(replies)
        if isinstance(value, BaseException):
            raise value
        return value

    monkeypatch.setattr("builtins.input", reply)
    assert cli.main(["codes", capture(make_token())]) == 0
    assert capsys.readouterr().out.count("Valid for") == 2


def test_codes_are_not_written_into_a_file(capture, answers, capsys):
    assert cli.main(["codes", capture(make_token("Private name"))]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "terminal" in captured.err


def test_codes_report_failed_accounts(capture, answers, terminal, no_refresh, capsys):
    broken = make_token("Broken", unique_iv="ff" * 16)
    assert cli.main(["codes", capture(make_token("Good"), broken)]) == 1
    assert "Good" in capsys.readouterr().out

    answers(PASSWORD)
    assert cli.main(["codes", capture(broken)]) == 1
    assert "no usable account" in capsys.readouterr().err


def test_codes_rejects_an_unknown_file(terminal, tmp_path, capsys):
    path = tmp_path / "other.json"
    path.write_text("{}")
    assert cli.main(["codes", str(path)]) == 1
    assert "neither" in capsys.readouterr().err


@pytest.fixture
def guided(monkeypatch, terminal):
    def set_commands(*commands):
        remaining = [*commands, None]
        monkeypatch.setattr(cli.menu, "ask_command", lambda: remaining.pop(0))
        monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)

    return set_commands


def test_menu_runs_commands_until_the_user_quits(guided, capture, answers, tmp_path, capsys):
    output = tmp_path / "out.2fas"
    source = capture(make_token())
    guided(["check", str(tmp_path / "missing.json")], ["2fas", source, "-o", str(output)])
    assert cli.main([]) == 0
    assert "Cannot read the input file" in capsys.readouterr().err
    assert output.exists()


@pytest.mark.parametrize("leave_out", [True, False])
def test_menu_asks_before_leaving_accounts_out(
    guided, capture, answers, tmp_path, monkeypatch, leave_out
):
    monkeypatch.setattr(cli.menu, "confirm", lambda _question: leave_out)
    output = tmp_path / "out.2fas"
    source = capture(make_token("Good"), make_token("Broken", unique_iv="ff" * 16))
    guided(["2fas", source, "-o", str(output)])
    cli.main([])
    assert output.exists() is leave_out


def test_menu_needs_a_terminal(capsys):
    assert cli.main([]) == 2
    assert "usage:" in capsys.readouterr().out


def test_warns_about_files_in_a_cloud_folder(
    capture, answers, terminal, tmp_path, monkeypatch, capsys
):
    monkeypatch.setenv("OneDrive", str(tmp_path))
    output = tmp_path / "out.2fas"
    assert cli.main(["2fas", capture(make_token()), "-o", str(output)]) == 0
    errors = capsys.readouterr().err
    assert "capture.json is in a folder that OneDrive may upload" in errors
    assert "out.2fas is in a folder that OneDrive may upload" in errors


def test_missing_tk_is_explained(monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "authy_export.gui", None)
    monkeypatch.delattr("authy_export.gui", raising=False)
    assert cli.main(["gui"]) == 1
    assert "no Tk" in capsys.readouterr().err


def test_prompt_refuses_a_redirected_input(monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False, raising=False)
    with pytest.raises(AuthyExportError, match="interactive terminal"):
        passwords.prompt_password("Password: ")


def test_generated_passwords_are_accepted_by_2fas():
    generated = {passwords.generate_password() for _ in range(100)}
    assert len(generated) == 100
    for password in generated:
        passwords.check_export_password(password)
