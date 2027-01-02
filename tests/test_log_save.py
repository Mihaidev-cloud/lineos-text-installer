from lineos_installer.engine.config import InstallConfig
from lineos_installer.engine.disks import Disk
from lineos_installer.engine.install import INSTALLED_LOG_PATH, build_install_plan, save_install_log
from lineos_installer.engine.layout import basic_layout
from lineos_installer.engine.runner import Runner
from lineos_installer.engine.safety import MountTracker

GIB = 1024**3


class RealRunner:
    dry_run = False


class DryRunner:
    dry_run = True


def test_save_copies_the_log_onto_the_new_system(tmp_path):
    src = tmp_path / "live.log"
    src.write_text("install line\n", encoding="utf-8")
    dest = tmp_path / "mnt" / "var" / "log" / "lineos-install.log"
    save_install_log(RealRunner(), src, dest)
    assert dest.read_text(encoding="utf-8") == "install line\n"


def test_save_in_dry_run_writes_nothing(tmp_path):
    src = tmp_path / "live.log"
    src.write_text("x\n", encoding="utf-8")
    dest = tmp_path / "dest" / "lineos-install.log"
    save_install_log(DryRunner(), src, dest)
    assert not dest.exists()


def test_missing_source_is_not_fatal(tmp_path):
    dest = tmp_path / "dest" / "lineos-install.log"
    save_install_log(RealRunner(), tmp_path / "missing.log", dest)
    assert not dest.exists()


def test_save_is_the_last_install_step():
    disk = Disk(path="/dev/sdb", size_bytes=10 * GIB, model="x", removable=False)
    cfg = InstallConfig(disk="/dev/sdb", hostname="lineos-vm", username="alice",
                        password="correct horse battery")
    runner = Runner(dry_run=True)
    plan = build_install_plan(runner, MountTracker(runner), disk, basic_layout(disk), cfg,
                              packages=["base"])
    assert plan.steps[-1].name == f"save install log to {INSTALLED_LOG_PATH}"
