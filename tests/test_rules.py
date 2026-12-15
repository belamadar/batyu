from datetime import date

import pytest

from core.catalogue import Catalogue, CatalogueItem, QuantityRule
from core.models import CustomItem, State, TripChoices, custom_topic, trip_days
from core.rules import (
    TripFacts,
    item_quantity,
    learning_key,
    matches_clothing_sets,
    matches_weather,
    pick_source,
    suggest,
    wear_days,
)


def make_catalogue(*items: CatalogueItem) -> Catalogue:
    return Catalogue(
        tabs=("clothing", "misc"),
        activities=("essentials", "beach", "hiking"),
        transport=("plane", "car"),
        weather=("cold", "mild", "warm", "hot", "rain"),
        clothing_sets=("dresses_skirts", "baby"),
        luggage=("main", "carry_on", "personal"),
        items=items,
    )


def facts(days=5, laundry=None, **choices) -> TripFacts:
    return TripFacts(days, laundry, TripChoices(**choices))


# -- days -------------------------------------------------------------------

def test_trip_days_counts_both_ends():
    assert trip_days(date(2027, 7, 1), date(2027, 7, 10)) == 10
    assert trip_days(date(2027, 7, 1), date(2027, 7, 1)) == 1


def test_trip_days_rejects_end_before_start():
    with pytest.raises(ValueError):
        trip_days(date(2027, 7, 2), date(2027, 7, 1))


# -- quantity ---------------------------------------------------------------

def test_socks_ten_days_laundry_every_six():
    assert item_quantity(QuantityRule(1.0), days=10, laundry_days=6) == 6


def test_quantity_without_laundry_uses_all_days():
    assert item_quantity(QuantityRule(1.0), days=10, laundry_days=None) == 10


def test_laundry_longer_than_trip():
    assert wear_days(4, 7) == 4
    assert item_quantity(QuantityRule(1.0), days=4, laundry_days=7) == 4


def test_quantity_rounds_up():
    assert item_quantity(QuantityRule(0.25), days=5, laundry_days=None) == 2
    assert item_quantity(QuantityRule(0.15), days=1, laundry_days=None) == 1


def test_quantity_has_no_float_noise():
    # 10 * 0.3 is 3.0000000000000004 in floating point; must still be 3.
    assert item_quantity(QuantityRule(0.3), days=10, laundry_days=None) == 3
    assert item_quantity(QuantityRule(0.1), days=30, laundry_days=None) == 3


def test_quantity_limited_by_max():
    assert item_quantity(QuantityRule(1.0, max=4), days=10, laundry_days=None) == 4


def test_no_rule_means_no_number():
    assert item_quantity(None, days=10, laundry_days=3) is None


# -- weather ----------------------------------------------------------------

def test_untagged_item_suits_any_weather():
    assert matches_weather([], ["cold"])


def test_shorts_not_suggested_for_cold_and_mild():
    assert not matches_weather(["warm", "hot"], ["cold", "mild"])


def test_one_matching_weather_is_enough():
    assert matches_weather(["warm", "hot"], ["mild", "hot"])


def test_no_weather_selected_filters_nothing():
    assert matches_weather(["warm", "hot"], [])


def test_weather_filter_in_suggest():
    cat = make_catalogue(
        CatalogueItem("shorts", "clothing", ("essentials",), weather=("warm", "hot")),
        CatalogueItem("socks", "clothing", ("essentials",)),
    )
    ids = [i.catalogue_id for i in suggest(cat, facts(weather=("cold", "mild")))]
    assert ids == ["socks"]


# -- clothing sets ----------------------------------------------------------

def test_clothing_sets():
    assert matches_clothing_sets([], [])
    assert not matches_clothing_sets(["baby"], [])
    assert matches_clothing_sets(["baby"], ["dresses_skirts", "baby"])


# -- sources and de-duplication ---------------------------------------------

def test_item_needs_a_selected_source():
    cat = make_catalogue(CatalogueItem("boots", "clothing", ("hiking",)))
    assert suggest(cat, facts()) == []
    assert len(suggest(cat, facts(activities=("essentials", "hiking")))) == 1


def test_transport_is_a_source():
    cat = make_catalogue(CatalogueItem("boarding_pass", "misc", ("plane",)))
    assert suggest(cat, facts(transport=("plane",)))[0].source == "plane"


def test_one_row_per_item_even_with_several_matching_sources():
    cat = make_catalogue(CatalogueItem("sunscreen", "misc", ("hiking", "beach", "plane")))
    result = suggest(
        cat, facts(activities=("hiking", "beach"), transport=("plane",))
    )
    assert len(result) == 1


def test_first_source_in_fixed_order_wins():
    order = ("essentials", "beach", "hiking", "plane", "car")
    # Selection order and item order do not matter, only the fixed order.
    assert pick_source(["plane", "hiking", "beach"], ["plane", "hiking", "beach"], order) == "beach"
    assert pick_source(["car", "plane"], ["car", "plane"], order) == "plane"
    assert pick_source(["car"], ["plane"], order) is None


def test_catalogue_order_is_kept():
    cat = make_catalogue(
        CatalogueItem("b", "misc", ("essentials",)),
        CatalogueItem("a", "misc", ("essentials",)),
    )
    result = suggest(cat, facts())
    assert [i.catalogue_id for i in result] == ["b", "a"]
    assert [i.position for i in result] == [0, 1]


# -- custom items and learning ----------------------------------------------

def test_custom_items_follow_their_topic():
    cat = make_catalogue()
    fishing = custom_topic("Fishing")
    rod = CustomItem(1, "Fishing rod", "misc", fishing)
    mug = CustomItem(2, "Mug", "misc", "essentials")
    result = suggest(cat, facts(custom_topics=("Fishing",)), custom_items=[rod, mug])
    assert [(i.name, i.source) for i in result] == [("Fishing rod", fishing), ("Mug", "essentials")]
    assert [i.name for i in suggest(cat, facts(), custom_items=[rod, mug])] == ["Mug"]


def test_custom_items_with_same_name_are_one_row():
    cat = make_catalogue()
    items = [CustomItem(1, "Mug", "misc", "essentials"), CustomItem(2, "mug ", "misc", "essentials")]
    assert len(suggest(cat, facts(), custom_items=items)) == 1


def test_items_packed_last_time_start_as_to_pack():
    cat = make_catalogue(
        CatalogueItem("socks", "clothing", ("essentials",)),
        CatalogueItem("hat", "clothing", ("essentials",)),
    )
    packed = frozenset({learning_key("socks", None), learning_key(None, "Mug")})
    result = suggest(
        cat, facts(), custom_items=[CustomItem(1, "Mug", "misc", "essentials")],
        packed_last_time=packed,
    )
    assert {(i.catalogue_id or i.name): i.state for i in result} == {
        "socks": State.TO_PACK,
        "hat": State.SUGGESTED,
        "Mug": State.TO_PACK,
    }


# -- the real catalogue -----------------------------------------------------

def test_real_catalogue_example_trip(catalogue):
    result = suggest(
        catalogue,
        facts(days=10, laundry=6, weather=("cold", "mild"), transport=("plane",)),
    )
    by_id = {i.catalogue_id: i for i in result}
    assert by_id["socks"].quantity == 6
    assert by_id["socks"].source == "essentials"
    assert "shorts" not in by_id
    assert "winter_coat" in by_id
    assert by_id["boarding_pass"].source == "plane"
    assert "dresses" not in by_id  # clothing set not selected
    assert by_id["phone"].quantity is None
    assert len(by_id) == len(result)
