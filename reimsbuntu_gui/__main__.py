"""Entry point: `reimsbuntu-gui` / `python3 -m reimsbuntu_gui`."""
from __future__ import annotations

import sys

from .app import ReimsbuntuApp

_USAGE = """reimsbuntu-gui — Reimsbuntu, standalone desktop shell, hardware controller and Reims VM hub

Usage:
  reimsbuntu-gui            open the window
  reimsbuntu-gui --tray     start hidden in the tray (used by the autostart entry)
  reimsbuntu-gui --help     this message
"""

def main(argv: list[str] | None = None) -> int:
    argv = sys.argv if argv is None else argv
    if "--help" in argv or "-h" in argv:
        print(_USAGE, end="")
        return 0
    tray = "--tray" in argv
    app = ReimsbuntuApp(start_hidden=tray)
    if tray and _already_running(app):

        print("reimsbuntu-gui: already running; leaving it as it is", flush=True)
        return 0

    return app.run([argv[0]] if argv else [])

def _already_running(app: ReimsbuntuApp) -> bool:
    """True when another instance already owns the app id. Imported here because
    the module header should not have to do the gi version dance for one call."""
    from gi.repository import GLib

    try:
        app.register(None)
    except GLib.Error:
        return False                                                     
    return app.get_is_remote()

if __name__ == "__main__":
    raise SystemExit(main())
