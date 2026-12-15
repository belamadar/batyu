from datetime import date

from core.i18n import Translator, pick_language


def test_dates_in_english_and_hungarian():
    en, hu = Translator("en"), Translator("hu")
    assert en.date(date(2027, 7, 1)) == "1 Jul 2027"
    assert hu.date(date(2027, 7, 1)) == "2027. júl. 1."
    assert en.date_range(date(2027, 7, 1), date(2027, 7, 10)) == "1 Jul – 10 Jul 2027"
    assert hu.date_range(date(2027, 7, 1), date(2027, 7, 10)) == "júl. 1. – 2027. júl. 10."
    assert en.date_range(date(2027, 12, 30), date(2028, 1, 2)) == "30 Dec 2027 – 2 Jan 2028"
    assert en.date_range(date(2027, 7, 1), date(2027, 7, 1)) == "1 Jul 2027"


def test_counts_and_placeholders():
    en = Translator("en")
    assert en.count("ui.days", 1) == "1 day"
    assert en.count("ui.days", 10) == "10 days"
    assert Translator("hu").count("ui.days", 10) == "10 nap"
    assert en.format("ui.progress", packed=3, added=7) == "3 of 7 packed"


def test_pick_language():
    available = ["en", "hu"]
    assert pick_language(["hu-HU", "en"], available) == "hu"
    assert pick_language(["de", "hu_HU"], available) == "hu"
    assert pick_language(["de"], available) == "en"
    assert pick_language([], available) == "en"
