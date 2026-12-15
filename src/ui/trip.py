"""A trip's packing list: tabs, topic groups, and the Plan / Pack modes.

Plan shows every item; ticking one puts it on the list (suggested <-> to_pack).
Pack shows only the list; ticking one marks it packed (to_pack <-> packed).
Every tick can be undone by ticking again, and rows never move when ticked.
"""

from __future__ import annotations

import json
from dataclasses import replace
from typing import TYPE_CHECKING

import flet as ft

from core.listing import Mode, TabItems, arrange, default_mode, progress
from core.models import State, TripItem

if TYPE_CHECKING:
    from ui.app import App


def view(app: App, trip_id: int) -> ft.View:
    return TripScreen(app, trip_id).view


def item_label(app: App, item: TripItem) -> str:
    name = item.name or app.t.item(item.catalogue_id)
    return f"{item.emoji} {name}" if item.emoji else name


class _Row:
    def __init__(self, screen: TripScreen, item: TripItem):
        self.screen = screen
        self.item_id = item.id
        self.checkbox = ft.Checkbox(on_change=self._toggle)
        self.title = ft.Text()
        self.trailing = ft.Row(spacing=4, tight=True)
        self.tile = ft.ListTile(
            leading=self.checkbox,
            title=self.title,
            trailing=self.trailing,
            toggle_inputs=True,
            dense=True,
            content_padding=ft.Padding.only(left=4, right=16),
        )
        self.refresh()

    @property
    def item(self) -> TripItem:
        return self.screen.items[self.item_id]

    def refresh(self) -> None:
        item = self.item
        mode = self.screen.mode
        self.title.value = item_label(self.screen.app, item)
        trailing = []
        if item.quantity and item.quantity > 1:
            trailing.append(ft.Text(f"×{item.quantity}"))
        if mode == Mode.PLAN:
            self.checkbox.value = item.state != State.SUGGESTED
            done = False
            if item.state == State.PACKED:
                trailing.append(ft.Icon(ft.Icons.LUGGAGE, size=18, color=ft.Colors.PRIMARY))
        else:
            self.checkbox.value = item.state == State.PACKED
            done = item.state == State.PACKED
        self.title.style = ft.TextStyle(
            decoration=ft.TextDecoration.LINE_THROUGH if done else ft.TextDecoration.NONE,
            color=ft.Colors.ON_SURFACE_VARIANT if done else None,
        )
        self.trailing.controls = trailing

    def _toggle(self) -> None:
        item = self.item
        if self.screen.mode == Mode.PLAN:
            new = State.SUGGESTED if item.state != State.SUGGESTED else State.TO_PACK
        else:
            new = State.TO_PACK if item.state == State.PACKED else State.PACKED
        self.screen.set_states([item.id], new)


