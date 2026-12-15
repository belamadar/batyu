import json
import sqlite3
from datetime import date

import pytest

from core import planner
from core.models import State, TripChoices
from core.storage import SCHEMA_VERSION, Storage, StorageError

JULY_1 = date(2027, 7, 1)
JULY_10 = date(2027, 7, 10)


def new_trip(store, catalogue, name="Summer", **choices):
    choices.setdefault("weather", ("warm",))
    return planner.create_trip(store, catalogue, name, JULY_1, JULY_10, TripChoices(**choices), 6)


def item(store, trip, catalogue_id):
    return next(i for i in store.items(trip.id) if i.catalogue_id == catalogue_id)


def test_new_database_is_migrated(store):
    assert store.schema_version == SCHEMA_VERSION


def test_newer_database_is_refused(tmp_path):
    path = tmp_path / "db.sqlite3"
    db = sqlite3.connect(path)
    db.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1}")
    db.close()
    with pytest.raises(StorageError):
        Storage(path)


def test_data_survives_reopening(tmp_path, catalogue):
    path = tmp_path / "db.sqlite3"
    with Storage(path) as store:
        trip = new_trip(store, catalogue)
        store.set_state(item(store, trip, "socks").id, State.PACKED)
    with Storage(path) as store:
        assert store.get_trip(trip.id).name == "Summer"
        assert item(store, trip, "socks").state == State.PACKED
        assert item(store, trip, "socks").quantity == 6


def test_trip_choices_round_trip(store, catalogue):
    choices = TripChoices(
        transport=("plane", "car"), weather=("warm",), activities=("essentials", "beach"),
        clothing_sets=("bras",), custom_topics=("Fishing",),
    )
    trip = planner.create_trip(store, catalogue, "x", JULY_1, JULY_10, choices)
    assert store.trip_choices(trip.id) == choices
    assert trip.days == 10 and trip.nights == 9 and trip.laundry_days is None


def test_progress_ignores_suggested_items(store, catalogue):
    trip = new_trip(store, catalogue)
    assert store.list_trips()[0].added == 0
    store.set_state(item(store, trip, "socks").id, State.TO_PACK)
    store.set_state(item(store, trip, "phone").id, State.PACKED)
    summary = store.list_trips()[0]
    assert (summary.packed, summary.added, summary.percent) == (1, 2, 50)


def test_every_transition_can_be_undone(store, catalogue):
    trip = new_trip(store, catalogue)
    socks = item(store, trip, "socks")
    for state in (State.TO_PACK, State.PACKED, State.TO_PACK, State.SUGGESTED):
        assert store.set_state(socks.id, state).state == state


def test_update_item(store, catalogue):
    trip = new_trip(store, catalogue)
    socks = item(store, trip, "socks")
    updated = store.update_item(
        socks.id, name="Wool socks", quantity=3, luggage="carry_on", notes="blue",
        shopping=True, emoji="🧦",
    )
    assert (updated.name, updated.catalogue_id, updated.quantity, updated.luggage) == (
        "Wool socks", "socks", 3, "carry_on")
    assert store.shopping_list(trip.id) == [updated]
    with pytest.raises(ValueError):
        store.update_item(socks.id, trip_id=99)


def test_bought_does_not_mark_packed(store, catalogue):
    trip = new_trip(store, catalogue)
    socks = store.update_item(item(store, trip, "socks").id, shopping=True, bought=True)
    assert socks.bought and socks.state == State.SUGGESTED


def test_custom_item_is_remembered_for_its_topic(store, catalogue):
    trip = new_trip(store, catalogue)
    added = planner.add_custom_item(store, trip.id, "  Travel mug ", "misc", "essentials")
    assert added.name == "Travel mug" and added.state == State.TO_PACK
    assert added.position > max(i.position for i in store.items(trip.id) if i.id != added.id)
    later = new_trip(store, catalogue, "Later")
    assert any(i.name == "Travel mug" for i in store.items(later.id))


def test_learning_uses_the_last_trip_with_the_item(store, catalogue):
    first = new_trip(store, catalogue, "First")
    store.set_state(item(store, first, "socks").id, State.PACKED)
    store.set_state(item(store, first, "phone").id, State.PACKED)
    second = new_trip(store, catalogue, "Second")
    assert item(store, second, "socks").state == State.TO_PACK
    assert item(store, second, "toothbrush").state == State.SUGGESTED
    # Phone was offered again on the second trip but not packed: forget it.
    store.set_state(item(store, second, "socks").id, State.PACKED)
    store.set_state(item(store, second, "phone").id, State.SUGGESTED)
    third = new_trip(store, catalogue, "Third")
    assert item(store, third, "socks").state == State.TO_PACK
    assert item(store, third, "phone").state == State.SUGGESTED


def test_duplicate_trip(store, catalogue):
    trip = new_trip(store, catalogue, transport=("plane",))
    store.set_state(item(store, trip, "socks").id, State.PACKED)
    store.update_item(item(store, trip, "cash").id, shopping=True, bought=True)
    copy = store.duplicate_trip(trip.id, "Summer (copy)")
    assert copy.id != trip.id and copy.name == "Summer (copy)"
    assert store.trip_choices(copy.id) == store.trip_choices(trip.id)
    assert len(store.items(copy.id)) == len(store.items(trip.id))
    assert item(store, copy, "socks").state == State.TO_PACK
    cash = item(store, copy, "cash")
    assert cash.shopping and not cash.bought


def test_delete_trip_removes_its_items(store, catalogue):
    trip = new_trip(store, catalogue)
    store.delete_trip(trip.id)
    assert store.list_trips() == []
    assert store.items(trip.id) == []


def test_settings(store):
    assert store.get_setting("language", "en") == "en"
    store.set_setting("language", "hu")
    store.set_setting("language", "de")
    assert store.get_setting("language") == "de"


def test_export_import_round_trip(store, catalogue, tmp_path):
    trip = new_trip(store, catalogue)
    store.set_state(item(store, trip, "socks").id, State.PACKED)
    planner.add_custom_item(store, trip.id, "Mug", "misc", "essentials")
    store.set_setting("theme", "dark")
    exported = json.loads(json.dumps(store.export_data(), ensure_ascii=False))

    with Storage(tmp_path / "other.sqlite3") as other:
        new_trip(other, catalogue, "To be replaced")
        other.import_data(exported)
        assert [s.trip.name for s in other.list_trips()] == ["Summer"]
        assert other.items(trip.id) == store.items(trip.id)
        assert other.custom_items() == store.custom_items()
        assert other.get_setting("theme") == "dark"
        assert other.trip_choices(trip.id) == store.trip_choices(trip.id)


def test_bad_import_changes_nothing(store, catalogue):
    new_trip(store, catalogue)
    before = store.export_data()
    broken = store.export_data()
    broken["trip_item"][0]["state"] = "lost"
    with pytest.raises(StorageError):
        store.import_data(broken)
    with pytest.raises(StorageError):
        store.import_data({"format": "something else"})
    orphan = store.export_data()
    orphan["trip"] = []
    orphan["trip_choice"] = []
    with pytest.raises(StorageError):
        store.import_data(orphan)
    after = store.export_data()
    before.pop("exported_at"), after.pop("exported_at")
    assert after == before


def test_two_hundred_items(store, catalogue):
    trip = new_trip(store, catalogue)
    for n in range(200):
        planner.add_custom_item(store, trip.id, f"Item {n}", "misc", remember=False)
    assert len(store.items(trip.id)) >= 200
