"""Summary and export: the trip's list as plain text, by category or by
luggage, to share (any app on the phone) or copy."""

from __future__ import annotations

from typing import TYPE_CHECKING

import flet as ft

from core.summary import summary_text

if TYPE_CHECKING:
    from ui.app import App


class SummaryScreen:
    def __init__(self, app: App, trip_id: int):
        t = app.t
        self.app = app
        self.trip = app.storage.get_trip(trip_id)  # KeyError if deleted
        self.items = app.storage.items(trip_id)
        self.by_luggage = False
        self.group = ft.SegmentedButton(
            selected=["tab"],
            show_selected_icon=False,
            segments=[
                ft.Segment(value="tab", label=ft.Text(t("ui.by_category")),
                           icon=ft.Icon(ft.Icons.CATEGORY_OUTLINED)),
                ft.Segment(value="luggage", label=ft.Text(t("ui.by_luggage")),
                           icon=ft.Icon(ft.Icons.LUGGAGE)),
            ],
            on_change=self._group_changed,
        )
        self.only_to_pack = ft.Switch(label=t("ui.only_to_pack"), value=False,
                                      on_change=self._refresh)
        self.text = ft.Text(selectable=True, size=15)
        self._show_text()
        self.view = ft.View(
            route=f"/trip/{trip_id}/summary",
            padding=0,
            appbar=ft.AppBar(title=ft.Text(t("ui.summary"))),
            controls=[
                ft.ListView(
                    expand=True,
                    spacing=12,
                    padding=ft.Padding.only(left=16, right=16, top=12, bottom=32),
                    controls=[
                        ft.Row([self.group], alignment=ft.MainAxisAlignment.CENTER),
                        self.only_to_pack,
                        ft.Row([
                            ft.FilledButton(t("ui.share"), icon=ft.Icons.SHARE,
                                            on_click=self.share, expand=True),
                            ft.OutlinedButton(t("ui.copy"), icon=ft.Icons.CONTENT_COPY,
                                              on_click=self.copy, expand=True),
                        ]),
                        ft.Container(
                            content=self.text,
                            padding=16,
                            border_radius=12,
                            bgcolor=app.card_bgcolor,
                            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                        ),
                    ],
                )
            ],
        )

    @property
    def value(self) -> str:
        return summary_text(self.trip, self.items, self.app.catalogue, self.app.t,
                            by_luggage=self.by_luggage,
                            only_to_pack=bool(self.only_to_pack.value))

    def _show_text(self) -> None:
        self.text.value = self.value

    def _refresh(self) -> None:
        self._show_text()
        self.text.update()

    def _group_changed(self, e) -> None:
        data = str(e.data or "")
        if ("luggage" in data) != ("tab" in data):
            self.by_luggage = "luggage" in data
        else:
            self.by_luggage = not self.by_luggage
        self.group.selected = ["luggage" if self.by_luggage else "tab"]
        self._refresh()

    async def share(self) -> None:
        self.app.share = ft.Share()  # services stay registered while referenced
        await self.app.share.share_text(self.value, subject=self.trip.name)

    async def copy(self) -> None:
        self.app.clipboard = ft.Clipboard()
        await self.app.clipboard.set(self.value)
        self.app.page.show_dialog(ft.SnackBar(ft.Text(self.app.t("ui.copied"))))


def view(app: App, trip_id: int) -> ft.View:
    return SummaryScreen(app, trip_id).view
