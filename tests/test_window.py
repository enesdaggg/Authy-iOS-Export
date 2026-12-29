import gc
import json
import time

import pytest
from authy_fake import PASSWORD, SEED, make_capture, make_token

from authy_export.exporters import FORMATS
from authy_export.models import Account

tk = pytest.importorskip("tkinter")

from authy_export.gui import window  # noqa: E402
from authy_export.gui.theme import ACCENT, DARK, LIGHT, ON_ACCENT, TILES, Theme  # noqa: E402

EXPORT_PASSWORD = "synthetic-export-password"


@pytest.fixture
def errors(monkeypatch):
    shown = []
    monkeypatch.setattr(
        window.messagebox, "showerror", lambda _title, message, **_options: shown.append(message)
    )
    return shown


def create_root():
    # On Windows, Tk sometimes fails to read its own files when windows are opened in a row.
    for _ in range(5):
        try:
            return tk.Tk()
        except tk.TclError as error:
            problem = str(error)
            time.sleep(0.1)
    pytest.skip(f"Tk cannot open a window: {problem}")


@pytest.fixture
def view(errors):
    root = create_root()
    root.withdraw()
    view = window.Window(root, Theme(root, LIGHT))
    yield view
    wait(view)
    view._close()
    # Tk objects must be freed in the thread that created them, not in the next test's worker.
    del view, root
    gc.collect()


def wait(view):
    deadline = time.monotonic() + 20
    while view._busy:
        assert time.monotonic() < deadline
        view._root.update()
        time.sleep(0.01)


def open_file(view, path, password):
    view._load(path)
    view._password.set(password)
    view._open()
    wait(view)


def write_capture(tmp_path, *tokens):
    path = tmp_path / "authenticator_tokens.json"
    path.write_text(json.dumps(make_capture(*tokens)))
    return path


def is_enabled(widget):
    return not widget.instate(["disabled"])


def is_shown(widget):
    return bool(widget.grid_info())


def titles(view):
    return [account.title for account in view._result.accounts]


@pytest.mark.parametrize("backup_format", FORMATS.values(), ids=FORMATS)
def test_saves_a_backup_and_shows_its_password(view, tmp_path, monkeypatch, backup_format):
    open_file(view, write_capture(tmp_path, make_token("First"), make_token("Twin")), PASSWORD)
    assert view._password.get() == ""
    assert view._summary.get() == "2 accounts"
    assert "First, Twin have the same seed" in view._notes.get()

    output = tmp_path / f"new{backup_format.suffix}"
    monkeypatch.setattr(window.filedialog, "asksaveasfilename", lambda **_options: str(output))
    view._app.set(backup_format.app)
    view._save_button.invoke()
    # Closing now would hide the password, so the window stays open.
    view._close()
    wait(view)
    assert view._problem.get() == ""
    assert view._page is view._saved_page
    accounts = backup_format.read(json.loads(output.read_bytes()), view._password_field.get())
    assert [account.title for account in accounts] == ["First", "Twin"]

    view._show_page(view._accounts_page)
    assert view._password_field.get() == ""


def test_never_replaces_a_file(view, tmp_path, monkeypatch):
    source = write_capture(tmp_path, make_token())
    open_file(view, source, PASSWORD)
    before = source.read_bytes()
    monkeypatch.setattr(window.filedialog, "asksaveasfilename", lambda **_options: str(source))
    view._app.set("Aegis")
    view._save_button.invoke()
    wait(view)
    assert "already exists" in view._problem.get()
    assert source.read_bytes() == before
    assert view._page is view._accounts_page


def test_failed_accounts_must_be_left_out_on_purpose(view, tmp_path):
    broken = make_token("Broken", unique_iv="ff" * 16)
    open_file(view, write_capture(tmp_path, make_token("Good"), broken), PASSWORD)
    assert "1 more could not be decrypted" in view._notes.get()
    assert not is_enabled(view._save_button)
    view._skip_button.invoke()
    assert is_enabled(view._save_button)


