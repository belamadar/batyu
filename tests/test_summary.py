from datetime import date

from core import planner
from core.i18n import Translator
from core.models import State, TripChoices
from core.summary import summary_text


def make(store, catalogue):
    trip = planner.create_trip(store, catalogue, "Róma", date(2027, 7, 1), date(2027, 7, 10),
                               TripChoices(), 6)
    by_id = {i.catalogue_id: i for i in store.items(trip.id)}
    store.set_state(by_id["socks"].id, State.PACKED)
    store.update_item(by_id["socks"].id, luggage="carry_on", notes="Wool\nsecond line")
    store.set_state(by_id["id_card"].id, State.TO_PACK)
    return trip, store.items(trip.id)


def test_summary_by_category(store, catalogue):
    trip, items = make(store, catalogue)
    text = summary_text(trip, items, catalogue, Translator("en"))
    assert text == (
        "Róma\n1 Jul – 10 Jul 2027 · 10 days\n1 of 2 packed\n"
        "\nClothing:\n☑ Socks ×6 (Carry-on, Wool)\n"
        "\nDocuments:\n☐ ID card\n"
    )


def test_summary_by_luggage_and_only_to_pack(store, catalogue):
    trip, items = make(store, catalogue)
    en = Translator("en")
    by_luggage = summary_text(trip, items, catalogue, en, by_luggage=True)
    assert "Main luggage:\n☐ ID card\n\nCarry-on:\n☑ Socks ×6 (Wool)\n" in by_luggage
    to_pack = summary_text(trip, items, catalogue, en, only_to_pack=True)
    assert "Socks" not in to_pack and "☐ ID card" in to_pack


def test_summary_of_an_empty_list(store, catalogue):
    trip = planner.create_trip(store, catalogue, "X", date(2027, 7, 1), date(2027, 7, 1),
                               TripChoices())
    text = summary_text(trip, store.items(trip.id), catalogue, Translator("hu"))
    assert text.endswith("\nA lista még üres.\n")
