"""The main window and its three pages: open a file, see the accounts, keep the password."""

import contextlib
import sys
import time
import tkinter as tk
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any, TypeVar

from authy_export.capture import parse_capture
from authy_export.decryption import DecryptionResult, decrypt_capture, find_shared_seeds
from authy_export.errors import AuthyExportError
from authy_export.exporters import FORMATS, find_format
from authy_export.exporters.base import BackupFormat
from authy_export.gui.account_list import PADDING, AccountList
from authy_export.gui.theme import ACCENT, Theme
from authy_export.passwords import generate_password
from authy_export.storage import check_destination, read_json, write_new_file
from authy_export.sync_folders import describe_sync_risk

TITLE = "Authy Export"
WIDTH, HEIGHT = 940, 640
PANEL_WIDTH = 270
POLL_MILLISECONDS = 50
REFRESH_MILLISECONDS = 100
CLIPBOARD_MILLISECONDS = 60_000

Result = TypeVar("Result")


def run() -> None:
    """Show the window until the user closes it."""
    _enable_sharp_text()
    try:
        root = tk.Tk()
    except tk.TclError:
        raise AuthyExportError(
            "The window cannot be opened. Try again, or run authy-export without a command "
            "to use the menu. On Windows, Python 3.13.0 cannot open windows from a virtual "
            "environment. A newer Python fixes this."
        ) from None
    Window(root, Theme(root))
    root.mainloop()


def _enable_sharp_text() -> None:
    """Stop Windows from enlarging the window as a blurry image on high-resolution screens."""
    if sys.platform == "win32":
        import ctypes

        with contextlib.suppress(AttributeError, OSError):
            ctypes.windll.shcore.SetProcessDpiAwareness(1)


