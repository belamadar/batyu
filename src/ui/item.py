"""Item details and Add item: one form for a trip item's name, quantity,
category, topic, luggage, emoji, notes and shopping flag.

Details also takes the item off the list (back to a suggestion) or deletes it
from the trip. Items added here are remembered and suggested again on later
trips with the same topic.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import flet as ft

from core import planner
from core.models import DEFAULT_LUGGAGE, State, TripItem, custom_topic

if TYPE_CHECKING:
    from ui.app import App

MAX_QUANTITY = 99


def topic_choices(app: App, trip_id: int, current: str | None = None) -> list[str]:
    """Catalogue topics in their fixed order, then the trip's custom topics."""
    custom = [i.source for i in app.storage.items(trip_id)]
    custom += [custom_topic(t) for t in app.storage.trip_choices(trip_id).custom_topics]
    if current:
        custom.append(current)
    fixed = app.catalogue.source_order
    return list(fixed) + [s for s in dict.fromkeys(custom) if s not in fixed]


class ItemForm:
    def __init__(self, app: App, trip_id: int, *, name: str = "", tab: str, source: str,
                 luggage: str = DEFAULT_LUGGAGE, quantity: int | None = 1,
                 emoji: str | None = None, notes: str = "", shopping: bool = False):
        t = app.t
        cat = app.catalogue
        self.app = app
        self.quantity = quantity
        self.name = ft.TextField(
            label=t("ui.item_name"),
            value=name,
            capitalization=ft.TextCapitalization.SENTENCES,
            on_change=self._clear_error,
        )
        self.quantity_text = ft.Text(size=18, width=48, text_align=ft.TextAlign.CENTER)
        self.less = ft.IconButton(ft.Icons.REMOVE, tooltip=t("ui.less"), on_click=self._less)
        self.more = ft.IconButton(ft.Icons.ADD, tooltip=t("ui.more"), on_click=self._more)
        self._show_quantity()
        self.tab = self._dropdown(t("ui.category"), tab,
                                  [(k, t(f"tab.{k}")) for k in cat.tabs])
        self.source = self._dropdown(t("ui.topic"), source,
                                     [(k, t.topic(k)) for k in topic_choices(app, trip_id, source)])
        self.luggage = self._dropdown(t("ui.luggage"), luggage,
                                      [(k, t(f"luggage.{k}")) for k in cat.luggage])
        self.emoji = ft.TextField(label=t("ui.emoji"), value=emoji or "", width=120,
                                  max_length=8, counter="")
        self.notes = ft.TextField(label=t("ui.notes"), value=notes, multiline=True,
                                  min_lines=2, max_lines=6,
                                  capitalization=ft.TextCapitalization.SENTENCES)
        self.shopping = ft.Switch(label=t("ui.shopping"), value=shopping)

    @staticmethod
    def _dropdown(label: str, value: str, options: list[tuple[str, str]]) -> ft.Dropdown:
        return ft.Dropdown(
            label=label,
            value=value,
            options=[ft.DropdownOption(key=k, text=text) for k, text in options],
            expand=True,
        )

    # -- quantity: 1 … 99, or none (items without a count, such as a passport)

    def _show_quantity(self) -> None:
        self.quantity_text.value = str(self.quantity) if self.quantity else "–"
        self.less.disabled = self.quantity is None
        self.more.disabled = (self.quantity or 0) >= MAX_QUANTITY

    def _change_quantity(self, quantity: int | None) -> None:
        self.quantity = quantity
        self._show_quantity()
        for control in (self.quantity_text, self.less, self.more):
            control.update()

    def _less(self) -> None:
        self._change_quantity(self.quantity - 1 if self.quantity and self.quantity > 1 else None)

    def _more(self) -> None:
        self._change_quantity(min((self.quantity or 0) + 1, MAX_QUANTITY))

    def _clear_error(self) -> None:
        if self.name.error:
            self.name.error = None
            self.name.update()

    def valid_name(self) -> str | None:
        """The trimmed name, or None after showing an error."""
        name = (self.name.value or "").strip()
        if not name:
            self.name.error = self.app.t("ui.name_required")
            self.name.update()
            return None
        return name

    @property
    def emoji_value(self) -> str | None:
        return (self.emoji.value or "").strip() or None

    def controls(self) -> list[ft.Control]:
        t = self.app.t
        return [
            self.name,
            ft.Row(
                [ft.Text(t("ui.quantity"), size=16, expand=True),
                 self.less, self.quantity_text, self.more],
            ),
            ft.Row([self.tab]),
            ft.Row([self.source]),
            ft.Row([self.luggage]),
            self.emoji,
            self.notes,
            self.shopping,
        ]


