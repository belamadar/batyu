"""Trips list: the first screen."""

from __future__ import annotations

from typing import TYPE_CHECKING

import flet as ft

from core.models import TripSummary

if TYPE_CHECKING:
    from ui.app import App


def view(app: App) -> ft.View:
    t = app.t
    summaries = app.storage.list_trips()
    if summaries:
        body = ft.ListView(
            controls=[_trip_card(app, s) for s in summaries],
            expand=True,
            spacing=8,
            padding=ft.Padding.only(left=12, right=12, top=8, bottom=88),  # room for the +
        )
    else:
        body = ft.Container(
            content=ft.Text(t("ui.no_trips"), size=16, text_align=ft.TextAlign.CENTER),
            alignment=ft.Alignment.CENTER,
            padding=32,
            expand=True,
        )
    return ft.View(
        route="/",
        padding=0,
        appbar=ft.AppBar(
            title=ft.Text("Batyu"),
            actions=[ft.IconButton(ft.Icons.SETTINGS_OUTLINED, tooltip=t("ui.settings"),
                                   on_click=lambda: app.go("/settings"))],
        ),
        floating_action_button=ft.FloatingActionButton(
            icon=ft.Icons.ADD, tooltip=t("ui.new_trip"), on_click=lambda: app.go("/new")
        ),
        controls=[body],
    )


def _trip_card(app: App, summary: TripSummary) -> ft.Control:
    t = app.t
    trip = summary.trip

    def delete():
        app.storage.delete_trip(trip.id)
        app.show_route()

    menu = ft.PopupMenuButton(
        icon=ft.Icons.MORE_VERT,
        items=[
            ft.PopupMenuItem(
                content=t("ui.edit"),
                icon=ft.Icons.EDIT_OUTLINED,
                on_click=lambda: app.go(f"/trip/{trip.id}/edit"),
            ),
            ft.PopupMenuItem(
                content=t("ui.duplicate"),
                icon=ft.Icons.CONTENT_COPY,
                on_click=lambda: app.duplicate_trip(trip.id),
            ),
            ft.PopupMenuItem(
                content=t("ui.delete"),
                icon=ft.Icons.DELETE_OUTLINE,
                on_click=lambda: app.confirm(
                    t("ui.delete_trip_title"),
                    t.format("ui.delete_trip_text", name=trip.name),
                    t("ui.delete"),
                    delete,
                ),
            )
        ],
    )
    dates = f"{t.date_range(trip.start_date, trip.end_date)} · {t.count('ui.days', trip.days)}"
    return ft.Card(
        content=ft.Column(
            spacing=0,
            controls=[
                ft.ListTile(
                    title=ft.Text(trip.name, size=18, weight=ft.FontWeight.W_600),
                    subtitle=ft.Text(dates, size=15),
                    trailing=menu,
                    on_click=lambda: app.go(f"/trip/{trip.id}"),
                ),
                ft.Container(
                    padding=ft.Padding.only(left=16, right=16, bottom=12),
                    content=ft.Column(
                        spacing=4,
                        controls=[
                            ft.ProgressBar(value=summary.percent / 100),
                            ft.Text(
                                t.format("ui.progress", packed=summary.packed, added=summary.added),
                                size=14,
                            ),
                        ],
                    ),
                ),
            ],
        )
    )