class Window:
    """The main window. It keeps decrypted accounts in memory until it is closed."""

    def __init__(self, root: tk.Tk, theme: Theme) -> None:
        """Build the window in an empty root."""
        self._root = root
        self._theme = theme
        # One worker keeps the window responsive during key derivation.
        self._worker = ThreadPoolExecutor(max_workers=1)
        self._busy = False
        self._path: Path | None = None
        self._document: dict[str, Any] = {}
        self._format: BackupFormat | None = None
        self._result = DecryptionResult([], [])

        self._file_name = tk.StringVar()
        self._password_label = tk.StringVar()
        self._password = tk.StringVar()
        self._problem = tk.StringVar()
        self._summary = tk.StringVar()
        self._notes = tk.StringVar()
        self._show_codes = tk.BooleanVar()
        self._app = tk.StringVar(value=next(iter(FORMATS.values())).app)
        self._skip_failed = tk.BooleanVar()
        self._export_password = tk.StringVar()
        self._saved_text = tk.StringVar()

        px = theme.px
        root.title(TITLE)
        # Leave room for the title bar and the taskbar on small screens with large text.
        width = min(px(WIDTH), root.winfo_screenwidth())
        height = min(px(HEIGHT), root.winfo_screenheight() - px(90))
        root.geometry(f"{width}x{height}")
        root.minsize(px(760), px(560))
        root.protocol("WM_DELETE_WINDOW", self._close)
        root.report_callback_exception = self._report_unexpected_error
        root.columnconfigure(1, weight=1)
        root.rowconfigure(0, weight=1)

        self._build_panel().grid(row=0, column=0, sticky="nsew")
        self._start_page = self._build_start_page()
        self._accounts_page = self._build_accounts_page()
        self._saved_page = self._build_saved_page()
        self._page = self._start_page
        self._show_page(self._start_page)
        self._refresh_codes()

    def _build_panel(self) -> ttk.Frame:
        px = self._theme.px
        panel = ttk.Frame(self._root, style="Panel.TFrame", padding=px(24), width=px(PANEL_WIDTH))
        panel.grid_propagate(False)
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(3, weight=1)

        brand = ttk.Frame(panel, style="Panel.TFrame")
        brand.grid(row=0, column=0, sticky="w")
        ttk.Label(brand, image=self._theme.logo, style="PanelTitle.TLabel").grid(row=0, column=0)
        ttk.Label(brand, text=TITLE, style="PanelTitle.TLabel").grid(
            row=0, column=1, padx=(px(12), 0)
        )

        self._file_box = ttk.Frame(panel, style="Panel.TFrame")
        self._file_box.columnconfigure(0, weight=1)
        self._file_box.grid(row=1, column=0, sticky="ew", pady=(px(32), 0))
        self._panel_label(self._file_box, "Muted", text="File").grid(sticky="w")
        self._panel_label(self._file_box, "Strong", textvariable=self._file_name).grid(sticky="w")
        self._other_button = ttk.Button(
            self._file_box,
            text="Open another file",
            style="PanelSecondary.TButton",
            command=self._browse,
        )
        self._other_button.grid(sticky="ew", pady=(px(12), 0))

        self._save_box = self._build_save_box(panel)
        self._save_box.grid(row=2, column=0, sticky="ew", pady=(px(32), 0))
        self._panel_label(
            panel,
            "Muted",
            text="Works offline. Seeds stay in memory, and only encrypted backups are saved.",
        ).grid(row=4, column=0, sticky="sw")
        return panel

    def _build_save_box(self, parent: ttk.Frame) -> ttk.Frame:
        px = self._theme.px
        box = ttk.Frame(parent, style="Panel.TFrame")
        box.columnconfigure(0, weight=1)
        self._panel_label(box, "Muted", text="Create a backup for").grid(
            sticky="w", pady=(0, px(4))
        )
        for backup_format in FORMATS.values():
            ttk.Radiobutton(
                box,
                text=f"  {backup_format.app}",
                value=backup_format.app,
                variable=self._app,
                style="Panel.TRadiobutton",
            ).grid(sticky="ew")
        self._skip_button = ttk.Checkbutton(
            box,
            text="  Leave out failed accounts",
            variable=self._skip_failed,
            style="Panel.TCheckbutton",
            command=self._update_controls,
        )
        self._skip_button.grid(sticky="ew", pady=(px(10), 0))
        self._save_button = ttk.Button(
            box, text="Save backup", style="PanelPrimary.TButton", command=self._save
        )
        self._save_button.grid(sticky="ew", pady=(px(16), 0))
        self._panel_label(box, "Problem", textvariable=self._problem).grid(
            sticky="w", pady=(px(10), 0)
        )
        return box

    def _panel_label(self, parent: ttk.Frame, style: str, **options: Any) -> ttk.Label:
        width = self._theme.px(PANEL_WIDTH - 48)
        return ttk.Label(parent, style=f"Panel{style}.TLabel", wraplength=width, **options)

    def _build_start_page(self) -> ttk.Frame:
        px = self._theme.px
        page = ttk.Frame(self._root)
        page.columnconfigure(0, weight=1)
        # More space below than above keeps the content slightly over the middle.
        page.rowconfigure(0, weight=2)
        page.rowconfigure(2, weight=3)
        content = ttk.Frame(page)
        content.grid(row=1, column=0)
        width = px(440)
        ttk.Label(content, text="Move your Authy accounts", style="Heading.TLabel").grid(sticky="w")
        ttk.Label(
            content,
            text="Open the authenticator_tokens.json file that you saved from mitmproxy. You can "
            "also open an encrypted backup to see its codes.",
            style="Muted.TLabel",
            wraplength=width,
        ).grid(sticky="w", pady=(px(10), px(24)))
        self._browse_button = ttk.Button(
            content, text="Choose a file", style="Primary.TButton", command=self._browse
        )
        self._browse_button.grid(sticky="w")

        self._password_box = ttk.Frame(content)
        self._password_box.columnconfigure(0, weight=1)
        self._password_box.grid(sticky="ew")
        ttk.Label(self._password_box, textvariable=self._file_name, style="Strong.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(self._password_box, textvariable=self._password_label, style="Muted.TLabel").grid(
            row=1, column=0, sticky="w", pady=(px(18), px(6))
        )
        self._password_entry = ttk.Entry(
            self._password_box, textvariable=self._password, show="•", font=self._theme.body
        )
        self._password_entry.grid(row=2, column=0, sticky="ew")
        self._password_entry.bind("<Return>", lambda _event: self._open())
        self._open_button = ttk.Button(
            self._password_box, text="Decrypt", style="Primary.TButton", command=self._open
        )
        self._open_button.grid(row=2, column=1, padx=(px(10), 0))
        self._change_button = ttk.Button(
            self._password_box,
            text="Choose another file",
            style="Secondary.TButton",
            command=self._browse,
        )
        self._change_button.grid(row=3, column=0, sticky="w", pady=(px(18), 0))
        ttk.Label(
            content, textvariable=self._problem, style="Problem.TLabel", wraplength=width
        ).grid(sticky="w", pady=(px(16), 0))
        return page

    def _build_accounts_page(self) -> ttk.Frame:
        px = self._theme.px
        page = ttk.Frame(self._root)
        page.columnconfigure(0, weight=1)
        page.rowconfigure(3, weight=1)
        header = ttk.Frame(page, padding=(px(PADDING), px(22), px(PADDING), px(16)))
        header.columnconfigure(0, weight=1)
        header.grid(row=0, column=0, sticky="ew")
        ttk.Label(header, textvariable=self._summary, style="Heading.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        self._codes_button = ttk.Checkbutton(
            header, text="  Show codes", variable=self._show_codes, command=self._update_codes
        )
        self._codes_button.grid(row=0, column=1, sticky="e")
        self._notes_label = ttk.Label(header, textvariable=self._notes, style="Muted.TLabel")
        self._notes_label.grid(row=1, column=0, columnspan=2, sticky="w", pady=(px(6), 0))
        header.bind(
            "<Configure>",
            lambda event: self._notes_label.configure(wraplength=event.width - 2 * px(PADDING)),
        )
        # The line gets shorter until all codes change.
        self._time_line = tk.Canvas(
            page, height=px(3), background=self._theme.palette.line, highlightthickness=0
        )
        self._time_left = self._time_line.create_rectangle(0, 0, 0, 0, fill=ACCENT, width=0)
        self._time_line.grid(row=1, column=0, sticky="ew")
        self._list = AccountList(page, self._theme)
        self._list.grid(row=3, column=0, sticky="nsew")
        return page

    def _build_saved_page(self) -> ttk.Frame:
        px = self._theme.px
        page = ttk.Frame(self._root)
        page.columnconfigure(0, weight=1)
        page.rowconfigure(0, weight=2)
        page.rowconfigure(2, weight=3)
        content = ttk.Frame(page)
        content.grid(row=1, column=0)
        width = px(500)
        ttk.Label(content, text="Backup saved", style="Heading.TLabel").grid(sticky="w")
        ttk.Label(
            content,
            text="Store this password in your password manager now. It is not saved, and nobody "
            "can recover it.",
            style="Muted.TLabel",
            wraplength=width,
        ).grid(sticky="w", pady=(px(10), px(20)))
        row = ttk.Frame(content)
        row.columnconfigure(0, weight=1)
        row.grid(sticky="ew")
        self._password_field = ttk.Entry(
            row,
            textvariable=self._export_password,
            state="readonly",
            font=self._theme.password,
            width=30,
        )
        self._password_field.grid(row=0, column=0, sticky="ew")
        self._copy_button = ttk.Button(
            row, text="Copy", style="Primary.TButton", command=self._copy
        )
        self._copy_button.grid(row=0, column=1, padx=(px(10), 0))
        ttk.Label(content, textvariable=self._saved_text, wraplength=width).grid(
            sticky="w", pady=px(24)
        )
        ttk.Button(
            content,
            text="Back to the accounts",
            style="Secondary.TButton",
            command=lambda: self._show_page(self._accounts_page),
        ).grid(sticky="w")
        return page

    def _show_page(self, page: ttk.Frame) -> None:
        if self._page is self._saved_page:
            self._export_password.set("")
        self._page.grid_remove()
        self._page = page
        page.grid(row=0, column=1, sticky="nsew")
        self._update_controls()

    def _browse(self) -> None:
        name = filedialog.askopenfilename(
            parent=self._root,
            title="Choose the Authy file or a backup",
            filetypes=[("Authy files and backups", "*.json *.2fas"), ("All files", "*.*")],
        )
        if name:
            self._load(Path(name))

    def _load(self, path: Path) -> None:
        self._problem.set("")
        try:
            document = read_json(path)
            backup_format = find_format(document)
        except AuthyExportError as error:
            self._problem.set(str(error))
            return
        self._path, self._document, self._format = path, document, backup_format
        self._file_name.set(path.name)
        self._password_label.set("Export password" if backup_format else "Authy backup password")
        self._password.set("")
        self._show_result(DecryptionResult([], []))
        self._show_page(self._start_page)
        self._password_entry.focus_set()

    def _open(self) -> None:
        password = self._password.get()
        if self._busy or not self._path or not password:
            return
        document, backup_format = self._document, self._format

        def work() -> DecryptionResult:
            if backup_format:
                return DecryptionResult(backup_format.read(document, password), [])
            return decrypt_capture(parse_capture(document), password)

        self._start(self._open_button, "Decrypting…", work, self._opened)

    def _opened(self, result: DecryptionResult) -> None:
        self._password.set("")
        self._show_result(result)
        self._show_page(self._accounts_page)

    def _show_result(self, result: DecryptionResult) -> None:
        self._result = result
        self._show_codes.set(False)
        self._skip_failed.set(False)
        count = len(result.accounts)
        self._summary.set("1 account" if count == 1 else f"{count} accounts")
        self._notes.set("\n".join(self._describe(result)))
        _show(self._notes_label, bool(self._notes.get()))
        self._list.show(result.accounts, result.failures)
        self._update_codes()

    def _describe(self, result: DecryptionResult) -> list[str]:
        notes = []
        if result.failures:
            notes.append(f"{len(result.failures)} more could not be decrypted.")
        notes += [
            f"{', '.join(names)} have the same seed. Your new app may keep only one of them."
            for names in find_shared_seeds(result.accounts)
        ]
        if self._path and (risk := describe_sync_risk(self._path)):
            notes.append(risk)
        return notes

    def _save(self) -> None:
        backup_format = next(item for item in FORMATS.values() if item.app == self._app.get())
        name = filedialog.asksaveasfilename(
            parent=self._root,
            title=f"Save the encrypted backup for {backup_format.app}",
            initialfile=f"accounts{backup_format.suffix}",
            defaultextension=backup_format.suffix,
            filetypes=[(f"{backup_format.app} backup", f"*{backup_format.suffix}")],
            # The tool never replaces a file, so this question would be misleading.
            confirmoverwrite=False,
        )
        if not name:
            return
        path = Path(name)
        accounts, password = self._result.accounts, generate_password()

        def work() -> None:
            check_destination(path, backup_format.suffix)
            write_new_file(path, backup_format.export(accounts, password))

        def saved(_result: None) -> None:
            text = (
                f"1. Import {path.name} in {backup_format.app} and enter the password.\n"
                f"2. Compare every code. Keep Authy until all of them match.\n"
                f"3. Delete {self._file_name.get()}."
            )
            if risk := describe_sync_risk(path):
                text += f"\n\n{risk}"
            self._saved_text.set(text)
            self._copy_button.configure(text="Copy")
            self._show_page(self._saved_page)
            self._export_password.set(password)

        self._start(self._save_button, "Encrypting…", work, saved)

    def _copy(self) -> None:
        password = self._export_password.get()
        self._root.clipboard_clear()
        self._root.clipboard_append(password)
        self._copy_button.configure(text="Copied")
        self._root.after(CLIPBOARD_MILLISECONDS, self._clear_clipboard, password)

    def _clear_clipboard(self, password: str) -> None:
        # The clipboard can be empty or hold an image, which Tk reports as an error.
        with contextlib.suppress(tk.TclError):
            if self._root.clipboard_get() == password:
                self._root.clipboard_clear()

    def _refresh_codes(self) -> None:
        if self._show_codes.get():
            self._update_codes()
        self._refresh = self._root.after(REFRESH_MILLISECONDS, self._refresh_codes)

    def _update_codes(self) -> None:
        now, accounts = time.time(), self._result.accounts
        visible = self._show_codes.get()
        self._list.show_codes(now if visible else None)
        part = min((1 - now / item.period % 1 for item in accounts), default=0) if visible else 0
        width = self._time_line.winfo_width() * part
        self._time_line.coords(self._time_left, 0, 0, width, self._theme.px(3))

    def _start(
        self,
        button: ttk.Button,
        status: str,
        work: Callable[[], Result],
        done: Callable[[Result], None],
    ) -> None:
        """Run work outside the window's thread, then pass its result to done."""
        text = button.cget("text")
        button.configure(text=status)
        self._problem.set("")
        self._busy = True
        self._update_controls()
        future = self._worker.submit(work)

        def poll(future: Future[Result]) -> None:
            if not future.done():
                self._root.after(POLL_MILLISECONDS, poll, future)
                return
            button.configure(text=text)
            self._busy = False
            self._update_controls()
            try:
                result = future.result()
            except AuthyExportError as error:
                self._problem.set(str(error))
            else:
                done(result)

        poll(future)

    def _update_controls(self) -> None:
        ready = not self._busy
        opened = self._page is not self._start_page
        failures = self._result.failures
        _show(self._file_box, opened)
        # A backup can only be read here. Creating one needs the Authy file.
        _show(self._save_box, opened and self._format is None)
        _show(self._skip_button, bool(failures))
        _show(self._browse_button, self._path is None)
        _show(self._password_box, self._path is not None)
        for button in (self._browse_button, self._other_button, self._change_button):
            _enable(button, ready)
        _enable(self._open_button, ready)
        complete = not failures or self._skip_failed.get()
        _enable(self._save_button, ready and complete and bool(self._result.accounts))

    def _report_unexpected_error(self, kind: type[BaseException], *_details: object) -> None:
        # The message of an unknown error could contain account data.
        messagebox.showerror(TITLE, f"Unexpected error: {kind.__name__}", parent=self._root)

    def _close(self) -> None:
        # Closing during an export would hide the password of a finished backup.
        if not self._busy:
            self._root.after_cancel(self._refresh)
            self._worker.shutdown()
            self._root.destroy()


def _enable(widget: ttk.Widget, enabled: bool) -> None:
    widget.state(["!disabled" if enabled else "disabled"])


def _show(widget: ttk.Widget, visible: bool) -> None:
    if visible:
        widget.grid()
    else:
        widget.grid_remove()
