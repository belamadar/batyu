"""New trip form, also used to edit a trip."""

from __future__ import annotations

from datetime import date, timedelta
from typing import TYPE_CHECKING

import flet as ft

from core import planner
from core.models import TripChoices
from ui.app import picked_date
from ui.icons import option_icon

if TYPE_CHECKING:
    from ui.app import App


class _OptionGrid:
    """Two columns of large toggle tiles, each with a Lucide icon and a label.
    `selected` keeps catalogue order."""

    def __init__(self, ids: tuple[str, ...], label, icon_path, selected: tuple[str, ...] = ()):
        self.ids = ids
        self._chosen = set(selected)
        self._tiles: dict[str, tuple[ft.Container, ft.Image, ft.Text, ft.Icon]] = {}
        cells = []
        for option in ids:
            icon = ft.Image(
                src=icon_path(option), width=30, height=30,
                color_blend_mode=ft.BlendMode.SRC_IN,
            )
            text = ft.Text(label(option), size=15, max_lines=2,
                           overflow=ft.TextOverflow.ELLIPSIS, expand=True)
            check = ft.Icon(ft.Icons.CHECK_CIRCLE, size=18)
            tile = ft.Container(
                content=ft.Row([icon, text, check], spacing=12),
                height=64,
                padding=ft.Padding.symmetric(horizontal=12),
                border_radius=12,
                ink=True,
                on_click=self._toggle_handler(option),
            )
            self._tiles[option] = (tile, icon, text, check)
            self._style(option)
            cells.append(ft.Container(content=tile, col=6))
        self.control = ft.ResponsiveRow(cells, spacing=8, run_spacing=8)

    def _style(self, option: str) -> None:
        tile, icon, text, check = self._tiles[option]
        on = option in self._chosen
        tile.bgcolor = ft.Colors.PRIMARY_CONTAINER if on else ft.Colors.SURFACE_CONTAINER_HIGH
        tile.border = ft.Border.all(2 if on else 1,
                                    ft.Colors.PRIMARY if on else ft.Colors.OUTLINE_VARIANT)
        icon.color = ft.Colors.ON_PRIMARY_CONTAINER if on else ft.Colors.ON_SURFACE_VARIANT
        text.color = ft.Colors.ON_PRIMARY_CONTAINER if on else None
        text.weight = ft.FontWeight.W_600 if on else ft.FontWeight.NORMAL
        check.visible = on
        check.color = ft.Colors.PRIMARY

    def _toggle_handler(self, option: str):
        def toggle():
            self._chosen ^= {option}
            self._style(option)
            self._tiles[option][0].update()

        return toggle

    @property
    def selected(self) -> tuple[str, ...]:
        return tuple(i for i in self.ids if i in self._chosen)


def view(app: App, trip_id: int | None = None) -> ft.View:
    """The form for a new trip, or with `trip_id`, for editing that trip
    (KeyError if it was deleted)."""
    t = app.t
    cat = app.catalogue
    today = date.today()
    if trip_id is None:
        trip, choices = None, TripChoices()
        dates = {"start": today, "end": today + timedelta(days=6)}
    else:
        trip, choices = app.storage.get_trip(trip_id), app.storage.trip_choices(trip_id)
        dates = {"start": trip.start_date, "end": trip.end_date}

    name = ft.TextField(
        label=t("ui.trip_name"),
        value=trip.name if trip else "",
        hint_text=t("ui.trip_name_hint"),
        capitalization=ft.TextCapitalization.SENTENCES,
        autofocus=trip is None,
    )
    dates_button = ft.OutlinedButton(icon=ft.Icons.DATE_RANGE)
    days_text = ft.Text(size=15)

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
        first_date=min(today - timedelta(days=5 * 365), dates["start"]),
        last_date=max(today + timedelta(days=5 * 365), dates["end"]),
        on_change=dates_picked,
    )
    dates_button.on_click = lambda: app.page.show_dialog(picker)
    show_dates()

    laundry = ft.TextField(
        label=t("ui.laundry"),
        value=str(trip.laundry_days) if trip and trip.laundry_days else "",
        helper=t("ui.laundry_hint"),
        keyboard_type=ft.KeyboardType.NUMBER,
        input_filter=ft.NumbersOnlyInputFilter(),
        width=260,
    )
    def icon(option: str) -> str:
        return option_icon(cat, option)

    transport = _OptionGrid(cat.transport, t.topic, icon, selected=choices.transport)
    weather = _OptionGrid(cat.weather, lambda w: t(f"weather.{w}"), icon,
                          selected=choices.weather)
    activities = _OptionGrid(cat.activities, t.topic, icon, selected=choices.activities)
    clothing_sets = _OptionGrid(cat.clothing_sets, lambda c: t(f"clothing_set.{c}"), icon,
                                selected=choices.clothing_sets)

    def save():
        trip_name = name.value.strip()
        if not trip_name:
            name.error = t("ui.name_required")
            name.update()
            return
        laundry_days = int(laundry.value) if laundry.value.strip() else None
        new_choices = TripChoices(
            transport=transport.selected,
            weather=weather.selected,
            activities=activities.selected,
            clothing_sets=clothing_sets.selected,
            custom_topics=choices.custom_topics,  # not on this form yet; keep them
        )
        args = (app.storage, cat)
        details = (trip_name, dates["start"], dates["end"], new_choices)
        if trip is None:
            saved = planner.create_trip(*args, *details, laundry_days=laundry_days or None)
        else:
            saved = planner.edit_trip(*args, trip.id, *details, laundry_days=laundry_days or None)
        app.go(f"/trip/{saved.id}")

    def clear_error():
        if name.error:
            name.error = None
            name.update()

    name.on_change = clear_error

    def section(title: str, *controls: ft.Control) -> ft.Control:
        return ft.Column(
            spacing=8,
            controls=[ft.Text(title, size=17, weight=ft.FontWeight.W_600), *controls],
        )

    action = t("ui.create") if trip is None else t("ui.save")
    return ft.View(
        route="/new" if trip is None else f"/trip/{trip.id}/edit",
        padding=0,
        appbar=ft.AppBar(
            title=ft.Text(t("ui.new_trip") if trip is None else t("ui.edit_trip")),
            actions=[ft.TextButton(action, on_click=save)],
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
                            ft.Text(t("ui.weather_hint"), size=13,
                                    color=ft.Colors.ON_SURFACE_VARIANT)),
                    section(t("ui.activities"), activities.control),
                    section(t("ui.clothing_sets"), clothing_sets.control),
                    ft.FilledButton(action, icon=ft.Icons.CHECK, on_click=save),
                ],
            )
        ],
    )
