"""Editing a trip: its items follow the new dates, laundry and choices."""

from datetime import date

import pytest

from core import planner
from core.models import State, TripChoices

JULY_1, JULY_10 = date(2027, 7, 1), date(2027, 7, 10)


def make_trip(store, catalogue, laundry=None, **choices):
    return planner.create_trip(
        store, catalogue, "Summer", JULY_1, JULY_10, TripChoices(**choices), laundry
    )


def by_id(store, trip_id):
    return {i.catalogue_id or i.name: i for i in store.items(trip_id)}


def edit(store, catalogue, trip, end=JULY_10, laundry=None, name="Summer", **choices):
    return planner.edit_trip(
        store, catalogue, trip.id, name, trip.start_date, end, TripChoices(**choices), laundry
    )


def test_edit_changes_details_and_choices(store, catalogue):
    trip = make_trip(store, catalogue)
    edited = edit(store, catalogue, trip, end=date(2027, 7, 3), laundry=2, name="Rome",
                  weather=("cold",))
    assert (edited.name, edited.end_date, edited.laundry_days) == ("Rome", date(2027, 7, 3), 2)
    assert store.trip_choices(trip.id).weather == ("cold",)


def test_new_matches_are_suggested_and_old_suggestions_go(store, catalogue):
    trip = make_trip(store, catalogue, weather=("warm",))
    assert "shorts" in by_id(store, trip.id)
    edit(store, catalogue, trip, weather=("cold",))
    items = by_id(store, trip.id)
    assert "shorts" not in items
    assert items["winter_coat"].state == State.SUGGESTED


def test_items_on_the_list_stay_when_they_no_longer_match(store, catalogue):
    trip = make_trip(store, catalogue, weather=("warm",))
    shorts = by_id(store, trip.id)["shorts"]
    store.set_state(shorts.id, State.PACKED)
    edit(store, catalogue, trip, weather=("cold",))
    assert store.get_item(shorts.id).state == State.PACKED


def test_states_notes_and_custom_items_survive(store, catalogue):
    trip = make_trip(store, catalogue)
    socks = by_id(store, trip.id)["socks"]
    store.update_item(socks.id, state=State.TO_PACK, notes="wool")
    mug = planner.add_custom_item(store, trip.id, "Mug", "misc")
    edit(store, catalogue, trip, transport=("car",))
    socks = store.get_item(socks.id)
    assert (socks.state, socks.notes) == (State.TO_PACK, "wool")
    assert store.get_item(mug.id).state == State.TO_PACK
    assert [i.name for i in store.items(trip.id)].count("Mug") == 1  # not suggested twice


def test_item_moves_to_a_topic_that_is_still_selected(store, catalogue):
    trip = make_trip(store, catalogue, activities=("beach",))
    swimwear = by_id(store, trip.id)["swimwear"]
    assert swimwear.source == "beach"
    store.set_state(swimwear.id, State.TO_PACK)
    edit(store, catalogue, trip, activities=("essentials",), transport=("cruise",))
    assert store.get_item(swimwear.id).source == "cruise"


def test_quantities_follow_the_dates_unless_changed_by_hand(store, catalogue):
    trip = make_trip(store, catalogue)  # 10 days, no laundry
    items = by_id(store, trip.id)
    assert items["socks"].quantity == 10
    store.update_item(items["tshirts"].id, quantity=4)
    edit(store, catalogue, trip, end=date(2027, 7, 14))
    assert store.get_item(items["socks"].id).quantity == 14
    assert store.get_item(items["tshirts"].id).quantity == 4  # the user's number
    edit(store, catalogue, store.get_trip(trip.id), end=date(2027, 7, 14), laundry=5)
    assert store.get_item(items["socks"].id).quantity == 5


def test_edit_is_all_or_nothing(store, catalogue):
    trip = make_trip(store, catalogue)
    before = store.items(trip.id)
    with pytest.raises(ValueError):
        edit(store, catalogue, trip, end=date(2027, 6, 1), weather=("cold",))
    assert store.items(trip.id) == before
    assert store.trip_choices(trip.id) == TripChoices()


def test_custom_item_with_notes(store, catalogue):
    trip = make_trip(store, catalogue)
    item = planner.add_custom_item(store, trip.id, "Mug", "misc", notes="blue")
    assert (item.notes, item.state) == ("blue", State.TO_PACK)


def test_adding_a_catalogue_item_uses_the_trips_own_row(store, catalogue):
    trip = make_trip(store, catalogue, activities=("essentials",))
    socks = by_id(store, trip.id)["socks"]
    choice = planner.catalogue_choice(store, catalogue, trip.id, "socks")
    assert choice.existing == socks and choice.quantity == socks.quantity
    count = len(store.items(trip.id))
    added = planner.add_catalogue_item(store, catalogue, trip.id, "socks", tab="clothing",
                                       source="essentials", quantity=3, notes="wool")
    assert added.id == socks.id and len(store.items(trip.id)) == count
    assert (added.state, added.quantity, added.notes) == (State.TO_PACK, 3, "wool")
    store.set_state(socks.id, State.PACKED)
    again = planner.add_catalogue_item(store, catalogue, trip.id, "socks", tab="clothing",
                                       source="essentials", quantity=3)
    assert again.state == State.PACKED  # stays packed


def test_adding_a_catalogue_item_the_trip_lacks(store, catalogue):
    trip = make_trip(store, catalogue, activities=("essentials",))
    assert "ski_goggles" not in by_id(store, trip.id)
    choice = planner.catalogue_choice(store, catalogue, trip.id, "ski_goggles")
    assert choice.existing is None
    assert choice.source == "wintersport" and choice.tab == catalogue.by_id["ski_goggles"].tab
    added = planner.add_catalogue_item(store, catalogue, trip.id, "ski_goggles",
                                       tab=choice.tab, source=choice.source,
                                       quantity=choice.quantity, emoji=choice.emoji)
    assert (added.catalogue_id, added.name, added.state) == ("ski_goggles", None, State.TO_PACK)
    assert store.custom_items() == []  # catalogue items aren't remembered as custom ones
