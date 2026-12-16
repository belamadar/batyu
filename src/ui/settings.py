"""Settings: language, theme, and a backup of everything as one JSON file."""

from __future__ import annotations

import json
from datetime import date
from typing import TYPE_CHECKING

import flet as ft

from core.i18n import available_languages, load_strings
from core.storage import StorageError

if TYPE_CHECKING:
    from ui.app import App

DEVICE = "device"


def language_name(code: str) -> str:
    """A language's name in that language ("Magyar"), from its own file."""
    return load_strings(code).get("ui.language_name") or code


def _heading(text: str) -> ft.Control:
    return ft.Text(text, size=17, weight=ft.FontWeight.W_600, color=ft.Colors.PRIMARY)


class SettingsScreen:
    def __init__(self, app: App):
        t = app.t
        self.app = app
        self.language = ft.RadioGroup(
            value=app.language_setting or DEVICE,
            on_change=self._language_changed,
            content=ft.Column(spacing=0, controls=[
                ft.Radio(value=DEVICE, label=t("ui.device_language")),
                *[ft.Radio(value=code, label=language_name(code))
                  for code in available_languages()],
            ]),
        )
        self.theme = ft.RadioGroup(
            value=app.theme_setting,
            on_change=self._theme_changed,
            content=ft.Column(spacing=0, controls=[
                ft.Radio(value="system", label=t("ui.theme_system")),
                ft.Radio(value="light", label=t("ui.theme_light")),
                ft.Radio(value="dark", label=t("ui.theme_dark")),
            ]),
        )
        muted = ft.Colors.ON_SURFACE_VARIANT
        self.view = ft.View(
            route="/settings",
            padding=0,
            appbar=ft.AppBar(title=ft.Text(t("ui.settings"))),
            controls=[ft.ListView(
                expand=True,
                spacing=8,
                padding=ft.Padding.only(left=16, right=16, top=12, bottom=32),
                controls=[
                    _heading(t("ui.language")),
                    self.language,
                    ft.Divider(),
                    _heading(t("ui.theme")),
                    self.theme,
                    ft.Divider(),
                    _heading(t("ui.backup")),
                    ft.Text(t("ui.backup_text"), color=muted),
                    ft.Row(wrap=True, spacing=8, run_spacing=8, controls=[
                        ft.FilledTonalButton(t("ui.export_backup"), icon=ft.Icons.UPLOAD_FILE,
                                             on_click=self.export_backup),
                        ft.OutlinedButton(t("ui.import_backup"), icon=ft.Icons.RESTORE,
                                          on_click=self.import_backup),
                    ]),
                    ft.Divider(),
                    ft.Text(t("ui.about"), size=13, color=muted),
                ],
            )],
        )

    def _language_changed(self, e) -> None:
        value = e.control.value
        self.app.set_language(None if value == DEVICE else value)

    def _theme_changed(self, e) -> None:
        self.app.set_theme(e.control.value)

    def _snack(self, key: str) -> None:
        self.app.page.show_dialog(ft.SnackBar(ft.Text(self.app.t(key))))

    def backup_bytes(self) -> bytes:
        return json.dumps(self.app.storage.export_data(), ensure_ascii=False,
                          indent=1).encode("utf-8")

    async def export_backup(self) -> None:
        self.app.file_picker = picker = ft.FilePicker()  # kept so it stays registered
        path = await picker.save_file(
            dialog_title=self.app.t("ui.export_backup"),
            file_name=f"batyu-backup-{date.today().isoformat()}.json",
            src_bytes=self.backup_bytes(),
        )
        if path:
            self._snack("ui.backup_saved")

    async def import_backup(self) -> None:
        self.app.file_picker = picker = ft.FilePicker()
        files = await picker.pick_files(dialog_title=self.app.t("ui.import_backup"),
                                        with_data=True)
        if not files:
            return
        picked = files[0]
        try:
            raw = picked.bytes
            if raw is None and picked.path:
                with open(picked.path, "rb") as f:
                    raw = f.read()
            data = json.loads(raw or b"")
        except (OSError, ValueError):
            self._snack("ui.backup_invalid")
            return
        self.confirm_import(data)

    def confirm_import(self, data) -> None:
        t = self.app.t
        trips = data.get("trip") if isinstance(data, dict) else None
        if not isinstance(trips, list):
            self._snack("ui.backup_invalid")
            return
        self.app.confirm(
            t("ui.import_title"),
            t.format("ui.import_text", trips=t.count("ui.trips", len(trips))),
            t("ui.import_backup"),
            lambda: self.restore(data),
        )

    def restore(self, data: dict) -> None:
        try:
            self.app.storage.import_data(data)
        except StorageError:
            self._snack("ui.backup_invalid")
            return
        self.app.trip_state.clear()
        self.app.apply_settings()  # the backup has its own language and theme
        self._snack("ui.backup_restored")
        self.app.go("/")


def view(app: App) -> ft.View:
    return SettingsScreen(app).view
