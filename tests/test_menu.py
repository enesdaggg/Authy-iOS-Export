import pytest

from authy_export import menu


@pytest.fixture
def reply(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    def set_replies(*values):
        remaining = list(values)
        monkeypatch.setattr("builtins.input", lambda _prompt: remaining.pop(0))
        return remaining

    return set_replies


def test_choices_become_commands(reply, tmp_path):
    source = tmp_path / "authenticator_tokens.json"
    source.write_text("{}")
    # An empty reply accepts the suggested file.
    expected = {
        ("1", ""): ["check", str(source)],
        ("2", "", ""): ["2fas", str(source), "--output", str(tmp_path / "accounts-2fas.2fas")],
        ("5", ""): ["codes", str(source)],
        ("6", "2", ""): [
            *("sample", "--app", "aegis"),
            *("--output", str(tmp_path / "sample-aegis.json")),
        ],
        ("7",): ["gui"],
        ("8",): None,
    }
    for replies, arguments in expected.items():
        remaining = reply(*replies)
        assert menu.ask_command() == arguments
        assert not remaining


def test_wrong_answers_are_asked_again(reply, tmp_path, capsys):
    (tmp_path / "file.json").write_text("{}")
    (tmp_path / "used.2fas").write_text("")
    remaining = reply(
        *("0", "nine", "2"),
        *("", "missing.json", "file.json"),
        *("wrong.json", "used.2fas", "missing/new.2fas", "new.2fas"),
    )
    assert menu.ask_command()[-1] == str(tmp_path / "new.2fas")
    assert not remaining
    output = capsys.readouterr().out
    for text in ("number from 1 to 8", "no such file", "must end in", "already exists", "folder"):
        assert text in output


@pytest.mark.parametrize("template", ['"{}"', "'{}'", "& '{}'"])
def test_dragged_paths_are_accepted(reply, tmp_path, template):
    source = tmp_path / "with space.json"
    source.write_text("{}")
    reply("1", template.format(source))
    assert menu.ask_command() == ["check", str(source)]


def test_existing_names_are_not_suggested(reply, tmp_path):
    (tmp_path / "authenticator_tokens.json").write_text("{}")
    (tmp_path / "accounts-2fas.2fas").write_text("")
    reply("2", "", "")
    assert menu.ask_command()[-1] == str(tmp_path / "accounts-2fas-2.2fas")


@pytest.mark.parametrize(("answer", "expected"), [("", False), ("no", False), ("Y ", True)])
def test_confirmation_defaults_to_no(reply, answer, expected):
    reply(answer)
    assert menu.confirm("Continue?") is expected
