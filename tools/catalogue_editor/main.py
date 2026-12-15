"""Batyu catalogue editor: a desktop window for the item catalogue and its
translations.

    uv run python tools/catalogue_editor/main.py          # desktop window
    uv run python tools/catalogue_editor/main.py --web    # in the browser instead

It edits src/data/catalogue.json and src/data/i18n/*.json in place. Afterwards,
run the tests (uv run pytest -q), then commit and push.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]

import flet as ft  # noqa: E402

from catalogue_editor.document import Document  # noqa: E402
from catalogue_editor.editor import Editor  # noqa: E402

SEED_COLOUR = "#3F6E5A"


def main(page: ft.Page) -> None:
    page.title = "Batyu catalogue"
    page.theme_mode = ft.ThemeMode.SYSTEM
    page.theme = ft.Theme(color_scheme_seed=SEED_COLOUR)
    page.dark_theme = ft.Theme(color_scheme_seed=SEED_COLOUR)
    page.padding = 0
    editor = Editor(page, Document())
    page.on_keyboard_event = editor.keyboard
    if not page.web:
        page.window.width, page.window.height = 1440, 900
        page.window.min_width, page.window.min_height = 1000, 600
        page.window.prevent_close = True
        page.window.on_event = editor.window_event
    page.add(editor.root)


if __name__ == "__main__":
    web = "--web" in sys.argv
    port = next((int(a.split("=")[1]) for a in sys.argv if a.startswith("--port=")), 0)
    ft.run(main, assets_dir=str(ROOT / "src" / "assets"), port=port,
           view=ft.AppView.WEB_BROWSER if web else ft.AppView.FLET_APP)
