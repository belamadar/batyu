"""Builds every screen without a running Flet app, and drives the item toggles.
Catches wrong control arguments, which Flet only reports at run time."""

from datetime import date

import flet as ft
import pytest

from core import planner
from core.i18n import Translator
from core.listing import Mode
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


def test_trip_screen_plan_then_pack(app, trip_id):
    screen = trip.TripScreen(app, trip_id)
    assert screen.mode == Mode.PLAN  # nothing on the list yet
    assert screen.progress_text.value == "0/0 bepakolva"
    socks = next(i for i in screen.items.values() if i.catalogue_id == "socks")

    screen.rows[socks.id]._toggle()  # Plan: put on the list
    assert app.storage.get_item(socks.id).state == State.TO_PACK
    assert screen.rows[socks.id].checkbox.value is True

    screen.mode = Mode.PACK
    screen._build_body()
    assert set(screen.rows) == {socks.id}  # Pack shows only the list
    screen.rows[socks.id]._toggle()
    assert app.storage.get_item(socks.id).state == State.PACKED
    assert screen.progress_text.value == "1/1 bepakolva"
    screen.rows[socks.id]._toggle()  # undo
    assert app.storage.get_item(socks.id).state == State.TO_PACK


def test_add_all_puts_a_group_on_the_list(app, trip_id):
    screen = trip.TripScreen(app, trip_id)
    button, ids = screen.add_all_buttons[0]
    assert button.visible
    button.on_click()
    assert {app.storage.get_item(i).state for i in ids} == {State.TO_PACK}
    assert not button.visible


def test_picked_date_rounds_to_the_nearest_midnight():
    from datetime import datetime, timezone
    assert picked_date(datetime(2027, 6, 30, 22, 0, tzinfo=timezone.utc)) == date(2027, 7, 1)
    assert picked_date(datetime(2027, 7, 1, 0, 0)) == date(2027, 7, 1)
    assert picked_date(date(2027, 7, 1)) == date(2027, 7, 1)
