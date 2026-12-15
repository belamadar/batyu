import os
import time


def _since_process_start_ms() -> float | None:
    """Milliseconds since this process was started (Linux/Android only)."""
    try:
        with open("/proc/self/stat") as f:
            fields = f.read().rsplit(")", 1)[1].split()
        start_ticks = int(fields[19])  # field 22 of /proc/<pid>/stat, ticks since boot
        # /proc/uptime is not readable for Android apps; the clock is.
        now_s = time.clock_gettime(time.CLOCK_BOOTTIME)
        return (now_s - start_ticks / os.sysconf("SC_CLK_TCK")) * 1000
    except (OSError, ValueError, IndexError, AttributeError):
        return None


_AT_IMPORT = _since_process_start_ms()
_T0 = time.perf_counter()

import flet as ft  # noqa: E402

from core.catalogue import load_catalogue  # noqa: E402
from core.i18n import Translator  # noqa: E402
from core.storage import Storage, default_db_path  # noqa: E402


def _fmt(ms: float | None) -> str:
    return "n/a" if ms is None else f"{ms:.0f} ms"


def _core_check() -> str:
    """Temporary milestone 1 check that the data files and SQLite work on the phone."""
    try:
        catalogue = load_catalogue()
        with Storage(default_db_path()) as store:
            version = store.schema_version
            trips = len(store.list_trips())
        hu = Translator("hu")
        return (
            f"Catalogue: {len(catalogue.items)} items ({hu.item('socks')}, {hu.item('passport')})\n"
            f"Database: schema {version}, {trips} trips"
        )
    except Exception as e:  # shown on screen while testing
        return f"Core check failed: {e!r}"


def main(page: ft.Page):
    page.title = "Batyu"
    page.theme_mode = ft.ThemeMode.SYSTEM
    if not page.web and page.platform and page.platform.is_desktop():
        # Phone-sized window when developing with `flet run` on a computer.
        page.window.width, page.window.height = 412, 870
    at_main = _since_process_start_ms()
    flet_import_ms = (time.perf_counter() - _T0) * 1000
    page.add(
        ft.SafeArea(
            content=ft.Column(
                [
                    ft.Text("Batyu", size=32, weight=ft.FontWeight.BOLD),
                    ft.Text("Hello from Flet on Android."),
                    ft.Text(f"Process start to main.py: {_fmt(_AT_IMPORT)}"),
                    ft.Text(f"Process start to first page: {_fmt(at_main)}"),
                    ft.Text(f"main.py to first page: {flet_import_ms:.0f} ms"),
                    ft.Text(_core_check()),
                ]
            )
        )
    )


ft.run(main)
