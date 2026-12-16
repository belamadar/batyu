"""A trip's packing list: tabs, then topic groups.

Each row shows the item's state: + for a suggestion, an empty box for an item on
the list, a ticked box for a packed one. Tapping moves it forward (suggestion ->
on the list) or toggles packed; long-pressing an item on the list takes it off
again, with Undo. Pack mode hides the suggestions. In each topic group, items on
the list come before suggestions; ticking never moves a row. Each row is a
card; its ⋮ menu edits, takes off or deletes the item, and + adds your own
item. A group's heading collapses it, and is struck through once everything
on the list in it is packed.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

import flet as ft

from core.listing import (
    Group, ListFilter, TabItems, arrange, complete, progress, show_suggestions_by_default,
    visible,
)
from core.search import search_items
from core.models import State, TripItem
from ui.icons import option_icon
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

# Shared by every card: creating these per row is a large part of building a
# long list.
CARD_SHAPE = ft.RoundedRectangleBorder(radius=12, side=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT))
CARD_PADDING = ft.Padding.only(left=4, right=0)
CARD_MARGIN = ft.Margin.symmetric(horizontal=12, vertical=3)


class _Row:
    """One item as a card: state box, name, quantity and a ⋮ menu."""

    def __init__(self, screen: TripScreen, item: TripItem):
        self.screen = screen
        self.item_id = item.id
        app = screen.app
        self.leading = ft.Container(width=44, height=40, alignment=ft.Alignment.CENTER)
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
            content_padding=CARD_PADDING,
            min_height=48,
            visual_density=ft.VisualDensity.COMPACT,
            bgcolor=app.card_bgcolor,
            shape=CARD_SHAPE,
        )
        # The card, with space around it.
        self.control = ft.Container(content=self.tile, margin=CARD_MARGIN)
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

        self.progress_text = ft.Text(size=13, color=ft.Colors.ON_SURFACE_VARIANT)
        # Plan shows the suggestions to choose from; Pack shows only the list.
        self.mode = ft.SegmentedButton(
            selected=["plan" if self.show_suggestions else "pack"],
            show_selected_icon=False,
            segments=[
                ft.Segment(value="plan", label=ft.Text(t("ui.plan")),
                           icon=ft.Icon(ft.Icons.EDIT_NOTE)),
                ft.Segment(value="pack", label=ft.Text(t("ui.pack")),
                           icon=ft.Icon(ft.Icons.LUGGAGE)),
            ],
            style=ft.ButtonStyle(visual_density=ft.VisualDensity.COMPACT,
                                 padding=ft.Padding.symmetric(horizontal=10)),
            on_change=self._mode_changed,
        )
        self.search_button = ft.IconButton(ft.Icons.SEARCH, tooltip=t("ui.search"),
                                           on_click=self.open_search)
        self.filter_button = ft.PopupMenuButton(tooltip=t("ui.filter"))
        self.search_field = ft.TextField(
            hint_text=t("ui.search_trip"), prefix_icon=ft.Icons.SEARCH, autofocus=True,
            dense=True, expand=True, border_radius=24, on_change=self._query_changed,
        )
        self.results = ft.Container(expand=True)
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
                    self.mode,
                    ft.PopupMenuButton(
                        icon=ft.Icons.MORE_VERT,
                        items=[
                            ft.PopupMenuItem(
                                content=t("ui.summary"),
                                icon=ft.Icons.IOS_SHARE,
                                on_click=lambda: app.go(f"/trip/{trip_id}/summary"),
                            ),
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

    @property
    def filter(self) -> ListFilter:
        return ListFilter(self.show_suggestions, self.state.hide_packed, self.state.luggage)

    @property
    def searching(self) -> bool:
        return self.state.query is not None

    def shown(self, item: TripItem) -> bool:
        """Search results show every match; otherwise the filter decides."""
        if self.searching:
            return item.id in self.rows
        return visible(item, self.filter)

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
            if (row is not None) != self.shown(self.items[i]):
                rebuild = True  # e.g. taken off the list, or Undo, in pack mode
            elif row:
                row.refresh()
                row.tile.update()
                if (old.state == State.SUGGESTED) != (state == State.SUGGESTED) \
                        and not self.searching:
                    moved_tabs.add(old.tab)  # onto or off the list: it changes place
        self._show_progress()
        self.progress_text.update()
        if not rebuild:
            rebuild = not all(self._reorder(tab) for tab in moved_tabs)
        if rebuild:
            self._build_body()
            self.body.update()
        else:
            self._refresh_headers(update=True)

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
            controls.append(header.control)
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

    def _mode_changed(self, e) -> None:
        data = str(e.data or "")
        if ("pack" in data) != ("plan" in data):
            pack = "pack" in data
        else:  # no readable selection: there are only two sides
            pack = self.show_suggestions
        self.show_suggestions = not pack
        self.mode.selected = ["pack" if pack else "plan"]
        self._build_body()
        self.body.update()

    # -- search and filter ------------------------------------------------

    def open_search(self) -> None:
        self.state.query = ""
        self.search_field.value = ""
        self._build_body()
        self.body.update()

    def close_search(self) -> None:
        self.state.query = None
        self._build_body()
        self.body.update()

    def _query_changed(self, e) -> None:
        self.state.query = e.control.value or ""
        self._fill_results()
        self.results.update()

    def set_filter(self, *, hide_packed: bool | None = None, luggage: str | None | type = ...):
        if hide_packed is not None:
            self.state.hide_packed = hide_packed
        if luggage is not ...:
            self.state.luggage = luggage
        self._build_body()
        self.body.update()

    def _luggage_handler(self, luggage: str | None):
        def choose():
            self.set_filter(luggage=luggage)

        return choose

    def _style_filter_button(self) -> None:
        t = self.app.t
        state = self.state
        active = self.filter.active
        self.filter_button.icon = ft.Icon(
            ft.Icons.FILTER_ALT if active else ft.Icons.FILTER_ALT_OUTLINED,
            color=ft.Colors.PRIMARY if active else None,
        )
        self.filter_button.items = [
            ft.PopupMenuItem(content=t("ui.hide_packed"), checked=state.hide_packed,
                             on_click=lambda: self.set_filter(hide_packed=not state.hide_packed)),
            ft.PopupMenuItem(),  # divider
            ft.PopupMenuItem(content=t("ui.all_luggage"), checked=state.luggage is None,
                             on_click=self._luggage_handler(None)),
            *[ft.PopupMenuItem(content=t(f"luggage.{k}"), checked=state.luggage == k,
                               on_click=self._luggage_handler(k))
              for k in self.app.catalogue.luggage],
        ]

    def _tab_changed(self, e: ft.Event[ft.Tabs]) -> None:
        index = int(e.data) if e.data is not None else e.control.selected_index
        if 0 <= index < len(self.tab_ids):
            self.tab = self.tab_ids[index]

    # -- building ---------------------------------------------------------

    def _show_progress(self) -> None:
        packed, added = progress(self.items.values())
        self.progress_text.value = self.app.t.format("ui.progress", packed=packed, added=added)

    def _build_body(self) -> None:
        t = self.app.t
        self.rows = {}
        self.headers: dict[tuple[str, str], _GroupHeader] = {}
        self.tab_lists: dict[str, ft.ListView] = {}
        self._style_filter_button()
        if self.searching:
            self._build_search()
            return
        arranged = arrange(self.items.values(), self.app.catalogue, self.filter)
        self.tab_ids = [ti.tab for ti in arranged]
        tools = [self.search_button, self.filter_button]
        if not arranged:
            empty = "ui.filter_empty" if self.filter.active else "ui.pack_empty"
            self.body.content = ft.Column([
                ft.Row(tools, alignment=ft.MainAxisAlignment.END),
                ft.Container(
                    content=ft.Text(t(empty), size=16, text_align=ft.TextAlign.CENTER),
                    alignment=ft.Alignment.CENTER,
                    padding=32,
                ),
            ])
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
                    ft.Container(
                        border=ft.Border.only(bottom=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT)),
                        content=ft.Row(spacing=0, controls=[
                        ft.TabBar(
                            scrollable=True,
                            expand=True,
                            divider_color=ft.Colors.TRANSPARENT,
                            tab_alignment=ft.TabAlignment.START,
                            label_text_style=ft.TextStyle(size=17, weight=ft.FontWeight.W_600),
                            unselected_label_text_style=ft.TextStyle(size=17),
                            tabs=[ft.Tab(label=t(f"tab.{ti.tab}")) for ti in arranged],
                        ),
                        *tools,
                    ])),
                    ft.TabBarView(
                        expand=True,
                        controls=[self._tab_list(ti) for ti in arranged],
                    ),
                ],
            ),
        )

    def _build_search(self) -> None:
        self.search_field.value = self.state.query
        self.body.content = ft.Column(expand=True, spacing=0, controls=[
            ft.Container(
                padding=ft.Padding.only(left=12, right=4, top=8, bottom=4),
                content=ft.Row([
                    self.search_field,
                    ft.IconButton(ft.Icons.CLOSE, tooltip=self.app.t("ui.close_search"),
                                  on_click=self.close_search),
                ]),
            ),
            self.results,
        ])
        self._fill_results()

    def _fill_results(self) -> None:
        """Matches from every tab, with or without Plan, Pack and the filter."""
        t = self.app.t
        self.rows = {}
        query = self.state.query or ""
        found = search_items(self.items.values(), lambda i: item_label(self.app, i), query)
        if not found:
            self.results.content = ft.Container(
                content=ft.Text(t("ui.search_empty") if query.strip() else t("ui.search_hint"),
                                size=16, text_align=ft.TextAlign.CENTER,
                                color=ft.Colors.ON_SURFACE_VARIANT),
                alignment=ft.Alignment.TOP_CENTER,
                padding=32,
            )
            return
        controls: list[ft.Control] = []
        for tab in arrange(found, self.app.catalogue, ListFilter()):
            controls.append(ft.Container(
                ft.Text(t(f"tab.{tab.tab}"), size=17, weight=ft.FontWeight.W_600,
                        color=ft.Colors.PRIMARY),
                padding=ft.Padding.only(left=16, top=12, bottom=4),
            ))
            for group in tab.groups:
                for item in group.items:
                    row = _Row(self, item)
                    self.rows[item.id] = row
                    controls.append(row.control)
        self.results.content = ft.ListView(controls=controls,
                                           padding=ft.Padding.only(bottom=88))

    def _tab_list(self, tab: TabItems) -> ft.Control:
        controls: list[ft.Control] = []
        for group in tab.groups:
            header = _GroupHeader(self, tab.tab, group)
            self.headers[(tab.tab, group.source)] = header
            controls.append(header.control)
            for item in group.items:
                row = _Row(self, item)
                row.control.visible = not header.collapsed
                self.rows[item.id] = row
                controls.append(row.control)
        list_view = ft.ListView(controls=controls, padding=ft.Padding.only(bottom=88))  # room for +
        self.tab_lists[tab.tab] = list_view
        return list_view

    def _refresh_headers(self, update: bool = False) -> None:
        for header in self.headers.values():
            header.refresh(update)

    def toggle_group(self, tab: str, source: str) -> None:
        """Collapse or expand a topic group."""
        key = (tab, source)
        self.state.collapsed ^= {key}
        header = self.headers[key]
        header.refresh(update=True)
        for row in self.rows.values():
            if (row.item.tab, row.item.source) == key:
                row.control.visible = not header.collapsed
                row.control.update()


class _GroupHeader:
    """A topic group's heading: icon, name and a collapse arrow. Struck through
    once everything on the list in the group is packed."""

    def __init__(self, screen: TripScreen, tab: str, group: Group):
        self.screen = screen
        self.key = (tab, group.source)
        app = screen.app
        if group.source in app.catalogue.icons:
            icon: ft.Control = ft.Image(
                src=option_icon(app.catalogue, group.source), width=22, height=22,
                color=ft.Colors.PRIMARY, color_blend_mode=ft.BlendMode.SRC_IN,
            )
        else:  # a topic the user typed
            icon = ft.Icon(ft.Icons.LABEL_OUTLINE, size=22, color=ft.Colors.PRIMARY)
        self.text = ft.Text(app.t.topic(group.source), size=17, weight=ft.FontWeight.W_600,
                            expand=True)
        self.arrow = ft.Icon(ft.Icons.KEYBOARD_ARROW_DOWN, size=26,
                             color=ft.Colors.ON_SURFACE_VARIANT)
        self.control = ft.Container(
            content=ft.Row([icon, self.text, self.arrow], spacing=10),
            padding=ft.Padding.only(left=16, right=16, top=8, bottom=4),
            height=44,
            on_click=self.toggle,
        )
        self.refresh()

    @property
    def collapsed(self) -> bool:
        return self.key in self.screen.state.collapsed

    def toggle(self) -> None:
        self.screen.toggle_group(*self.key)

    def refresh(self, update: bool = False) -> None:
        tab, source = self.key
        items = [i for i in self.screen.items.values() if i.tab == tab and i.source == source]
        done = complete(items)
        self.text.color = ft.Colors.ON_SURFACE_VARIANT if done else ft.Colors.PRIMARY
        self.text.style = ft.TextStyle(
            decoration=ft.TextDecoration.LINE_THROUGH if done else ft.TextDecoration.NONE,
            decoration_thickness=2,
        )
        self.arrow.icon = (ft.Icons.KEYBOARD_ARROW_RIGHT if self.collapsed
                           else ft.Icons.KEYBOARD_ARROW_DOWN)
        if update:
            self.text.update()
            self.arrow.update()
