import copy
import json

import pytest

from core.catalogue import CATALOGUE_FILE, CatalogueError, parse_catalogue
from core.i18n import Translator, available_languages, missing_keys


@pytest.fixture
def raw():
    with open(CATALOGUE_FILE, encoding="utf-8") as f:
        return json.load(f)


def test_catalogue_loads(catalogue):
    assert len(catalogue.items) >= 60
    assert catalogue.source_order[0] == "essentials"


def test_every_tab_has_items(catalogue):
    assert {i.tab for i in catalogue.items} == set(catalogue.tabs)


@pytest.mark.parametrize(
    "change, message",
    [
        (lambda d: d["items"].append(copy.deepcopy(d["items"][0])), "duplicate"),
        (lambda d: d["items"][0].update(tab="nope"), "unknown tab"),
        (lambda d: d["items"][0].update(sources=["nope"]), "unknown sources"),
        (lambda d: d["items"][0].update(sources=[]), "at least one source"),
        (lambda d: d["items"][0].update(weather=["snowy"]), "unknown weather"),
        (lambda d: d["items"][0].update(quantity={"per_day": 0}), "per_day"),
        (lambda d: d["items"][0].update(quantity={"per_day": 1, "max": 0}), "max"),
        (lambda d: d["items"][0].update(name="Socks"), "unknown keys"),
        (lambda d: d.update(format=99), "format"),
        (lambda d: d["icons"].pop("plane"), "no icon"),
        (lambda d: d["icons"].update(nope="x"), "unknown options"),
    ],
)
def test_invalid_catalogue_is_rejected(raw, change, message):
    change(raw)
    with pytest.raises(CatalogueError, match=message):
        parse_catalogue(raw)


def test_english_and_hungarian_exist():
    assert {"en", "hu"} <= set(available_languages())


def test_no_missing_translations(catalogue):
    report = missing_keys(catalogue)
    assert report == {}, "missing translation keys:\n" + "\n".join(
        f"  {code}: {', '.join(keys)}" for code, keys in report.items()
    )


def test_missing_key_falls_back_to_english(tmp_path):
    (tmp_path / "en.json").write_text('{"item.socks": "Socks", "tab.food": "Food"}')
    (tmp_path / "xx.json").write_text('{"item.socks": "Zokni"}')
    t = Translator("xx", tmp_path)
    assert t.item("socks") == "Zokni"
    assert t("tab.food") == "Food"
    assert t("tab.nothing") == "tab.nothing"


def test_custom_topic_shown_as_typed():
    assert Translator("hu").topic("custom:Horgászat") == "Horgászat"
    assert Translator("hu").topic("beach") == "Strand"
