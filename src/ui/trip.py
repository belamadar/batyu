"""A trip's packing list: tabs, then topic groups.

Each row shows the item's state: + for a suggestion, an empty box for an item on
the list, a ticked box for a packed one. Tapping moves it forward (suggestion ->
on the list) or toggles packed; long-pressing an item on the list takes it off
again, with Undo. Pack mode hides the suggestions. Rows never move when tapped.
Each row is a card; its ⋮ menu edits, takes off or deletes the item, and +
adds your own item.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

import flet as ft

from core.listing import TabItems, arrange, progress, show_suggestions_by_default, visible
from core.models import State, TripItem
from ui.item import item_subtitle

if TYPE_CHECKING:
    from ui.app import App


def view(app: App, trip_id: int) -> ft.View:
    return TripScreen(app, trip_id).view


def item_label(app: App, item: TripItem) -> str:
    name = item.name or app.t.item(item.catalogue_id)
    return f"{item.emoji} {name}" if item.emoji else name


TITLE_SIZE = 19
DETAIL_SIZE = 15


class _Row:
    """One item as a card: state box, name, quantity and a ⋮ menu."""

    def __init__(self, screen: TripScreen, item: TripItem):
        self.screen = screen
        self.item_id = item.id
        app = screen.app
        self.leading = ft.Container(width=48, height=48, alignment=ft.Alignment.CENTER)
        self.title = ft.Text(size=TITLE_SIZE)
        self.subtitle = ft.Text(size=DETAIL_SIZE, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS,
                                color=ft.Colors.ON_SURFACE_VARIANT)
        self.quantity = ft.Text(size=TITLE_SIZE - 1, color=ft.Colors.ON_SURFACE_VARIANT)
        self.menu = ft.PopupMenuButton(
            icon=ft.Icons.MORE_VERT,
            icon_color=ft.Colors.ON_SURFACE_VARIANT,
            tooltip=app.t("ui.item_menu"),
        )
        self.tile = ft.ListTile(
            leading=self.leading,
            title=self.title,
            subtitle=self.subtitle,
            trailing=ft.Row(tight=True, spacing=0, controls=[self.quantity, self.menu]),
            on_click=self.advance,
            on_long_press=self.take_off_list,
            content_padding=ft.Padding.only(left=4, right=0),
            min_height=64,
            bgcolor=app.card_bgcolor,
            shape=ft.RoundedRectangleBorder(
                radius=12, side=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT)
            ),
        )
        # The card, with space around it.
        self.control = ft.Container(content=self.tile,
                                    margin=ft.Margin.symmetric(horizontal=12, vertical=4))
        self.refresh()

    @property
    def item(self) -> TripItem:
        return self.screen.items[self.item_id]

    def refresh(self) -> None:
        item = self.item
        t = self.screen.app.t
        if item.state == State.SUGGESTED:
            self.leading.content = ft.IconButton(
                icon=ft.Icons.ADD_CIRCLE_OUTLINE,
                icon_color=ft.Colors.PRIMARY,
                icon_size=28,
                tooltip=t("ui.add_to_list"),
                on_click=self.advance,
            )
        else:
            self.leading.content = ft.Checkbox(
                value=item.state == State.PACKED, on_change=self.advance, scale=1.2
            )
        self.title.value = item_label(self.screen.app, item)
        muted = item.state != State.TO_PACK
        self.title.color = ft.Colors.ON_SURFACE_VARIANT if muted else None
        self.quantity.value = f"×{item.quantity}" if item.quantity and item.quantity > 1 else ""
        self.subtitle.value = item_subtitle(self.screen.app, item)
        self.subtitle.visible = bool(self.subtitle.value)
        self.menu.items = self._menu_items(item)

    def _menu_items(self, item: TripItem) -> list[ft.PopupMenuItem]:
        t = self.screen.app.t
        items = [ft.PopupMenuItem(content=t("ui.edit"), icon=ft.Icons.EDIT_OUTLINED,
                                  on_click=self.open_details)]
        if item.state == State.SUGGESTED:
            items.append(ft.PopupMenuItem(content=t("ui.add_to_list"), icon=ft.Icons.ADD,
                                          on_click=self.advance))
        else:
            items.append(ft.PopupMenuItem(content=t("ui.take_off_list"),
                                          icon=ft.Icons.REMOVE_DONE,
                                          on_click=self.take_off_list))
        items.append(ft.PopupMenuItem(content=t("ui.delete_item"), icon=ft.Icons.DELETE_OUTLINE,
                                      on_click=self.confirm_delete))
        return items

    def confirm_delete(self) -> None:
        t = self.screen.app.t
        self.screen.app.confirm(
            t("ui.delete_item_title"),
            t.format("ui.delete_item_text", name=item_label(self.screen.app, self.item)),
            t("ui.delete"),
            lambda: self.screen.delete_item(self.item_id),
        )

    def open_details(self) -> None:
        self.screen.app.go(f"/trip/{self.screen.trip.id}/item/{self.item_id}")

    def advance(self) -> None:
        """Suggestion -> on the list; on the list <-> packed."""
        state = self.item.state
        new = State.PACKED if state == State.TO_PACK else State.TO_PACK
        self.screen.set_states([self.item_id], new)

    def take_off_list(self) -> None:
        item = self.item
        if item.state == State.SUGGESTED:
            return
        self.screen.set_states([item.id], State.SUGGESTED)
        self.screen.offer_undo(
            self.screen.app.t.format("ui.removed", name=item_label(self.screen.app, item)),
            [item.id],
            item.state,
        )


class TripScreen:
    def __init__(self, app: App, trip_id: int):
        self.app = app
        t = app.t
        self.trip = app.storage.get_trip(trip_id)  # KeyError if deleted
        self.items: dict[int, TripItem] = {i.id: i for i in app.storage.items(trip_id)}
        # Kept in the app while another screen (details, add, edit) is on top.
        self.state = app.view_state(trip_id)
        if self.state.show_suggestions is None:
            self.state.show_suggestions = show_suggestions_by_default(self.items.values())
        self.tab_ids: list[str] = []
        self.rows: dict[int, _Row] = {}
        self.add_all_buttons: list[tuple[ft.Control, tuple[int, ...]]] = []

        self.progress_text = ft.Text(size=13, color=ft.Colors.ON_SURFACE_VARIANT)
        self.pack_mode = ft.Switch(
            label=t("ui.pack_mode"),
            label_position=ft.LabelPosition.LEFT,
            value=not self.show_suggestions,
            on_change=self._pack_mode_changed,
        )
        self.body = ft.Container(expand=True)
        self._show_progress()
        self._build_body()
        self.view = ft.View(
            route=f"/trip/{trip_id}",
            padding=0,
            spacing=0,
            bgcolor=app.list_bgcolor,
            appbar=ft.AppBar(
                title=ft.Column(
                    spacing=0,
                    controls=[
                        ft.Text(self.trip.name, size=18, max_lines=1,
                                overflow=ft.TextOverflow.ELLIPSIS),
                        self.progress_text,
                    ],
                ),
                actions=[
                    self.pack_mode,
                    ft.PopupMenuButton(
                        icon=ft.Icons.MORE_VERT,
                        items=[
                            ft.PopupMenuItem(
                                content=t("ui.edit_trip"),
                                icon=ft.Icons.EDIT_OUTLINED,
                                on_click=lambda: app.go(f"/trip/{trip_id}/edit"),
                            ),
                            ft.PopupMenuItem(
                                content=t("ui.duplicate"),
                                icon=ft.Icons.CONTENT_COPY,
                                on_click=lambda: app.duplicate_trip(trip_id),
                            ),
                        ],
                    ),
                ],
            ),
            floating_action_button=ft.FloatingActionButton(
                icon=ft.Icons.ADD, tooltip=t("ui.add_item"), on_click=self.add_item
            ),
            controls=[self.body],
        )

    # The selected tab and pack mode live in the app's view state.

    @property
    def tab(self) -> str | None:
        return self.state.tab

    @tab.setter
    def tab(self, value: str | None) -> None:
        self.state.tab = value

    @property
    def show_suggestions(self) -> bool:
        return bool(self.state.show_suggestions)

    @show_suggestions.setter
    def show_suggestions(self, value: bool) -> None:
        self.state.show_suggestions = value

    def add_item(self) -> None:
        """Add your own item, in the tab that is open."""
        tab = self.tab or self.app.catalogue.tabs[0]
        self.app.go(f"/trip/{self.trip.id}/add/{tab}")

    # -- state changes ----------------------------------------------------

    def set_states(self, item_ids: list[int], state: State) -> None:
        if not item_ids:
            return
        self.app.storage.set_states(item_ids, state)
        rebuild = False
        moved_tabs = set()
        for i in item_ids:
            old = self.items[i]
            self.items[i] = replace(old, state=state)
            row = self.rows.get(i)
            if (row is not None) != visible(self.items[i], self.show_suggestions):
                rebuild = True  # e.g. taken off the list, or Undo, in pack mode
            elif row:
                row.refresh()
                row.tile.update()
                if (old.state == State.SUGGESTED) != (state == State.SUGGESTED):
                    moved_tabs.add(old.tab)  # onto or off the list: it changes place
        self._show_progress()
        self.progress_text.update()
        if not rebuild:
            rebuild = not all(self._reorder(tab) for tab in moved_tabs)
        if rebuild:
            self._build_body()
            self.body.update()
        else:
            self._show_add_all_buttons(update=True)

    def _reorder(self, tab: str) -> bool:
        """Put a tab's rows in order again, in place, so the list keeps its
        scroll position. False if the list must be rebuilt instead."""
        list_view = self.tab_lists.get(tab)
        arranged = arrange((i for i in self.items.values() if i.tab == tab),
                           self.app.catalogue, self.show_suggestions)
        if list_view is None or len(arranged) != 1:
            return False
        controls: list[ft.Control] = []
        for group in arranged[0].groups:
            header = self.headers.get((tab, group.source))
            if header is None or any(i.id not in self.rows for i in group.items):
                return False
            controls.append(header)
            controls += [self.rows[i.id].control for i in group.items]
        list_view.controls = controls
        list_view.update()
        return True

    def delete_item(self, item_id: int) -> None:
        """Delete an item from the trip (after a confirmation)."""
        self.app.storage.delete_item(item_id)
        del self.items[item_id]
        self._show_progress()
        self.progress_text.update()
        self._build_body()
        self.body.update()

    def offer_undo(self, message: str, item_ids: list[int], state: State) -> None:
        self.app.page.show_dialog(
            ft.SnackBar(
                content=ft.Text(message),
                action=self.app.t("ui.undo"),
                on_action=lambda: self.set_states(item_ids, state),
            )
        )

    def _pack_mode_changed(self, e: ft.Event[ft.Switch]) -> None:
        self.show_suggestions = not e.control.value
        self._build_body()
        self.body.update()

    def _tab_changed(self, e: ft.Event[ft.Tabs]) -> None:
        index = int(e.data) if e.data is not None else e.control.selected_index
        if 0 <= index < len(self.tab_ids):
            self.tab = self.tab_ids[index]

    def _add_all_handler(self, ids: tuple[int, ...]):
        def add_all():
            self.set_states(
                [i for i in ids if self.items[i].state == State.SUGGESTED], State.TO_PACK
            )

        return add_all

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
        self.headers: dict[tuple[str, str], ft.Control] = {}
        self.tab_lists: dict[str, ft.ListView] = {}
        self.add_all_buttons = []
        arranged = arrange(self.items.values(), self.app.catalogue, self.show_suggestions)
        self.tab_ids = [ti.tab for ti in arranged]
        if not arranged:
            self.body.content = ft.Container(
                content=ft.Text(t("ui.pack_empty"), size=16, text_align=ft.TextAlign.CENTER),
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
                        label_text_style=ft.TextStyle(size=17, weight=ft.FontWeight.W_600),
                        unselected_label_text_style=ft.TextStyle(size=17),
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
            header: list[ft.Control] = [
                ft.Text(t.topic(group.source), size=17, weight=ft.FontWeight.W_600,
                        color=ft.Colors.PRIMARY, expand=True)
            ]
            if self.show_suggestions:
                add_all = ft.TextButton(
                    t("ui.add_all"), icon=ft.Icons.DONE_ALL, on_click=self._add_all_handler(ids)
                )
                self.add_all_buttons.append((add_all, ids))
                header.append(add_all)
            header_control = ft.Container(
                padding=ft.Padding.only(left=16, right=8, top=12),
                content=ft.Row(header, height=40),
            )
            self.headers[(tab.tab, group.source)] = header_control
            controls.append(header_control)
            for item in group.items:
                row = _Row(self, item)
                self.rows[item.id] = row
                controls.append(row.control)
        list_view = ft.ListView(controls=controls, padding=ft.Padding.only(bottom=88))  # room for +
        self.tab_lists[tab.tab] = list_view
        return list_view
