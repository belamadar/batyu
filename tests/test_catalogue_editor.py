"""The catalogue editor (tools/catalogue_editor): its document model on copies
of the real files, and its window built without a running app."""

import json
import shutil

import flet as ft
import pytest

from catalogue_editor.document import Document, Filters, slug
from catalogue_editor.editor import Editor
from core.catalogue import CATALOGUE_FILE, CatalogueError, load_catalogue
from core.i18n import I18N_DIR, missing_keys


@pytest.fixture
def doc(tmp_path):
    shutil.copy(CATALOGUE_FILE, tmp_path / "catalogue.json")
    shutil.copytree(I18N_DIR, tmp_path / "i18n")
    return Document(tmp_path / "catalogue.json", tmp_path / "i18n")


def test_saving_unchanged_files_changes_nothing(doc):
    assert doc.catalogue_text() == CATALOGUE_FILE.read_text(encoding="utf-8")
    for code in doc.languages:
        assert doc.strings_text(code) == (I18N_DIR / f"{code}.json").read_text(encoding="utf-8")


def test_adding_an_item(doc, tmp_path):
    item = doc.new_item("hygiene", ["beach"])
    assert doc.rename_item(item, "aloe_gel") is None
    doc.set_name("item.aloe_gel", "en", "Aloe vera gel")
    doc.set_name("item.aloe_gel", "hu", "Aloe vera gél")
    doc.toggle(item, "weather", "hot")
    doc.toggle(item, "weather", "warm")
    doc.set_fields(item, emoji="🧴", per_day=0.2, max=2)
    doc.save()

    catalogue = load_catalogue(tmp_path / "catalogue.json")
    saved = catalogue.by_id["aloe_gel"]
    assert saved.weather == ("warm", "hot")  # catalogue order
    assert saved.quantity.max == 2
    hygiene = [i.id for i in catalogue.items if i.tab == "hygiene"]
    assert hygiene[-1] == "aloe_gel"  # at the end of its category
    assert missing_keys(catalogue, tmp_path / "i18n") == {}
    assert item.saved
    assert doc.rename_item(item, "other") is not None  # ids are fixed once saved


def test_save_refuses_a_broken_catalogue(doc):
    item = doc.new_item("misc")
    doc.toggle(item, "sources", item.sources[0])  # no topic left
    assert any("at least one source" in e for e in doc.errors())
    assert any("no English name" in e for e in doc.errors())
    with pytest.raises(CatalogueError):
        doc.save()


def test_deleting_keeps_names_of_saved_items_only(doc):
    socks = doc.find("socks")
    doc.delete_item(socks)
    new = doc.new_item("misc")
    doc.set_name(doc.item_key(new), "en", "Thing")
    doc.delete_item(new)
    en = json.loads(doc.strings_text("en"))
    assert en["item.socks"] == "Socks"  # trips that have socks still show the name
    assert doc.item_key(new) not in en
    assert '"socks"' not in doc.catalogue_text()


def test_moving_and_changing_category(doc):
    first, second = [i for i in doc.items if i.tab == "clothing"][:2]
    assert not doc.move_item(first, -1)
    assert doc.move_item(first, 1)
    assert [i for i in doc.items if i.tab == "clothing"][:2] == [second, first]
    doc.set_tab(first, "misc")
    assert [i for i in doc.items if i.tab == "misc"][-1] is first


def test_duplicating(doc):
    socks = doc.find("socks")
    copy = doc.duplicate_item(socks)
    assert copy.id == "socks_2" and not copy.saved
    assert doc.items.index(copy) == doc.items.index(socks) + 1
    assert doc.name(doc.item_key(copy), "hu") == doc.name("item.socks", "hu")
    copy.sources.append("beach")
    assert "beach" not in socks.sources


def test_filters(doc):
    found = [i.id for i in doc.filtered(Filters(query="zokni"))]  # Hungarian
    assert "socks" in found and all("socks" in i for i in found)
    assert [i.id for i in doc.filtered(Filters(query="hiking socks"))] == ["hiking_socks"]
    assert all(i.tab == "health" for i in doc.filtered(Filters(tab="health")))
    assert all("pets" in i.sources for i in doc.filtered(Filters(source="pets")))
    assert all(i.per_day is not None for i in doc.filtered(Filters(counted=True)))
    new = doc.new_item("misc")
    doc.set_name(doc.item_key(new), "en", "Thing")
    assert doc.filtered(Filters(missing_language="hu")) == [new]


def test_options(doc):
    assert doc.add_option("activities", "fishing") is None
    assert doc.add_option("transport", "fishing") is not None  # topics share names
    assert any("no icon" in e for e in doc.errors())
    doc.set_icon("fishing", "tent")
    doc.set_name("topic.fishing", "en", "Fishing")
    doc.set_name("topic.fishing", "hu", "Horgászat")
    doc.set_icon("beach", "not-there")
    assert any("not-there.svg" in e for e in doc.errors())
    doc.set_icon("beach", "tree-palm")
    assert doc.errors() == []
    assert doc.can_remove_option("activities", "beach")  # saved options stay
    assert doc.move_option("activities", "fishing", -1)
    doc.save()
    assert doc.can_remove_option("activities", "fishing")
    assert "pets" in doc.options["activities"][-2:]


def test_slug():
    assert slug("Sun hat") == "sun_hat"
    assert slug("Fürdőruha") == "furdoruha"
    assert slug("2 pens") == "x_2_pens"


@pytest.fixture
def editor(doc, monkeypatch):
    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)
    return Editor(page=None, doc=doc)


def _event(control, data=None):
    return type("E", (), {"control": control, "data": data})()


def test_editor_window(editor, doc):
    assert editor.count.value == f"{len(doc.items)} of {len(doc.items)}"
    editor.search.value = "zokni"
    editor._filters_changed()
    assert editor.count.value == f"{len(doc.filtered(Filters(query='zokni')))} of {len(doc.items)}"
    editor.select(doc.find("socks"))
    assert editor.id_field.read_only
    editor.kind = "weather"
    editor.build_options()
    assert len(editor.option_list.controls) == len(doc.options["weather"])


def test_editor_new_item_follows_its_name(editor, doc):
    editor.new_item()
    item = editor.selected
    name_field = editor.item_panel.controls[2].controls[0]
    name_field.value = "Sun hat"
    editor._name_handler("en")(_event(name_field))
    assert item.id == "sun_hat_2"  # sun_hat is taken
    editor.per_day.value = "0,5"
    editor.counted.value = True
    editor._counted_changed(_event(editor.counted))
    assert item.per_day == 0.5
    assert "4 for 7 days" in editor.preview.value
    assert "unsaved" in editor.status.value
    editor.delete_selected()
    assert doc.find("sun_hat_2") is None
