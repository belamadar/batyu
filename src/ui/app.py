"""Routing and what the screens share."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

import flet as ft

from core.catalogue import Catalogue
from core.i18n import Translator
from core.storage import Storage

# /trip/<id>, optionally followed by /edit, /add/<tab> or /item/<item id>.
TRIP_ROUTE = re.compile(r"/trip/(\d+)(?:/(edit|add/(\w+)|item/(\d+)))?")


@dataclass
class TripViewState:
    """What the trip screen keeps while another screen is on top of it."""

    tab: str | None = None
    show_suggestions: bool | None = None  # None: decide from the items
    collapsed: set[tuple[str, str]] = field(default_factory=set)  # (tab, topic) groups


class App:
    def __init__(self, page: ft.Page, storage: Storage, catalogue: Catalogue, t: Translator):
        self.page = page
        self.storage = storage
        self.catalogue = catalogue
        self.t = t
        self.trip_state: dict[int, TripViewState] = {}

    def start(self) -> None:
        self.page.on_route_change = self.show_route
        self.page.on_view_pop = self._view_pop
        self.page.on_platform_brightness_change = lambda: self.show_route()
        self.show_route()

    @property
    def dark(self) -> bool:
        """Whether the dark theme is showing (the theme follows the system)."""
        page = self.page
        return page is not None and page.platform_brightness == ft.Brightness.DARK

    @property
    def list_bgcolor(self) -> str:
        """Background behind item cards: darker than the cards in both themes."""
        return ft.Colors.SURFACE if self.dark else ft.Colors.SURFACE_CONTAINER

    @property
    def card_bgcolor(self) -> str:
        return ft.Colors.SURFACE_CONTAINER_HIGH if self.dark else ft.Colors.SURFACE_CONTAINER_LOWEST

    def go(self, route: str) -> None:
        self.page.navigate(route)

    def show_route(self) -> None:
        """Build the view stack for the current route. The trips list is always
        at the bottom, so Back returns to it."""
        views = [self._trips_view(), *self._views_for(self.page.route)]
        self.page.views.clear()
        self.page.views.extend(views)
        self.page.update()

    def _trips_view(self) -> ft.View:
        from ui import trips  # the screens import this module

        return trips.view(self)

    def _views_for(self, route: str) -> list[ft.View]:
        """The views above the trips list for a route."""
        from ui import item, new_trip, trip

        if route == "/new":
            return [new_trip.view(self)]
        m = TRIP_ROUTE.fullmatch(route)
        if not m:
            return []
        trip_id = int(m.group(1))
        try:
            views = [trip.view(self, trip_id)]
        except KeyError:  # a deleted trip
            return []
        sub, tab, item_id = m.group(2), m.group(3), m.group(4)
        try:
            if sub == "edit":
                views.append(new_trip.view(self, trip_id))
            elif tab:
                views.append(item.add_view(self, trip_id, tab))
            elif item_id:
                views.append(item.details_view(self, trip_id, int(item_id)))
        except KeyError:  # a deleted item: show the trip
            pass
        return views

    def view_state(self, trip_id: int) -> TripViewState:
        return self.trip_state.setdefault(trip_id, TripViewState())

    def duplicate_trip(self, trip_id: int) -> None:
        """Copy a trip and open the copy's settings, to rename it and set dates."""
        trip = self.storage.get_trip(trip_id)
        copy = self.storage.duplicate_trip(trip_id, self.t.format("ui.copy_name", name=trip.name))
        self.go(f"/trip/{copy.id}/edit")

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
