from __future__ import annotations

from textual.app import App

from ..engine.config import InstallConfig
from ..engine.disks import Disk
from ..engine.layout import LayoutOptions
from .screens import WelcomeScreen

CSS_TEXT = """
Screen { align: center middle; }
#box { width: 84; max-height: 100%; border: round $accent; padding: 1 2; }
.title { text-style: bold; margin-bottom: 1; }
.hint { color: $text-muted; margin-bottom: 1; }
.error { color: $error; height: auto; margin-top: 1; }
.buttons { height: auto; margin-top: 1; }
Button { margin-right: 2; }
OptionList { height: auto; max-height: 16; margin-bottom: 1; }
RadioSet { height: auto; margin-bottom: 1; }
Input { margin-bottom: 1; }
Label { margin-top: 1; }
#layout_summary { color: $text-muted; margin-top: 1; }
#confirm { width: 70; height: auto; border: thick $error; padding: 1 2; background: $surface; }
#progress { width: 100%; height: 1fr; padding: 1 2; }
#status { height: auto; margin-bottom: 1; }
#log { height: 1fr; border: round $accent; }
"""


class InstallerApp(App):
    TITLE = "LineOS Installer"
    CSS = CSS_TEXT
    BINDINGS = [("ctrl+q", "quit", "Quit")]

    def __init__(self) -> None:
        super().__init__()
        self.disk: Disk | None = None
        self.cfg: InstallConfig | None = None
        self.opts: LayoutOptions = LayoutOptions()

    def on_mount(self) -> None:
        self.push_screen(WelcomeScreen())