class TripScreen:
    def __init__(self, app: App, trip_id: int):
        self.app = app
        t = app.t
        self.trip = app.storage.get_trip(trip_id)  # KeyError if deleted
        self.items: dict[int, TripItem] = {i.id: i for i in app.storage.items(trip_id)}
        self.mode = default_mode(self.items.values())
        self.tab = None  # selected tab id, kept across mode changes
        self.tab_ids: list[str] = []
        self.rows: dict[int, _Row] = {}
        self.add_all_buttons: list[tuple[ft.Control, tuple[int, ...]]] = []

        self.progress_text = ft.Text(size=12)
        self.mode_button = ft.SegmentedButton(
            selected=[self.mode],
            segments=[
                ft.Segment(value=Mode.PLAN, label=t("ui.plan"), icon=ft.Icons.CHECKLIST),
                ft.Segment(value=Mode.PACK, label=t("ui.pack"), icon=ft.Icons.LUGGAGE),
            ],
            on_change=self._mode_changed,
        )
        self.body = ft.Container(expand=True)
        self._show_progress()
        self._build_body()
        self.view = ft.View(
            route=f"/trip/{trip_id}",
            padding=0,
            spacing=0,
            appbar=ft.AppBar(
                title=ft.Column(
                    spacing=0,
                    controls=[ft.Text(self.trip.name), self.progress_text],
                ),
            ),
            controls=[
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                    content=self.mode_button,
                ),
                self.body,
            ],
        )

    # -- state changes ----------------------------------------------------

    def set_states(self, item_ids: list[int], state: State) -> None:
        self.app.storage.set_states(item_ids, state)
        for i in item_ids:
            self.items[i] = replace(self.items[i], state=state)
            row = self.rows.get(i)
            if row:
                row.refresh()
                row.tile.update()
        self._show_progress()
        self.progress_text.update()
        self._show_add_all_buttons(update=True)

    def _mode_changed(self, e: ft.Event[ft.SegmentedButton]) -> None:
        selected = e.data or e.control.selected
        if isinstance(selected, str):
            selected = json.loads(selected) if selected.startswith("[") else [selected]
        mode = Mode(selected[0]) if selected else self.mode
        if mode != self.mode:
            self.mode = mode
            self._build_body()
            self.body.update()

    def _add_all_handler(self, ids: tuple[int, ...]):
        def add_all():
            self.set_states(
                [i for i in ids if self.items[i].state == State.SUGGESTED], State.TO_PACK
            )

        return add_all

    def _tab_changed(self, e: ft.Event[ft.Tabs]) -> None:
        index = int(e.data) if e.data is not None else e.control.selected_index
        if 0 <= index < len(self.tab_ids):
            self.tab = self.tab_ids[index]

    # -- building ---------------------------------------------------------

    def _show_progress(self) -> None:
        packed, added = progress(self.items.values())
        self.progress_text.value = self.app.t.format("ui.progress", packed=packed, added=added)

    def _show_add_all_buttons(self, update: bool = False) -> None:
        for button, ids in self.add_all_buttons:
            visible = any(self.items[i].state == State.SUGGESTED for i in ids)
            if button.visible != visible:
                button.visible = visible
                if update:
                    button.update()

    def _build_body(self) -> None:
        t = self.app.t
        self.rows = {}
        self.add_all_buttons = []
        arranged = arrange(self.items.values(), self.app.catalogue, self.mode)
        self.tab_ids = [ti.tab for ti in arranged]
        if not arranged:
            self.body.content = ft.Container(
                content=ft.Text(t("ui.pack_empty"), text_align=ft.TextAlign.CENTER),
                alignment=ft.Alignment.CENTER,
                padding=32,
            )
            return
        index = self.tab_ids.index(self.tab) if self.tab in self.tab_ids else 0
        self.tab = self.tab_ids[index]
        self.body.content = ft.Tabs(
            length=len(arranged),
            selected_index=index,
            expand=True,
            on_change=self._tab_changed,
            content=ft.Column(
                expand=True,
                spacing=0,
                controls=[
                    ft.TabBar(
                        scrollable=True,
                        tab_alignment=ft.TabAlignment.START,
                        tabs=[ft.Tab(label=t(f"tab.{ti.tab}")) for ti in arranged],
                    ),
                    ft.TabBarView(
                        expand=True,
                        controls=[self._tab_list(ti) for ti in arranged],
                    ),
                ],
            ),
        )
        self._show_add_all_buttons()

    def _tab_list(self, tab: TabItems) -> ft.Control:
        t = self.app.t
        controls: list[ft.Control] = []
        for group in tab.groups:
            ids = tuple(i.id for i in group.items)
            header = [ft.Text(t.topic(group.source), weight=ft.FontWeight.W_600,
                              color=ft.Colors.PRIMARY, expand=True)]
            if self.mode == Mode.PLAN:
                add_all = ft.TextButton(
                    t("ui.add_all"), icon=ft.Icons.DONE_ALL, on_click=self._add_all_handler(ids)
                )
                self.add_all_buttons.append((add_all, ids))
                header.append(add_all)
            controls.append(
                ft.Container(
                    padding=ft.Padding.only(left=16, right=8, top=12),
                    content=ft.Row(header, height=40),
                )
            )
            for item in group.items:
                row = _Row(self, item)
                self.rows[item.id] = row
                controls.append(row.tile)
        if self.mode == Mode.PLAN:
            controls.insert(
                0,
                ft.Container(
                    padding=ft.Padding.only(left=16, right=16, top=8),
                    content=ft.Text(t("ui.plan_hint"), size=12),
                ),
            )
        return ft.ListView(controls=controls, padding=ft.Padding.only(bottom=24))
