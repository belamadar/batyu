import os

import flet as ft

from core.catalogue import load_catalogue
from core.i18n import Translator, available_languages, pick_language
from core.storage import Storage, default_db_path
from ui.app import App

# Seed colour for the light and dark Material colour schemes.
SEED_COLOUR = "#3F6E5A"


async def _device_languages(page: ft.Page) -> list[str]:
    """Language codes the device prefers, most preferred first."""
    codes = []
    try:
        info = await page.get_device_info()
        codes = [loc.language_code for loc in (info.locales if info else [])]
    except Exception:  # not every platform reports locales
        pass
    if lang := os.environ.get("LANG"):  # desktop fallback, e.g. hu_HU.UTF-8
        codes.append(lang.split(".")[0])
    return codes


async def main(page: ft.Page):
    page.title = "Batyu"
    page.theme_mode = ft.ThemeMode.SYSTEM
    page.theme = ft.Theme(color_scheme_seed=SEED_COLOUR)
    page.dark_theme = ft.Theme(color_scheme_seed=SEED_COLOUR)
    if not page.web and page.platform and page.platform.is_desktop():
        # Phone-sized window when developing with `flet run` on a computer.
        page.window.width, page.window.height = 412, 870

    storage = Storage(default_db_path())
    language = storage.get_setting("language") or pick_language(await _device_languages(page))
    page.locale_configuration = ft.LocaleConfiguration(
        supported_locales=[ft.Locale(code) for code in available_languages()],
        current_locale=ft.Locale(language),
    )
    App(page, storage, load_catalogue(), Translator(language)).start()


ft.run(main)
