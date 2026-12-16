"""Builds every screen without a running Flet app, and drives the item toggles.
Catches wrong control arguments, which Flet only reports at run time."""

import json
from datetime import date

import flet as ft
import pytest

from core import planner
from core.i18n import Translator
from core.models import State, TripChoices
from ui import new_trip, trip, trips
from ui.app import App, picked_date


@pytest.fixture
def app(store, catalogue, monkeypatch):
    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)
    return App(page=None, storage=store, catalogue=catalogue, t=Translator("hu"))


@pytest.fixture
def trip_id(app):
    return planner.create_trip(
        app.storage, app.catalogue, "Róma", date(2027, 7, 1), date(2027, 7, 10),
        TripChoices(weather=("warm",), transport=("plane",)), 6,
    ).id


def test_trips_screen(app, trip_id):
    assert trips.view(app).route == "/"
    app.storage.delete_trip(trip_id)
    assert trips.view(app).route == "/"  # empty state


def test_new_trip_screen(app):
    assert new_trip.view(app).route == "/new"


def test_trip_screen_states_and_pack_mode(app, trip_id):
    screen = trip.TripScreen(app, trip_id)
    assert screen.show_suggestions  # nothing on the list yet
    assert screen.progress_text.value == "0/0 bepakolva"
    socks = next(i for i in screen.items.values() if i.catalogue_id == "socks")
    row = screen.rows[socks.id]
    assert isinstance(row.leading.content, ft.IconButton)  # + for a suggestion

    row.advance()
    assert app.storage.get_item(socks.id).state == State.TO_PACK
    assert row.leading.content.value is False  # empty box
    row.advance()
    assert app.storage.get_item(socks.id).state == State.PACKED
    assert row.leading.content.value is True  # ticked box
    assert screen.progress_text.value == "1/1 bepakolva"
    row.advance()  # untick
    assert app.storage.get_item(socks.id).state == State.TO_PACK

    screen._mode_changed(type("E", (), {"control": screen.mode, "data": '["pack"]'})())
    assert set(screen.rows) == {socks.id}  # suggestions hidden
    assert screen.mode.selected == ["pack"]
    screen._mode_changed(type("E", (), {"control": screen.mode, "data": None})())
    assert screen.mode.selected == ["plan"] and len(screen.rows) > 1  # back to Plan


def test_taking_an_item_off_the_list_can_be_undone(app, trip_id, monkeypatch):
    screen = trip.TripScreen(app, trip_id)
    socks = next(i for i in screen.items.values() if i.catalogue_id == "socks")
    screen.set_states([socks.id], State.PACKED)
    screen.show_suggestions = False
    screen._build_body()
    offers = []
    monkeypatch.setattr(screen, "offer_undo", lambda *args: offers.append(args))
    screen.rows[socks.id].take_off_list()
    assert app.storage.get_item(socks.id).state == State.SUGGESTED
    assert socks.id not in screen.rows  # hidden in pack mode
    _, ids, state = offers[0]
    screen.set_states(ids, state)  # Undo
    assert app.storage.get_item(socks.id).state == State.PACKED
    assert socks.id in screen.rows


def test_groups_collapse_and_are_struck_through_when_packed(app, trip_id):
    screen = trip.TripScreen(app, trip_id)
    key = next(iter(screen.headers))
    header = screen.headers[key]
    in_group = [r for r in screen.rows.values() if (r.item.tab, r.item.source) == key]
    header.toggle()
    assert all(not r.control.visible for r in in_group)
    assert header.arrow.icon == ft.Icons.KEYBOARD_ARROW_RIGHT
    assert trip.TripScreen(app, trip_id).headers[key].collapsed  # kept for the trip
    header.toggle()
    assert all(r.control.visible for r in in_group)

    first, second = in_group[0], in_group[1]
    screen.set_states([first.item_id, second.item_id], State.TO_PACK)
    assert header.text.style.decoration == ft.TextDecoration.NONE
    screen.set_states([first.item_id], State.PACKED)
    assert header.text.style.decoration == ft.TextDecoration.NONE  # second still to pack
    screen.set_states([second.item_id], State.PACKED)
    assert header.text.style.decoration == ft.TextDecoration.LINE_THROUGH  # suggestions don't count


