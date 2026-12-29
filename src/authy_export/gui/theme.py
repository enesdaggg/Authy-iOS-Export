"""Colors, fonts and widget styles of the window."""

import contextlib
import sys
import tkinter as tk
from dataclasses import dataclass
from tkinter import font, ttk
from typing import Any

from authy_export.gui.shapes import Shape, box, draw, ring

ACCENT = "#e5ae38"
ACCENT_HOVER = "#f0c05c"
ON_ACCENT = "#1b2a30"
# Backgrounds of the letter tiles. White text is readable on all of them.
TILES = ("#2c6e80", "#53723a", "#7b4f75", "#9a5238", "#4f6480")


@dataclass(frozen=True)
class Palette:
    """The colors that differ between light and dark mode."""

    background: str
    text: str
    muted: str
    line: str
    field: str
    field_line: str
    problem: str
    panel: str
    panel_text: str = "#ffffff"
    panel_muted: str = "#a9c4cc"
    panel_line: str = "#3b6673"


LIGHT = Palette(
    background="#f7f9fa",
    text="#14232b",
    muted="#5a6c76",
    line="#dce3e7",
    field="#ffffff",
    field_line="#aebcc4",
    problem="#a83226",
    panel="#12414f",
)
DARK = Palette(
    background="#17242b",
    text="#e9eff2",
    muted="#93a7b1",
    line="#273a44",
    field="#1f3039",
    field_line="#4b626e",
    problem="#f0998c",
    panel="#0d303b",
)


