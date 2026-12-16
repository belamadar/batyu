"""Routing and what the screens share."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

import flet as ft

from core.catalogue import Catalogue
from core.i18n import Translator, available_languages, pick_language
from core.storage import Storage

# Flutter locale per translation. It decides date picker texts and the first day
# of the week: British English, unlike US English, starts weeks on Monday.
FLUTTER_LOCALES = {"en": ft.Locale("en", "GB"), "hu": ft.Locale("hu", "HU")}

THEMES = {"system": ft.ThemeMode.SYSTEM, "light": ft.ThemeMode.LIGHT, "dark": ft.ThemeMode.DARK}


def flutter_locale(code: str) -> ft.Locale:
    return FLUTTER_LOCALES.get(code, ft.Locale(code))

# /trip/<id>, optionally followed by /edit, /summary, /add/<tab> or /item/<item id>.
TRIP_ROUTE = re.compile(r"/trip/(\d+)(?:/(edit|summary|add/(\w+)|item/(\d+)))?")


@dataclass
class TripViewState:
    """What the trip screen keeps while another screen is on top of it."""

    tab: str | None = None
    show_suggestions: bool | None = None  # None: decide from the items
    collapsed: set[tuple[str, str]] = field(default_factory=set)  # (tab, topic) groups
    hide_packed: bool = False
    luggage: str | None = None  # show only this luggage
    query: str | None = None  # searching while not None


class App:
    def __init__(self, page: ft.Page, storage: Storage, catalogue: Catalogue, t: Translator,
                 device_languages: list[str] | None = None):
        self.page = page
        self.storage = storage
        self.catalogue = catalogue
        self.t = t
        self.device_languages = device_languages or []
        self.trip_state: dict[int, TripViewState] = {}

    # -- settings: language and theme, stored in the database --------------

    @property
    def language_setting(self) -> str | None:
        """The chosen language, or None to follow the device."""
        code = self.storage.get_setting("language")
        return code if code in available_languages() else None

    @property
    def theme_setting(self) -> str:
        theme = self.storage.get_setting("theme")
        return theme if theme in THEMES else "system"

    def apply_settings(self) -> None:
        """Use the stored language and theme (at start, and after a change or an
        imported backup)."""
        code = self.language_setting or pick_language(self.device_languages)
        if code != self.t.code:
            self.t = Translator(code)
        if self.page is not None:
            self.page.locale_configuration = ft.LocaleConfiguration(
                supported_locales=[flutter_locale(c) for c in available_languages()],
                current_locale=flutter_locale(code),
            )
            self.page.theme_mode = THEMES[self.theme_setting]

    def set_language(self, code: str | None) -> None:
        self.storage.set_setting("language", code or "")
        self.apply_settings()
        self.show_route()

    def set_theme(self, theme: str) -> None:
        self.storage.set_setting("theme", theme)
        self.apply_settings()
        self.show_route()

    def start(self) -> None:
        self.apply_settings()
        self.page.on_route_change = self.show_route
        self.page.on_view_pop = self._view_pop
        self.page.on_platform_brightness_change = lambda: self.show_route()
        self.show_route()

    @property
    def dark(self) -> bool:
        """Whether the dark theme is showing."""
        page = self.page
        if page is None or self.theme_setting == "light":
            return False
        return self.theme_setting == "dark" or page.platform_brightness == ft.Brightness.DARK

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
        from ui import item, new_trip, settings, summary, trip

        if route == "/new":
            return [new_trip.view(self)]
        if route == "/settings":
            return [settings.view(self)]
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
            elif sub == "summary":
                views.append(summary.view(self, trip_id))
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