def test_added_suggestions_move_up_in_place(app, trip_id):
    screen = trip.TripScreen(app, trip_id)
    list_view = screen.tab_lists[screen.tab]
    rows = [c for c in list_view.controls if c in {r.control for r in screen.rows.values()}]
    order = [next(i for i, r in screen.rows.items() if r.control is c) for c in rows]
    first_group = [i for i in order if screen.items[i].source == screen.items[order[0]].source]
    last = first_group[-1]
    screen.rows[last].advance()  # + on the group's last suggestion
    assert screen.tab_lists[screen.tab] is list_view  # reordered, not rebuilt
    assert list_view.controls[1] is screen.rows[last].control  # first under the header
    screen.rows[last].advance()  # ticking it moves nothing
    assert list_view.controls[1] is screen.rows[last].control
    screen.set_states([last], State.SUGGESTED)  # off the list: back in its place
    assert list_view.controls[len(first_group)] is screen.rows[last].control


def test_picked_date_rounds_to_the_nearest_midnight():
    from datetime import datetime, timezone
    assert picked_date(datetime(2027, 6, 30, 22, 0, tzinfo=timezone.utc)) == date(2027, 7, 1)
    assert picked_date(datetime(2027, 7, 1, 0, 0)) == date(2027, 7, 1)
    assert picked_date(date(2027, 7, 1)) == date(2027, 7, 1)


def test_every_option_has_an_icon(catalogue):
    from pathlib import Path

    from ui.icons import option_icon

    assets = Path(__file__).parents[1] / "src" / "assets"
    options = catalogue.transport + catalogue.weather + catalogue.activities + catalogue.clothing_sets
    for option in options:
        assert (assets / option_icon(catalogue, option)).is_file(), option


@pytest.fixture
def routes(app, monkeypatch):
    """Routes the app navigated to, instead of navigating."""
    went = []
    monkeypatch.setattr(app, "go", went.append)
    return went


def test_routes_build_their_view_stacks(app, trip_id):
    socks = next(i for i in app.storage.items(trip_id) if i.catalogue_id == "socks")
    for route, last in [
        ("/new", "/new"),
        ("/settings", "/settings"),
        (f"/trip/{trip_id}", f"/trip/{trip_id}"),
        (f"/trip/{trip_id}/edit", f"/trip/{trip_id}/edit"),
        (f"/trip/{trip_id}/summary", f"/trip/{trip_id}/summary"),
        (f"/trip/{trip_id}/add/health", f"/trip/{trip_id}/add/health"),
        (f"/trip/{trip_id}/item/{socks.id}", f"/trip/{trip_id}/item/{socks.id}"),
        (f"/trip/{trip_id}/item/999999", f"/trip/{trip_id}"),  # deleted item
    ]:
        assert app._views_for(route)[-1].route == last, route
    assert app._views_for("/trip/999999") == []  # deleted trip


def test_settings_screen(app, trip_id, routes, monkeypatch):
    from ui import settings

    shown = []
    monkeypatch.setattr(app, "show_route", lambda: shown.append(app.t.code))
    screen = settings.SettingsScreen(app)
    assert screen.language.value == settings.DEVICE and screen.theme.value == "system"
    screen.language.value = "en"
    screen._language_changed(type("E", (), {"control": screen.language})())
    assert app.t.code == "en" and app.storage.get_setting("language") == "en"
    screen.theme.value = "dark"
    screen._theme_changed(type("E", (), {"control": screen.theme})())
    assert app.theme_setting == "dark" and shown == ["en", "en"]

    backup = json.loads(screen.backup_bytes())
    app.storage.delete_trip(trip_id)
    confirms = []
    monkeypatch.setattr(app, "confirm", lambda *args: confirms.append(args))
    screen.confirm_import(backup)
    assert "1 trip" in confirms[0][1]
    snacks = []
    monkeypatch.setattr(screen, "_snack", snacks.append)
    confirms[0][3]()  # Restore
    assert [s.trip.id for s in app.storage.list_trips()] == [trip_id]
    assert snacks == ["ui.backup_restored"] and routes == ["/"]
    screen.confirm_import({"not": "a backup"})
    assert snacks[-1] == "ui.backup_invalid"


def test_summary_screen(app, trip_id):
    from ui import summary

    screen = summary.SummaryScreen(app, trip_id)
    assert screen.text.value.startswith("Róma\n")
    assert "A lista még üres." in screen.text.value
    screen._group_changed(type("E", (), {"data": '["luggage"]'})())
    assert screen.by_luggage and screen.group.selected == ["luggage"]


def test_item_details_saves_changes(app, trip_id, routes):
    from ui import item

    socks = next(i for i in app.storage.items(trip_id) if i.catalogue_id == "socks")
    view = item.details_view(app, trip_id, socks.id)
    form_save = view.appbar.actions[0].on_click
    # Unchanged name: the catalogue item keeps following the app language.
    form_save()
    assert app.storage.get_item(socks.id).name is None
    assert routes == [f"/trip/{trip_id}"]


