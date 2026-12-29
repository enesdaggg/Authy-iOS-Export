"""The scrollable list of accounts and their current codes."""

import tkinter as tk
from collections.abc import Callable, Sequence
from tkinter import font, ttk
from typing import Literal

from authy_export.errors import InputError
from authy_export.gui.theme import TILES, Theme
from authy_export.labels import format_label
from authy_export.models import Account, Failure
from authy_export.totp import generate_code

ROW_HEIGHT = 64
TILE_SIZE = 38
PADDING = 28
CODE_WIDTH = 150


class AccountList(ttk.Frame):
    """Draw one row for each account. Failed accounts come first and show their problem."""

    def __init__(self, parent: tk.Misc, theme: Theme) -> None:
        """Create an empty list."""
        super().__init__(parent)
        self._theme = theme
        size = theme.px(TILE_SIZE)
        self._tiles = [theme.tile(size, color) for color in TILES]
        self._failed_tile = theme.tile(size, theme.palette.line)
        self._accounts: Sequence[Account] = ()
        self._codes: list[int] = []
        # The canvas item, its full text, its font and the space to keep free for a code.
        self._labels: list[tuple[int, str, font.Font, int]] = []
        self._strong = font.Font(self, font=theme.strong)
        self._small = font.Font(self, font=theme.small)

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self._canvas = tk.Canvas(
            self,
            background=theme.palette.background,
            highlightthickness=0,
            yscrollincrement=theme.px(ROW_HEIGHT) // 4,
        )
        self._scrollbar = ttk.Scrollbar(self, command=self._canvas.yview)
        self._canvas.configure(yscrollcommand=self._show_scrollbar)
        self._canvas.grid(row=0, column=0, sticky="nsew")
        self._scrollbar.grid(row=0, column=1, sticky="ns", padx=theme.px(4))
        self._canvas.bind("<Configure>", lambda _event: self._place())
        self._bind_scrolling()

    def show(self, accounts: Sequence[Account], failures: Sequence[Failure]) -> None:
        """Replace the content of the list."""
        self._canvas.delete("all")
        self._accounts, self._codes, self._labels = accounts, [], []
        for row, failure in enumerate(failures):
            self._draw_row(row, self._failed_tile, "!", failure.label, failure.reason)
        for row, account in enumerate(accounts, start=len(failures)):
            title = format_label(account.title, "")
            tile = self._tiles[row % len(self._tiles)]
            self._draw_row(row, tile, title[:1].upper(), title, format_label(account.detail, ""))
            code = self._canvas.create_text(0, self._middle(row), anchor="e", tags="code")
            self._codes.append(code)
        self._place()
        self._canvas.yview_moveto(0)

    def show_codes(self, now: float | None) -> None:
        """Show the codes of a point in time, or hide them."""
        colors = self._theme.palette
        for item, account in zip(self._codes, self._accounts, strict=True):
            text = "••• •••" if now is None else _format_code(account, now)
            color = colors.muted if now is None else colors.text
            self._canvas.itemconfigure(item, text=text, fill=color, font=self._theme.figures)

    def codes(self) -> list[str]:
        """Return the texts in the code column."""
        return [str(self._canvas.itemcget(item, "text")) for item in self._codes]  # type: ignore[no-untyped-call]

    def _middle(self, row: int) -> int:
        return self._theme.px(ROW_HEIGHT) * row + self._theme.px(ROW_HEIGHT) // 2

    def _draw_row(
        self, row: int, tile: tk.PhotoImage, letter: str, title: str, detail: str
    ) -> None:
        theme, colors, canvas = self._theme, self._theme.palette, self._canvas
        middle, left, size = self._middle(row), theme.px(PADDING), theme.px(TILE_SIZE)
        canvas.create_image(left, middle, image=tile, anchor="w")
        letter_color = colors.text if tile is self._failed_tile else "#ffffff"
        canvas.create_text(
            left + size // 2, middle, text=letter, fill=letter_color, font=theme.title
        )
        text_left, offset = left + size + theme.px(14), theme.px(10) if detail else 0
        label = canvas.create_text(
            text_left, middle - offset, anchor="w", fill=colors.text, font=theme.strong
        )
        code_width = 0 if tile is self._failed_tile else theme.px(CODE_WIDTH)
        self._labels.append((label, title, self._strong, code_width))
        if detail:
            color = colors.problem if tile is self._failed_tile else colors.muted
            label = canvas.create_text(
                text_left, middle + offset, anchor="w", fill=color, font=theme.small
            )
            self._labels.append((label, detail, self._small, code_width))
        bottom = middle + theme.px(ROW_HEIGHT) // 2
        canvas.create_line(text_left, bottom, text_left, bottom, fill=colors.line, tags="line")

    def _place(self) -> None:
        """Adapt the rows to the width of the list."""
        canvas = self._canvas
        right = canvas.winfo_width() - self._theme.px(PADDING)
        for item in canvas.find_withtag("code"):
            canvas.coords(item, right, canvas.coords(item)[1])
        for item in canvas.find_withtag("line"):
            left, top, _, _ = canvas.coords(item)
            canvas.coords(item, left, top, max(right, left), top)
        for item, text, text_font, code_width in self._labels:
            room = right - code_width - int(canvas.coords(item)[0])
            canvas.itemconfigure(item, text=_shorten(text, text_font, room))
        height = canvas.bbox("all")[3] if canvas.find_all() else 0
        canvas.configure(scrollregion=(0, 0, 0, max(height, canvas.winfo_height())))

    def _show_scrollbar(self, first: float, last: float) -> None:
        self._scrollbar.set(first, last)
        if float(first) <= 0 and float(last) >= 1:
            self._scrollbar.grid_remove()
        else:
            self._scrollbar.grid()

    def _bind_scrolling(self) -> None:
        canvas = self._canvas

        def scroll(amount: int, unit: Literal["units", "pages"]) -> Callable[[object], None]:
            return lambda _event: canvas.yview_scroll(amount, unit)

        # Windows reports 120 units for each step of the wheel, macOS reports 1.
        canvas.bind(
            "<MouseWheel>",
            lambda event: canvas.yview_scroll(
                -round(event.delta / 40) if abs(event.delta) >= 40 else -event.delta, "units"
            ),
        )
        canvas.bind("<Button-4>", scroll(-3, "units"))
        canvas.bind("<Button-5>", scroll(3, "units"))
        canvas.bind("<Button-1>", lambda _event: canvas.focus_set())
        canvas.bind("<Up>", scroll(-4, "units"))
        canvas.bind("<Down>", scroll(4, "units"))
        canvas.bind("<Prior>", scroll(-1, "pages"))
        canvas.bind("<Next>", scroll(1, "pages"))
        canvas.configure(takefocus=True)


def _shorten(text: str, text_font: font.Font, width: int) -> str:
    """Cut a text that does not fit, and mark the cut."""
    if text_font.measure(text) <= width:
        return text
    while text and text_font.measure(text + "…") > width:
        text = text[:-1]
    return text + "…"


def _format_code(account: Account, now: float) -> str:
    try:
        code = generate_code(account, now)
    except InputError:
        return "?"
    middle = len(code) // 2
    return f"{code[:middle]} {code[middle:]}"
