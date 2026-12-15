"""New trip form."""

from __future__ import annotations

from datetime import date, timedelta
from typing import TYPE_CHECKING

import flet as ft

from core import planner
from core.models import TripChoices
from ui.app import picked_date

if TYPE_CHECKING:
    from ui.app import App


class _ChipGroup:
    """A wrapping row of filter chips; `selected` keeps catalogue order."""

    def __init__(self, ids: tuple[str, ...], label, selected: tuple[str, ...] = ()):
        self.ids = ids
        self._chosen = set(selected)
        self.control = ft.Row(
            wrap=True,
            spacing=8,
            run_spacing=4,
            controls=[
                ft.Chip(label=label(i), selected=i in self._chosen, data=i, on_select=self._toggle)
                for i in ids
            ],
        )

    def _toggle(self, e: ft.Event[ft.Chip]):
        chip = e.control
        self._chosen ^= {chip.data}
        chip.selected = chip.data in self._chosen

    @property
    def selected(self) -> tuple[str, ...]:
        return tuple(i for i in self.ids if i in self._chosen)


def view(app: App) -> ft.View:
    t = app.t
    cat = app.catalogue
    today = date.today()
    dates = {"start": today, "end": today + timedelta(days=6)}

    name = ft.TextField(
        label=t("ui.trip_name"),
        hint_text=t("ui.trip_name_hint"),
        capitalization=ft.TextCapitalization.SENTENCES,
        autofocus=True,
    )
    dates_button = ft.OutlinedButton(icon=ft.Icons.DATE_RANGE)
    days_text = ft.Text()

    def show_dates():
        dates_button.content = t.date_range(dates["start"], dates["end"])
        days_text.value = t.count("ui.days", (dates["end"] - dates["start"]).days + 1)

    def dates_picked(e: ft.Event[ft.DateRangePicker]):
        picker = e.control
        if picker.start_value and picker.end_value:
            dates["start"] = picked_date(picker.start_value)
            dates["end"] = picked_date(picker.end_value)
            show_dates()
            dates_button.update()
            days_text.update()

    picker = ft.DateRangePicker(
        start_value=dates["start"],
        end_value=dates["end"],
        first_date=today - timedelta(days=5 * 365),
        last_date=today + timedelta(days=5 * 365),
        on_change=dates_picked,
    )
    dates_button.on_click = lambda: app.page.show_dialog(picker)
    show_dates()

    laundry = ft.TextField(
        label=t("ui.laundry"),
        helper=t("ui.laundry_hint"),
        keyboard_type=ft.KeyboardType.NUMBER,
        input_filter=ft.NumbersOnlyInputFilter(),
        width=260,
    )
    transport = _ChipGroup(cat.transport, t.topic)
    weather = _ChipGroup(cat.weather, lambda w: t(f"weather.{w}"))
    activities = _ChipGroup(cat.activities, t.topic, selected=TripChoices().activities)
    clothing_sets = _ChipGroup(cat.clothing_sets, lambda c: t(f"clothing_set.{c}"))

    def create():
        trip_name = name.value.strip()
        if not trip_name:
            name.error = t("ui.name_required")
            name.update()
            return
        laundry_days = int(laundry.value) if laundry.value.strip() else None
        trip = planner.create_trip(
            app.storage,
            cat,
            trip_name,
            dates["start"],
            dates["end"],
            TripChoices(
                transport=transport.selected,
                weather=weather.selected,
                activities=activities.selected,
                clothing_sets=clothing_sets.selected,
            ),
            laundry_days=laundry_days or None,
        )
        app.go(f"/trip/{trip.id}")

    def clear_error():
        if name.error:
            name.error = None
            name.update()

    name.on_change = clear_error

    def section(title: str, *controls: ft.Control) -> ft.Control:
        return ft.Column(
            spacing=8,
            controls=[ft.Text(title, theme_style=ft.TextThemeStyle.TITLE_SMALL), *controls],
        )

    return ft.View(
        route="/new",
        padding=0,
        appbar=ft.AppBar(
            title=ft.Text(t("ui.new_trip")),
            actions=[ft.TextButton(t("ui.create"), on_click=create)],
        ),
        controls=[
            ft.ListView(
                expand=True,
                padding=16,
                spacing=20,
                controls=[
                    name,
                    section(t("ui.dates"), ft.Row([dates_button, days_text], spacing=12)),
                    laundry,
                    section(t("ui.transport"), transport.control),
                    section(t("ui.weather"), weather.control,
                            ft.Text(t("ui.weather_hint"), size=12)),
                    section(t("ui.activities"), activities.control),
                    section(t("ui.clothing_sets"), clothing_sets.control),
                    ft.FilledButton(t("ui.create"), icon=ft.Icons.CHECK, on_click=create),
                ],
            )
        ],
    )