def test_item_form_edits(app, trip_id, routes):
    from ui import item

    socks = next(i for i in app.storage.items(trip_id) if i.catalogue_id == "socks")
    form = item.ItemForm(app, trip_id, name="Zokni", tab="clothing", source="essentials",
                         quantity=1)
    form._less()
    assert form.quantity is None and form.quantity_text.value == "–"
    form._more()
    form._more()
    assert form.quantity == 2
    form.name.value = " "
    assert form.valid_name() is None and form.name.error


def test_item_details_rename_notes_and_take_off(app, trip_id, routes, monkeypatch):
    from ui import item

    socks = next(i for i in app.storage.items(trip_id) if i.catalogue_id == "socks")
    app.storage.set_state(socks.id, State.TO_PACK)
    captured = {}
    real_form = item.ItemForm

    def spy(*args, **kwargs):
        captured["form"] = real_form(*args, **kwargs)
        return captured["form"]

    monkeypatch.setattr(item, "ItemForm", spy)
    view = item.details_view(app, trip_id, socks.id)
    form = captured["form"]
    form.name.value = "Gyapjúzokni"
    form.notes.value = "  kettő pár  "
    form.luggage.value = "carry_on"
    view.appbar.actions[0].on_click()
    saved = app.storage.get_item(socks.id)
    assert (saved.name, saved.notes, saved.luggage) == ("Gyapjúzokni", "kettő pár", "carry_on")
    assert item.item_subtitle(app, saved) == "Kézipoggyász · kettő pár"

    view = item.details_view(app, trip_id, socks.id)
    take_off = next(c for c in view.controls[0].controls[-2].controls
                    if isinstance(c, ft.OutlinedButton))
    take_off.on_click()
    assert app.storage.get_item(socks.id).state == State.SUGGESTED


def test_add_item(app, trip_id, routes, monkeypatch):
    from ui import item

    captured = {}
    real_form = item.ItemForm
    monkeypatch.setattr(item, "ItemForm",
                        lambda *a, **k: captured.setdefault("form", real_form(*a, **k)))
    view = item.add_view(app, trip_id, "health")
    form = captured["form"]
    assert (form.tab.value, form.source.value, form.quantity) == ("health", "essentials", 1)
    view.appbar.actions[0].on_click()  # no name
    assert form.name.error and not routes
    form.name.value = "Vitamins"
    view.appbar.actions[0].on_click()
    added = app.storage.items(trip_id)[-1]
    assert (added.name, added.tab, added.state) == ("Vitamins", "health", State.TO_PACK)
    assert [c.name for c in app.storage.custom_items()] == ["Vitamins"]  # remembered
    assert app.view_state(trip_id).tab == "health"  # the list opens on its tab


def test_add_item_offers_catalogue_matches(app, trip_id, routes, monkeypatch):
    from ui import item

    captured = {}
    real_matches = item.CatalogueMatches
    monkeypatch.setattr(item, "CatalogueMatches",
                        lambda *a: captured.setdefault("m", real_matches(*a)))
    view = item.add_view(app, trip_id, "health")
    matches = captured["m"]
    form = matches.form
    form.name.value = "zok"
    matches.name_changed()
    assert matches.control.visible
    first = matches.list.controls[0]
    assert first.title.value == "Zokni" and "Javasolt" in first.subtitle.value
    first.on_click()  # pick socks
    socks = next(i for i in app.storage.items(trip_id) if i.catalogue_id == "socks")
    assert (form.name.value, form.tab.value, form.quantity) == ("Zokni", "clothing", socks.quantity)
    assert not matches.control.visible
    count = len(app.storage.items(trip_id))
    view.appbar.actions[0].on_click()
    assert app.storage.get_item(socks.id).state == State.TO_PACK
    assert len(app.storage.items(trip_id)) == count and app.storage.custom_items() == []
    assert app.view_state(trip_id).tab == "clothing"

    captured.clear()
    view = item.add_view(app, trip_id, "misc")
    matches = captured["m"]
    matches.form.name.value = "Naptej"
    matches.name_changed()
    matches.list.controls[0].on_click()
    matches.form.name.value = "Naptej 50+"  # renamed after picking: the user's own item
    matches.name_changed()
    assert matches.picked is None
    view.appbar.actions[0].on_click()
    assert [c.name for c in app.storage.custom_items()] == ["Naptej 50+"]


