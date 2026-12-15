from core.catalogue import Catalogue, CatalogueItem
from core.listing import arrange, complete, progress, show_suggestions_by_default
from core.models import State, TripItem


def make_catalogue():
    return Catalogue(
        tabs=("clothing", "hygiene"),
        activities=("essentials", "beach"),
        transport=("plane",),
        weather=(),
        clothing_sets=(),
        luggage=("main",),
        items=(CatalogueItem("x", "clothing", ("essentials",)),),
    )


def make_item(id, tab, source, state=State.SUGGESTED):
    return TripItem(id, 1, None, f"item{id}", tab, source, None, state, id, "main", None, "",
                    False, False)


def shape(arranged):
    return [(t.tab, [(g.source, [i.id for i in g.items]) for g in t.groups]) for t in arranged]


def test_tabs_and_groups_follow_the_fixed_order():
    items = [
        make_item(1, "hygiene", "beach"),
        make_item(2, "clothing", "custom:Fishing"),
        make_item(3, "clothing", "plane"),
        make_item(4, "clothing", "essentials"),
        make_item(5, "clothing", "plane"),
    ]
    assert shape(arrange(items, make_catalogue(), show_suggestions=True)) == [
        ("clothing", [("essentials", [4]), ("plane", [3, 5]), ("custom:Fishing", [2])]),
        ("hygiene", [("beach", [1])]),
    ]


def test_items_on_the_list_come_before_suggestions():
    items = [
        make_item(1, "clothing", "essentials"),
        make_item(2, "clothing", "essentials", State.PACKED),
        make_item(3, "clothing", "essentials"),
        make_item(4, "clothing", "essentials", State.TO_PACK),
        make_item(5, "clothing", "plane"),
    ]
    assert shape(arrange(items, make_catalogue(), show_suggestions=True)) == [
        ("clothing", [("essentials", [2, 4, 1, 3]), ("plane", [5])]),  # ticking moves nothing
    ]


def test_hiding_suggestions_hides_empty_tabs():
    items = [
        make_item(1, "hygiene", "beach"),
        make_item(2, "clothing", "essentials", State.TO_PACK),
        make_item(3, "clothing", "essentials", State.PACKED),
        make_item(4, "clothing", "essentials"),
    ]
    assert shape(arrange(items, make_catalogue(), show_suggestions=False)) == [
        ("clothing", [("essentials", [2, 3])]),
    ]


def test_suggestions_shown_until_something_is_on_the_list():
    suggested = [make_item(1, "clothing", "essentials")]
    assert show_suggestions_by_default(suggested)
    assert progress(suggested) == (0, 0)
    mixed = suggested + [
        make_item(2, "clothing", "essentials", State.TO_PACK),
        make_item(3, "clothing", "essentials", State.PACKED),
    ]
    assert not show_suggestions_by_default(mixed)
    assert progress(mixed) == (1, 2)


def test_a_group_is_complete_when_everything_on_the_list_is_packed():
    assert not complete([make_item(1, "clothing", "essentials")])
    packed = make_item(2, "clothing", "essentials", State.PACKED)
    assert complete([packed, make_item(1, "clothing", "essentials")])
    assert not complete([packed, make_item(3, "clothing", "essentials", State.TO_PACK)])
