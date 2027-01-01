from __future__ import annotations

from rich.text import Text
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen, Screen
from textual.widgets import Button, Footer, Header, Input, Label, OptionList, RichLog, Static
from textual.widgets.option_list import Option

from ..engine import session
from ..engine.config import ConfigError, InstallConfig


class WelcomeScreen(Screen):
    def compose(self):
        yield Header()
        with Vertical(id="box"):
            yield Static("LineOS installer", classes="title")
            yield Static(
                "Installs a base Arch Linux system onto a disk. Nothing is changed "
                "until you type the device name on the confirmation screen.",
                classes="hint",
            )
            with Horizontal(classes="buttons"):
                yield Button("Start", id="start", variant="primary")
                yield Button("Quit", id="quit")
        yield Footer()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "start":
            self.app.push_screen(DiskScreen())
        else:
            self.app.exit()


class DiskScreen(Screen):
    BINDINGS = [("escape", "back", "Back")]

    def compose(self):
        yield Header()
        with Vertical(id="box"):
            yield Static("Choose the disk to erase and install onto", classes="title")
            yield OptionList(id="disks")
            yield Static("", id="error", classes="error")
            with Horizontal(classes="buttons"):
                yield Button("Back", id="back")
        yield Footer()

    def on_mount(self) -> None:
        self._disks: dict[str, object] = {}
        error = self.query_one("#error", Static)
        try:
            disks = session.available_disks()
        except Exception as exc:
            error.update(Text(f"Could not read disks: {exc}"))
            return
        if not disks:
            error.update(Text("No disks found."))
        options = self.query_one("#disks", OptionList)
        for d in disks:
            self._disks[d.path] = d
            state = "in use" if d.in_use else "free"
            label = f"{d.path}   {d.size_bytes / 1024**3:.1f} GiB   {d.model or '-'}   ({state})"
            options.add_option(Option(label, id=d.path, disabled=d.in_use))

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        disk = self._disks.get(event.option.id)
        if disk is None:
            return
        self.app.disk = disk
        self.app.push_screen(SystemScreen())

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.action_back()

    def action_back(self) -> None:
        self.app.pop_screen()


class SystemScreen(Screen):
    BINDINGS = [("escape", "back", "Back")]

    def compose(self):
        yield Header()
        with VerticalScroll(id="box"):
            yield Static("Your account and system", classes="title")
            yield Label("Username")
            yield Input(id="username", placeholder="e.g. alice")
            yield Label("Password (at least 8 characters)")
            yield Input(id="password", password=True)
            yield Label("Repeat password")
            yield Input(id="password2", password=True)
            yield Label("Hostname")
            yield Input(value="lineos-vm", id="hostname")
            yield Label("Timezone")
            yield Input(value="UTC", id="timezone", placeholder="e.g. Europe/Bucharest")
            yield Label("Keymap")
            yield Input(value="us", id="keymap")
            yield Label("Locale")
            yield Input(value="en_US.UTF-8", id="locale")
            yield Static("", id="error", classes="error")
            with Horizontal(classes="buttons"):
                yield Button("Continue", id="continue", variant="primary")
                yield Button("Back", id="back")
        yield Footer()

    def _value(self, widget_id: str) -> str:
        return self.query_one(f"#{widget_id}", Input).value

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self._continue()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "continue":
            self._continue()
        else:
            self.action_back()

    def _continue(self) -> None:
        error = self.query_one("#error", Static)
        password = self._value("password")
        if password != self._value("password2"):
            error.update(Text("The passwords do not match."))
            return
        cfg = InstallConfig(
            disk=self.app.disk.path,
            hostname=self._value("hostname").strip(),
            username=self._value("username").strip(),
            password=password,
            timezone=self._value("timezone").strip(),
            keymap=self._value("keymap").strip(),
            locale=self._value("locale").strip(),
        )
        try:
            cfg.validate()
        except ConfigError as exc:
            error.update(Text("\n".join(exc.errors)))
            return
        self.app.cfg = cfg
        self.app.push_screen(SummaryScreen())

    def action_back(self) -> None:
        self.app.pop_screen()


class SummaryScreen(Screen):
    BINDINGS = [("escape", "back", "Back")]

    def compose(self):
        yield Header()
        with VerticalScroll(id="box"):
            yield Static("Review before installing", classes="title")
            yield Static("", id="summary")
            with Horizontal(classes="buttons"):
                yield Button("Erase and install", id="install", variant="error")
                yield Button("Back", id="back")
        yield Footer()

    def on_mount(self) -> None:
        lines = session.preview_lines(self.app.disk, self.app.cfg)
        self.query_one("#summary", Static).update(Text("\n".join(lines)))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "install":
            self.app.push_screen(ConfirmScreen(self.app.disk.path), self._confirmed)
        else:
            self.action_back()

    def _confirmed(self, ok: bool | None) -> None:
        if ok:
            self.app.switch_screen(ProgressScreen())

    def action_back(self) -> None:
        self.app.pop_screen()


class ConfirmScreen(ModalScreen[bool]):
    BINDINGS = [("escape", "cancel", "Cancel")]

    def __init__(self, device: str) -> None:
        super().__init__()
        self.device = device

    def compose(self):
        with Vertical(id="confirm"):
            yield Static(Text(f"Every file on {self.device} will be erased. Type the device name to continue."))
            yield Input(placeholder=self.device, id="typed")
            yield Static("", id="error", classes="error")
            with Horizontal(classes="buttons"):
                yield Button("Erase", id="erase", variant="error")
                yield Button("Cancel", id="cancel")

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self._try()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "erase":
            self._try()
        else:
            self.dismiss(False)

    def _try(self) -> None:
        typed = self.query_one("#typed", Input).value.strip()
        if typed == self.device:
            self.dismiss(True)
        else:
            self.query_one("#error", Static).update(
                Text(f"That does not match {self.device}. Nothing was changed.")
            )

    def action_cancel(self) -> None:
        self.dismiss(False)


class ProgressScreen(Screen):
    BINDINGS = [("ctrl+q", "refuse", "Quit")]

    def compose(self):
        yield Header()
        with Vertical(id="progress"):
            yield Static("Installing. This can take several minutes.", id="status")
            yield RichLog(id="log", markup=False, wrap=True, max_lines=5000)
            with Horizontal(classes="buttons"):
                yield Button("Exit", id="exit", variant="primary", disabled=True)
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#log", RichLog).write(f"Log file: {session.LOG_PATH}")
        self.run_worker(self._work, thread=True, exclusive=True)

    def _work(self) -> None:
        # Runs in a worker thread. UI updates go back through call_from_thread.
        try:
            session.execute(self.app.disk, self.app.cfg, self.app.disk.path, self._from_worker)
        except Exception as exc:
            self.app.call_from_thread(self._finish, exc)
        else:
            self.app.call_from_thread(self._finish, None)

    def _from_worker(self, step) -> None:
        self.app.call_from_thread(self._show_step, step.name, step.status)

    def _show_step(self, name: str, status: str) -> None:
        self.query_one("#log", RichLog).write(f"[{status}] {name}")

    def _finish(self, exc: Exception | None) -> None:
        status = self.query_one("#status", Static)
        if exc is None:
            status.update(Text(
                "Installed. Mounts are cleaned up. Exit, remove the ISO from the VM's "
                "optical drive, then boot the disk."
            ))
        else:
            status.update(Text(f"Failed: {exc}\nSee the log: {session.LOG_PATH}"))
        self.query_one("#exit", Button).disabled = False

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.app.exit()

    def action_refuse(self) -> None:
        self.notify("Install in progress. Wait for it to finish.", severity="warning")
