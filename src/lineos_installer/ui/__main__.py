from __future__ import annotations

import sys


def main() -> int:
    try:
        from .app import InstallerApp
    except ImportError:
        print("Textual is not installed. On Arch: pacman -S python-textual", file=sys.stderr)
        return 1
    InstallerApp().run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