class Theme:
    """Create the styles in a window and keep the images that they use alive."""

    def __init__(self, root: tk.Tk, palette: Palette | None = None, scale: float = 0) -> None:
        """Follow the light or dark mode and the resolution of the system by default."""
        self.palette = palette or (DARK if _prefers_dark(root) else LIGHT)
        self.scale = scale or root.winfo_fpixels("1i") / 96
        self._root = root
        self._images: list[tk.PhotoImage] = []

        families = set(font.families(root))
        body = font.nametofont("TkDefaultFont").actual("family")
        # DIN typefaces were made for signs, so their digits are easy to compare at a glance.
        figures = next(
            (name for name in ("Bahnschrift", "DIN Alternate") if name in families), body
        )
        fixed = next(
            (name for name in ("Cascadia Mono", "Menlo") if name in families),
            font.nametofont("TkFixedFont").actual("family"),
        )
        self.body = (body, -self.px(14))
        self.strong = (body, -self.px(14), "bold")
        self.small = (body, -self.px(12))
        self.heading = (figures, -self.px(30))
        self.title = (figures, -self.px(20))
        self.figures = (figures, -self.px(24))
        self.password = (fixed, -self.px(19))

        self.logo = self._draw_logo(self.px(40))
        root.configure(background=self.palette.background)
        root.iconphoto(True, self._draw_logo(64), self._draw_logo(32))
        self._create_styles()
        _color_title_bar(root, self.palette)

    def px(self, value: float) -> int:
        """Convert a length to the resolution of the screen."""
        return round(value * self.scale)

    def tile(self, size: int, color: str) -> tk.PhotoImage:
        """Return a square with rounded corners."""
        return self._image(size, size, [(box(0, 0, size, size, size * 0.24), color)])

    def _image(self, width: int, height: int, layers: list[tuple[Shape, str]]) -> tk.PhotoImage:
        image = tk.PhotoImage(master=self._root, data=draw(width, height, layers))
        self._images.append(image)
        return image

    def _draw_logo(self, size: int) -> tk.PhotoImage:
        """Draw a key."""

        def part(left: float, top: float, right: float, bottom: float, radius: float) -> Shape:
            return box(*(value * size for value in (left, top, right, bottom, radius)))

        return self._image(
            size,
            size,
            [
                (part(0, 0, 1, 1, 0.24), ACCENT),
                (ring(0.34 * size, 0.5 * size, 0.135 * size, 0.09 * size), ON_ACCENT),
                (part(0.46, 0.455, 0.84, 0.545, 0.02), ON_ACCENT),
                (part(0.62, 0.5, 0.7, 0.65, 0.02), ON_ACCENT),
                (part(0.76, 0.5, 0.84, 0.68, 0.02), ON_ACCENT),
            ],
        )

    def _plate(self, fill: str, line: str, width: float = 1) -> tk.PhotoImage:
        """Return a small rounded plate. Tk stretches its middle to the size of a widget."""
        size, radius, edge = self.px(24), self.px(7), max(self.px(width), 1)
        return self._image(
            size,
            size,
            [
                (box(0, 0, size, size, radius), line),
                (box(edge, edge, size - edge, size - edge, radius - edge), fill),
            ],
        )

    def _switch(self, track: str, knob: str, on: bool, focus: str = "") -> tk.PhotoImage:
        width, height, gap = self.px(38), self.px(22), self.px(4)
        left = width - height + gap if on else gap
        knob_shape = box(left, gap, left + height - 2 * gap, height - gap, height / 2 - gap)
        layers = [(box(0, 0, width, height, height / 2), track), (knob_shape, knob)]
        if focus:
            edge = self.px(2)
            inner = box(edge, edge, width - edge, height - edge, height / 2 - edge)
            layers = [(box(0, 0, width, height, height / 2), focus), (inner, track), layers[1]]
        return self._image(width, height, layers)

    def _radio(self, line: str, dot: str) -> tk.PhotoImage:
        size = self.px(18)
        layers = [(ring(size / 2, size / 2, size / 2 - self.px(1.5), self.px(2)), line)]
        if dot:
            inset = self.px(5)
            layers.append((box(inset, inset, size - inset, size - inset, size / 2 - inset), dot))
        return self._image(size, size, layers)

    def _create_styles(self) -> None:
        colors, px = self.palette, self.px
        style = ttk.Style(self._root)
        # Unlike the native themes, this one accepts custom colors on every system.
        style.theme_use("clam")
        style.configure(
            ".", background=colors.background, foreground=colors.text, font=self.body, borderwidth=0
        )
        style.configure("Panel.TFrame", background=colors.panel)
        style.configure("Line.TFrame", background=colors.line)
        labels = {
            "Heading": (colors.text, self.heading),
            "Title": (colors.text, self.title),
            "Strong": (colors.text, self.strong),
            "Muted": (colors.muted, self.body),
            "Problem": (colors.problem, self.body),
        }
        for name, (color, label_font) in labels.items():
            style.configure(f"{name}.TLabel", foreground=color, font=label_font)
        panel_labels = {
            "Title": (colors.panel_text, self.title),
            "Strong": (colors.panel_text, self.strong),
            "Muted": (colors.panel_muted, self.body),
            "Problem": ("#ffc9bf", self.body),
        }
        for name, (color, label_font) in panel_labels.items():
            style.configure(
                f"Panel{name}.TLabel", background=colors.panel, foreground=color, font=label_font
            )

        self._create_button(
            style,
            "Primary",
            images=[
                self._plate(ACCENT, ACCENT),
                ("disabled", self._plate(colors.line, colors.line)),
                ("focus", self._plate(ACCENT, colors.text, 2)),
                ("active", self._plate(ACCENT_HOVER, ACCENT_HOVER)),
            ],
            colors=(ON_ACCENT, colors.muted),
        )
        self._create_button(
            style,
            "PanelPrimary",
            images=[
                self._plate(ACCENT, ACCENT),
                ("disabled", self._plate(colors.panel, colors.panel_line)),
                ("focus", self._plate(ACCENT, colors.panel_text, 2)),
                ("active", self._plate(ACCENT_HOVER, ACCENT_HOVER)),
            ],
            colors=(ON_ACCENT, colors.panel_muted),
            background=colors.panel,
        )
        self._create_button(
            style,
            "Secondary",
            images=[
                self._plate(colors.field, colors.field_line),
                ("focus", self._plate(colors.field, colors.text, 2)),
                ("active", self._plate(colors.line, colors.field_line)),
            ],
            colors=(colors.text, colors.muted),
        )
        self._create_button(
            style,
            "PanelSecondary",
            images=[
                self._plate(colors.panel, colors.panel_line),
                ("focus", self._plate(colors.panel, colors.panel_text, 2)),
                ("active", self._plate(colors.panel_line, colors.panel_line)),
            ],
            colors=(colors.panel_text, colors.panel_muted),
            background=colors.panel,
        )

        style.element_create(
            "Rounded.field",
            "image",
            self._plate(colors.field, colors.field_line),
            ("focus", self._plate(colors.field, ACCENT, 2)),
            border=px(8),
            padding=0,
            sticky="nsew",
        )
        style.layout("TEntry", _nest("Rounded.field", "Entry.padding", "Entry.textarea"))
        style.configure(
            "TEntry",
            padding=(px(12), px(9)),
            insertcolor=colors.text,
            selectbackground=ACCENT,
            selectforeground=ON_ACCENT,
        )
        # The base theme gives read-only fields another background, which shows at the corners.
        style.map("TEntry", background=[("", colors.background)])

        self._create_toggle(
            style,
            "TCheckbutton",
            off=self._switch(colors.field_line, colors.background, on=False),
            on=self._switch(ACCENT, ON_ACCENT, on=True),
            off_focus=self._switch(colors.field_line, colors.background, False, colors.text),
            on_focus=self._switch(ACCENT, ON_ACCENT, True, colors.text),
            colors=(colors.text, colors.background),
        )
        self._create_toggle(
            style,
            "Panel.TCheckbutton",
            off=self._switch(colors.panel_line, colors.panel_text, on=False),
            on=self._switch(ACCENT, ON_ACCENT, on=True),
            off_focus=self._switch(colors.panel_line, colors.panel_text, False, colors.panel_text),
            on_focus=self._switch(ACCENT, ON_ACCENT, True, colors.panel_text),
            colors=(colors.panel_text, colors.panel),
        )
        self._create_toggle(
            style,
            "Panel.TRadiobutton",
            off=self._radio(colors.panel_muted, ""),
            on=self._radio(ACCENT, ACCENT),
            off_focus=self._radio(colors.panel_text, ""),
            on_focus=self._radio(colors.panel_text, ACCENT),
            colors=(colors.panel_text, colors.panel),
        )

        width = px(8)
        thumb = [(box(0, 0, width, 3 * width, width / 2), colors.field_line)]
        style.element_create(
            "Slim.thumb",
            "image",
            self._image(width, 3 * width, thumb),
            border=(0, width // 2 + 1),
            sticky="ns",
        )
        style.layout("Vertical.TScrollbar", _nest("Vertical.Scrollbar.trough", "Slim.thumb"))
        style.configure(
            "Vertical.TScrollbar",
            troughcolor=colors.background,
            bordercolor=colors.background,
            lightcolor=colors.background,
            darkcolor=colors.background,
        )

    def _create_button(
        self,
        style: ttk.Style,
        name: str,
        # The normal image, followed by pairs of a state and its image.
        images: list[Any],
        colors: tuple[str, str],
        background: str = "",
    ) -> None:
        style.element_create(
            f"{name}.plate",
            "image",
            *images,
            border=self.px(8),
            padding=0,
            sticky="nsew",
        )
        # Without a sticky side, the text stays in the middle.
        layout = _nest(f"{name}.plate", "Button.padding", "Button.label", inner_sticky="")
        style.layout(f"{name}.TButton", layout)
        style.configure(
            f"{name}.TButton",
            font=self.strong,
            padding=(self.px(16), self.px(9)),
            background=background or self.palette.background,
            foreground=colors[0],
            anchor="center",
        )
        # The base theme changes the background of buttons, which would show at the corners.
        style.map(
            f"{name}.TButton",
            background=[("", background or self.palette.background)],
            foreground=[("disabled", colors[1])],
        )

    def _create_toggle(
        self,
        style: ttk.Style,
        name: str,
        off: tk.PhotoImage,
        on: tk.PhotoImage,
        off_focus: tk.PhotoImage,
        on_focus: tk.PhotoImage,
        colors: tuple[str, str],
    ) -> None:
        kind = "Radiobutton" if "Radio" in name else "Checkbutton"
        style.element_create(
            f"{name}.mark",
            "image",
            off,
            ("selected", "focus", on_focus),
            ("focus", off_focus),
            ("selected", on),
        )
        style.layout(
            name,
            [
                (
                    f"{kind}.padding",
                    {
                        "children": [
                            (f"{name}.mark", {"side": "left", "sticky": ""}),
                            (f"{kind}.label", {"side": "left", "sticky": "nsew"}),
                        ],
                        "sticky": "nsew",
                    },
                )
            ],
        )
        text, background = colors
        style.configure(name, foreground=text, background=background, padding=(0, self.px(5)))
        style.map(name, background=[("", background)], foreground=[("", text)])


def _nest(*elements: str, inner_sticky: str = "nsew") -> Any:
    """Return a widget layout in which each element contains the next one."""
    layout: Any = [(elements[-1], {"sticky": inner_sticky})]
    for element in reversed(elements[:-1]):
        layout = [(element, {"children": layout, "sticky": "nsew"})]
    return layout


def _prefers_dark(root: tk.Tk) -> bool:
    if sys.platform == "win32":
        import winreg

        key = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        with (
            contextlib.suppress(OSError),
            winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as settings,
        ):
            return bool(winreg.QueryValueEx(settings, "AppsUseLightTheme")[0] == 0)
    if sys.platform == "darwin":
        with contextlib.suppress(tk.TclError):
            return bool(root.tk.call("::tk::unsupported::MacWindowStyle", "isdark", "."))
    return False


def _color_title_bar(root: tk.Tk, palette: Palette) -> None:
    """Give the title bar the background of the window. Only Windows 11 supports this."""
    if sys.platform == "win32":
        import ctypes

        def swap(color: str) -> int:
            red, green, blue = bytes.fromhex(color[1:])
            return red | green << 8 | blue << 16

        root.update_idletasks()
        handle = ctypes.windll.user32.GetParent(root.winfo_id())
        # DWMWA_USE_IMMERSIVE_DARK_MODE, DWMWA_CAPTION_COLOR and DWMWA_TEXT_COLOR.
        attributes = {20: palette is DARK, 35: swap(palette.background), 36: swap(palette.text)}
        for attribute, value in attributes.items():
            number = ctypes.c_int(value)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                handle, attribute, ctypes.byref(number), ctypes.sizeof(number)
            )