def details_view(app: App, trip_id: int, item_id: int) -> ft.View:
    """Details of one item on a trip. KeyError if it no longer exists."""
    t = app.t
    item = app.storage.get_item(item_id)
    if item.trip_id != trip_id:
        raise KeyError(item_id)
    catalogue_name = t.item(item.catalogue_id) if item.catalogue_id else None
    form = ItemForm(
        app, trip_id,
        name=item.name or catalogue_name or "",
        tab=item.tab, source=item.source, luggage=item.luggage, quantity=item.quantity,
        emoji=item.emoji, notes=item.notes, shopping=item.shopping,
    )
    back = f"/trip/{trip_id}"

    def save():
        name = form.valid_name()
        if name is None:
            return
        app.storage.update_item(
            item_id,
            # A catalogue item keeps following the app language until it is renamed.
            name=None if name == catalogue_name else name,
            quantity=form.quantity,
            tab=form.tab.value,
            source=form.source.value,
            luggage=form.luggage.value,
            emoji=form.emoji_value,
            notes=(form.notes.value or "").strip(),
            shopping=bool(form.shopping.value),
        )
        app.go(back)

    def set_state(state: State):
        def handler():
            app.storage.set_state(item_id, state)
            app.go(back)

        return handler

    def delete():
        app.storage.delete_item(item_id)
        app.go(back)

    label = item.name or catalogue_name
    buttons: list[ft.Control] = []
    if item.state == State.SUGGESTED:
        buttons.append(ft.OutlinedButton(t("ui.add_to_list"), icon=ft.Icons.ADD,
                                         on_click=set_state(State.TO_PACK)))
    else:
        buttons.append(ft.OutlinedButton(t("ui.take_off_list"), icon=ft.Icons.REMOVE_DONE,
                                         on_click=set_state(State.SUGGESTED)))
    buttons.append(
        ft.TextButton(
            t("ui.delete_item"),
            icon=ft.Icons.DELETE_OUTLINE,
            style=ft.ButtonStyle(color=ft.Colors.ERROR, icon_color=ft.Colors.ERROR),
            on_click=lambda: app.confirm(
                t("ui.delete_item_title"),
                t.format("ui.delete_item_text", name=label),
                t("ui.delete"),
                delete,
            ),
        )
    )
    return _form_view(
        app,
        route=f"/trip/{trip_id}/item/{item_id}",
        title=t("ui.item_details"),
        on_save=save,
        controls=[*form.controls(), ft.Divider(), ft.Column(buttons, spacing=8,
                  horizontal_alignment=ft.CrossAxisAlignment.START)],
    )


def add_view(app: App, trip_id: int, tab: str) -> ft.View:
    """Add your own item to a trip, as `to pack`."""
    t = app.t
    app.storage.get_trip(trip_id)  # KeyError if deleted
    if tab not in app.catalogue.tabs:
        tab = app.catalogue.tabs[0]
    form = ItemForm(app, trip_id, tab=tab, source="essentials")
    form.name.autofocus = True

    def save():
        name = form.valid_name()
        if name is None:
            return
        planner.add_custom_item(
            app.storage, trip_id, name,
            tab=form.tab.value,
            source=form.source.value,
            luggage=form.luggage.value,
            quantity=form.quantity,
            emoji=form.emoji_value,
            notes=(form.notes.value or "").strip(),
            shopping=bool(form.shopping.value),
        )
        app.view_state(trip_id).tab = form.tab.value  # show the new item
        app.go(f"/trip/{trip_id}")

    hint = ft.Text(t("ui.remember_hint"), size=13, color=ft.Colors.ON_SURFACE_VARIANT)
    return _form_view(app, route=f"/trip/{trip_id}/add/{tab}", title=t("ui.add_item"),
                      on_save=save, controls=[*form.controls(), hint])


def _form_view(app: App, *, route: str, title: str, on_save, controls) -> ft.View:
    return ft.View(
        route=route,
        padding=0,
        appbar=ft.AppBar(
            title=ft.Text(title),
            actions=[ft.TextButton(app.t("ui.save"), on_click=on_save)],
        ),
        controls=[
            ft.ListView(
                expand=True,
                padding=ft.Padding.only(left=16, right=16, top=16, bottom=32),
                spacing=16,
                controls=[*controls,
                          ft.FilledButton(app.t("ui.save"), icon=ft.Icons.CHECK,
                                          on_click=on_save)],
            )
        ],
    )


def item_subtitle(app: App, item: TripItem) -> str:
    """Luggage (if not the main one) and notes, for the list row."""
    parts = []
    if item.luggage != DEFAULT_LUGGAGE:
        parts.append(app.t(f"luggage.{item.luggage}"))
    if item.notes:
        parts.append(item.notes.splitlines()[0])
    return " · ".join(parts)