def test_search_catalogue(catalogue):
    from core.i18n import Translator
    from core.search import search_catalogue

    hu = Translator("hu")
    found = search_catalogue(catalogue, hu.item, "zokni")
    assert found[0].id == "socks" and len(found) <= 6
    assert search_catalogue(catalogue, hu.item, "furdo")[0].id == "swimwear"  # no accents
    assert search_catalogue(catalogue, hu.item, "  ") == []


def test_edit_trip_form_is_prefilled_and_saves(app, trip_id, routes):
    view = new_trip.view(app, trip_id)
    name_field = view.controls[0].controls[0]
    assert name_field.value == "Róma"
    name_field.value = "Róma 2"
    view.appbar.actions[0].on_click()
    assert app.storage.get_trip(trip_id).name == "Róma 2"
    assert app.storage.trip_choices(trip_id).weather == ("warm",)  # kept
    assert routes == [f"/trip/{trip_id}"]


def test_duplicate_opens_the_copy_for_editing(app, trip_id, routes):
    app.duplicate_trip(trip_id)
    copy = app.storage.list_trips()[0].trip
    assert copy.id != trip_id and copy.name == "Róma (másolat)"
    assert routes == [f"/trip/{copy.id}/edit"]


def test_trip_screen_keeps_tab_and_pack_mode(app, trip_id, routes):
    screen = trip.TripScreen(app, trip_id)
    screen.tab = screen.tab_ids[1]
    screen.show_suggestions = False
    again = trip.TripScreen(app, trip_id)
    assert again.tab == screen.tab_ids[1] and not again.show_suggestions
    again.add_item()
    assert routes[-1] == f"/trip/{trip_id}/add/{screen.tab_ids[1]}"


def test_search_finds_items_in_every_tab(app, trip_id):
    screen = trip.TripScreen(app, trip_id)
    screen.show_suggestions = False  # search ignores Pack mode
    screen.open_search()
    assert screen.searching and not screen.rows
    screen.search_field.value = "zokni"
    screen._query_changed(type("E", (), {"control": screen.search_field})())
    names = [trip.item_label(app, r.item) for r in screen.rows.values()]
    assert names and all("okni" in n for n in names)
    row = next(iter(screen.rows.values()))
    row.advance()  # works on results; nothing jumps
    assert row.item.state == State.TO_PACK and row.item_id in screen.rows
    screen.close_search()
    assert not screen.searching
    assert set(screen.rows) == {row.item_id}  # back to the Pack list


def test_filters_hide_packed_and_other_luggage(app, trip_id):
    screen = trip.TripScreen(app, trip_id)
    items = list(screen.items.values())
    screen.set_states([i.id for i in items[:3]], State.TO_PACK)
    screen.set_states([items[0].id], State.PACKED)
    app.storage.update_item(items[1].id, luggage="carry_on")
    screen = trip.TripScreen(app, trip_id)
    screen.show_suggestions = False
    labels = [m.content for m in screen.filter_button.items if m.content]
    assert "Bepakoltak elrejtése" in labels
    screen.set_filter(hide_packed=True)
    assert set(screen.rows) == {items[1].id, items[2].id}
    assert screen.filter_button.items[0].checked
    screen.set_filter(luggage="carry_on")
    assert set(screen.rows) == {items[1].id}
    screen.set_filter(luggage="personal")
    assert not screen.rows  # "nothing matches", with the filter still reachable
    screen.set_filter(hide_packed=False, luggage=None)
    assert set(screen.rows) == {i.id for i in items[:3]}


def test_item_menu_follows_the_state(app, trip_id, routes):
    screen = trip.TripScreen(app, trip_id)
    socks = next(i for i in screen.items.values() if i.catalogue_id == "socks")
    row = screen.rows[socks.id]
    labels = lambda: [m.content for m in row.menu.items]  # noqa: E731
    assert labels() == ["Szerkesztés", "Listához adás", "Törlés ebből az útból"]
    row.menu.items[1].on_click()  # add to list
    assert app.storage.get_item(socks.id).state == State.TO_PACK
    assert labels()[1] == "Levétel a listáról"
    row.menu.items[0].on_click()  # edit
    assert routes == [f"/trip/{trip_id}/item/{socks.id}"]


def test_deleting_an_item_from_the_list(app, trip_id):
    screen = trip.TripScreen(app, trip_id)
    socks = next(i for i in screen.items.values() if i.catalogue_id == "socks")
    screen.delete_item(socks.id)
    assert socks.id not in screen.rows and socks.id not in screen.items
    assert all(i.id != socks.id for i in app.storage.items(trip_id))
