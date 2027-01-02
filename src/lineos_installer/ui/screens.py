from __future__ import annotations

from rich.text import Text
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen, Screen
from textual.widgets import (
    Button, Footer, Header, Input, Label, OptionList, RadioButton, RadioSet, RichLog, Static,
)
from textual.widgets.option_list import Option

from ..engine import session
from ..engine.config import ConfigError, InstallConfig
from ..engine.layout import LayoutError, LayoutOptions, advanced_layout
from ..engine.preflight import WARN, blocking


def layout_text(opts: LayoutOptions) -> str:
    if opts.swap_mib:
        swap = f"swap partition {opts.swap_mib} MiB"
    elif opts.swap_file_mib:
        swap = f"swap file {opts.swap_file_mib} MiB"
    else:
        swap = "no swap"
    return f"Layout: EFI {opts.esp_mib} MiB, root {opts.root_fs}, {swap}"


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
        self.app.opts = LayoutOptions()   # a new disk starts from the default layout
        try:
            findings = session.preflight(disk)
        except Exception as exc:
            self.query_one("#error", Static).update(Text(f"Could not check this disk: {exc}"))
            return
        stops = blocking(findings)
        if stops:
            self.query_one("#error", Static).update(Text("\n".join(f.message for f in stops)))
            return
        if any(f.level == WARN for f in findings):
            self.app.push_screen(PreflightScreen(findings))
        else:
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
            yield Static("", id="layout_summary")
            yield Static("", id="error", classes="error")
            with Horizontal(classes="buttons"):
                yield Button("Layout options", id="layout")
                yield Button("Continue", id="continue", variant="primary")
                yield Button("Back", id="back")
        yield Footer()

    def on_screen_resume(self) -> None:
        self.query_one("#layout_summary", Static).update(Text(layout_text(self.app.opts)))

    def _value(self, widget_id: str) -> str:
        return self.query_one(f"#{widget_id}", Input).value

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self._continue()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "continue":
            self._continue()
        elif event.button.id == "layout":
            self.app.push_screen(AdvancedScreen())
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
            advanced_layout(self.app.disk, self.app.opts)
        except (ConfigError, LayoutError, ValueError) as exc:
            errors = exc.errors if isinstance(exc, ConfigError) else [str(exc)]
            error.update(Text("\n".join(errors)))
            return
        self.app.cfg = cfg
        self.app.push_screen(SummaryScreen())

    def action_back(self) -> None:
        self.app.pop_screen()


class AdvancedScreen(Screen):
    BINDINGS = [("escape", "back", "Back")]

    def compose(self):
        current = self.app.opts
        yield Header()
        with VerticalScroll(id="box"):
            yield Static("Disk layout", classes="title")
            yield Label("EFI partition size in MiB (256-2048)")
            yield Input(value=str(current.esp_mib), id="esp")
            yield Label("Root filesystem")
            yield RadioSet(
                RadioButton("ext4", value=current.root_fs == "ext4", id="fs-ext4"),
                RadioButton("xfs", value=current.root_fs == "xfs", id="fs-xfs"),
                RadioButton("btrfs (@ and @home subvolumes)", value=current.root_fs == "btrfs", id="fs-btrfs"),
                id="fs",
            )
            yield Label("Swap")
            yield RadioSet(
                RadioButton("No swap", value=not (current.swap_mib or current.swap_file_mib), id="sw-none"),
                RadioButton("Swap partition", value=bool(current.swap_mib), id="sw-part"),
                RadioButton("Swap file on root", value=bool(current.swap_file_mib), id="sw-file"),
                id="swap",
            )
            yield Label("Swap size in MiB (used if swap is chosen)")
            yield Input(value=str(current.swap_mib or current.swap_file_mib or 1024), id="swap_mib")
            yield Static("", id="error", classes="error")
            with Horizontal(classes="buttons"):
                yield Button("Save", id="save", variant="primary")
                yield Button("Back", id="back")
        yield Footer()

    def _text(self, widget_id: str) -> str:
        return self.query_one(f"#{widget_id}", Input).value.strip()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "save":
            self._save()
        else:
            self.action_back()

    def _save(self) -> None:
        error = self.query_one("#error", Static)
        try:
            esp = int(self._text("esp"))
            size = int(self._text("swap_mib"))
        except ValueError:
            error.update(Text("Sizes must be whole numbers of MiB."))
            return

        fs_button = self.query_one("#fs", RadioSet).pressed_button
        swap_button = self.query_one("#swap", RadioSet).pressed_button
        if fs_button is None or swap_button is None:
            error.update(Text("Choose a filesystem and a swap option."))
            return

        swap_kind = swap_button.id
        opts = LayoutOptions(
            esp_mib=esp,
            root_fs=fs_button.id.removeprefix("fs-"),
            swap_mib=size if swap_kind == "sw-part" else 0,
            swap_file_mib=size if swap_kind == "sw-file" else 0,
        )
        try:
            advanced_layout(self.app.disk, opts)
        except ValueError as exc:
            error.update(Text(str(exc)))
            return
        self.app.opts = opts
        self.app.pop_screen()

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
        lines = session.preview_lines(self.app.disk, self.app.cfg, self.app.opts)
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
            session.execute(
                self.app.disk, self.app.cfg, self.app.disk.path,
                self._from_worker, self.app.opts,
            )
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


class PreflightScreen(Screen):
    BINDINGS = [("escape", "back", "Back")]

    def __init__(self, findings) -> None:
        super().__init__()
        self.findings = findings

    def compose(self):
        yield Header()
        with VerticalScroll(id="box"):
            yield Static("Before you continue", classes="title")
            yield Static(Text("\n\n".join(f"{f.level.upper()}: {f.message}" for f in self.findings)))
            with Horizontal(classes="buttons"):
                yield Button("Continue", id="continue", variant="primary")
                yield Button("Back", id="back")
        yield Footer()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "continue":
            self.app.switch_screen(SystemScreen())
        else:
            self.action_back()

    def action_back(self) -> None:
        self.app.pop_screen()