def test_codes_are_shown_on_request_only(view, tmp_path, monkeypatch):
    monkeypatch.setattr(window.time, "time", lambda: 59.0)
    open_file(view, write_capture(tmp_path, make_token(), make_token(digits=8)), PASSWORD)
    assert view._list.codes() == ["••• •••"] * 2
    view._codes_button.invoke()
    # RFC 6238 test vector for this seed and time.
    assert view._list.codes() == ["287 082", "9428 7082"]
    view._codes_button.invoke()
    assert view._list.codes() == ["••• •••"] * 2


def test_a_backup_can_be_read_but_not_saved_again(view, tmp_path):
    path = tmp_path / "backup.2fas"
    path.write_bytes(FORMATS["2fas"].export([Account("Example", "me", SEED)], EXPORT_PASSWORD))
    open_file(view, path, EXPORT_PASSWORD)
    assert view._password_label.get() == "Export password"
    assert titles(view) == ["Example"]
    assert not is_shown(view._save_box)


def test_wrong_password_and_unknown_file(view, tmp_path):
    source = write_capture(tmp_path, *(make_token() for _ in range(10)))
    open_file(view, source, "wrong")
    assert "backup password" in view._problem.get()
    assert view._page is view._start_page
    other = tmp_path / "other.json"
    other.write_text("{}")
    view._load(other)
    assert "neither" in view._problem.get()


def test_opening_another_file_hides_the_first(view, tmp_path):
    source = write_capture(tmp_path, make_token())
    open_file(view, source, PASSWORD)
    view._load(source)
    assert view._page is view._start_page
    assert titles(view) == view._list.codes() == []


def test_long_names_do_not_cover_the_code(view, tmp_path):
    open_file(view, write_capture(tmp_path, make_token("Long name " * 40)), PASSWORD)
    view._root.deiconify()
    view._root.update()
    canvas = view._list._canvas
    label, code = view._list._labels[0][0], view._list._codes[0]
    assert canvas.itemcget(label, "text").endswith("…")
    assert canvas.bbox(label)[2] < canvas.bbox(code)[0]


def test_window_fits_on_a_small_screen(errors):
    root = create_root()
    root.winfo_screenheight = lambda: 1080
    view = window.Window(root, Theme(root, LIGHT, scale=1.75))
    root.update()
    assert root.winfo_height() <= 1080 - 90
    view._close()


def test_clipboard_is_cleared_only_if_it_still_holds_the_password(view, monkeypatch):
    content = ["password"]
    monkeypatch.setattr(view._root, "clipboard_get", lambda: content[0])
    monkeypatch.setattr(view._root, "clipboard_clear", lambda: content.__setitem__(0, ""))
    view._clear_clipboard("password")
    assert content == [""]
    content[0] = "something else"
    view._clear_clipboard("password")
    assert content == ["something else"]


def test_unexpected_errors_do_not_show_details(view, errors):
    view._root.report_callback_exception(ValueError, ValueError("SECRETVALUE"), None)
    assert errors == ["Unexpected error: ValueError"]


@pytest.mark.parametrize("palette", [LIGHT, DARK], ids=["light", "dark"])
def test_text_is_readable(palette):
    pairs = [
        *((color, palette.background) for color in (palette.text, palette.muted, palette.problem)),
        (palette.text, palette.field),
        (palette.panel_text, palette.panel),
        (palette.panel_muted, palette.panel),
        (ON_ACCENT, ACCENT),
        *(("#ffffff", tile) for tile in TILES),
    ]
    for text, background in pairs:
        bright, dark = sorted((luminance(text), luminance(background)), reverse=True)
        # The minimum contrast of the Web Content Accessibility Guidelines.
        assert (bright + 0.05) / (dark + 0.05) >= 4.5, (text, background)


def luminance(color):
    channels = [value / 255 for value in bytes.fromhex(color[1:])]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]
