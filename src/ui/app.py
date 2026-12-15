"""Routing and what the screens share."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta

import flet as ft

from core.catalogue import Catalogue
from core.i18n import Translator
from core.storage import Storage

TRIP_ROUTE = re.compile(r"/trip/(\d+)")


class App:
    def __init__(self, page: ft.Page, storage: Storage, catalogue: Catalogue, t: Translator):
        self.page = page
        self.storage = storage
        self.catalogue = catalogue
        self.t = t

    def start(self) -> None:
        self.page.on_route_change = self.show_route
        self.page.on_view_pop = self._view_pop
        self.show_route()

    def go(self, route: str) -> None:
        self.page.navigate(route)

    def show_route(self) -> None:
        """Build the view stack for the current route. The trips list is always
        at the bottom, so Back returns to it."""
        from ui import new_trip, trip, trips  # the screens import this module

        route = self.page.route
        views = [trips.view(self)]
        if route == "/new":
            views.append(new_trip.view(self))
        elif m := TRIP_ROUTE.fullmatch(route):
            try:
                views.append(trip.view(self, int(m.group(1))))
            except KeyError:  # deleted trip
                pass
        self.page.views.clear()
        self.page.views.extend(views)
        self.page.update()

    async def _view_pop(self, e: ft.ViewPopEvent) -> None:
        if len(self.page.views) > 1:
            self.page.views.pop()
            await self.page.push_route(self.page.views[-1].route)

    def confirm(self, title: str, text: str, action: str, on_confirm) -> None:
        """Ask before doing something that cannot be undone."""

        def confirmed():
            self.page.pop_dialog()
            on_confirm()

        self.page.show_dialog(
            ft.AlertDialog(
                title=title,
                content=ft.Text(text),
                actions=[
                    ft.TextButton(self.t("ui.cancel"), on_click=lambda: self.page.pop_dialog()),
                    ft.TextButton(action, on_click=confirmed),
                ],
            )
        )


def picked_date(value: datetime | date) -> date:
    """The day chosen in a date picker. Flutter may send local midnight converted
    to UTC (23:00 the day before in Hungary), so round to the nearest midnight."""
    if isinstance(value, datetime):
        return (value + timedelta(hours=12)).date()
    return value
