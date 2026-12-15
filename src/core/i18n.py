"""Translations: one JSON file per language in src/data/i18n/<code>.json."""

from __future__ import annotations

import json
from pathlib import Path

from core.catalogue import DATA_DIR, Catalogue
from core.models import CUSTOM_TOPIC_PREFIX

I18N_DIR = DATA_DIR / "i18n"
FALLBACK = "en"


def available_languages(directory: Path = I18N_DIR) -> list[str]:
    return sorted(p.stem for p in directory.glob("*.json"))


def load_strings(code: str, directory: Path = I18N_DIR) -> dict[str, str]:
    path = directory / f"{code}.json"
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class Translator:
    """Looks a key up in the chosen language, then English, then returns the key."""

    def __init__(self, code: str, directory: Path = I18N_DIR):
        self.code = code
        self._strings = load_strings(code, directory)
        self._fallback = load_strings(FALLBACK, directory) if code != FALLBACK else {}

    def __call__(self, key: str) -> str:
        return self._strings.get(key) or self._fallback.get(key) or key

    def item(self, catalogue_id: str) -> str:
        return self(f"item.{catalogue_id}")

    def topic(self, source: str) -> str:
        if source.startswith(CUSTOM_TOPIC_PREFIX):
            return source[len(CUSTOM_TOPIC_PREFIX):]
        return self(f"topic.{source}")


def required_keys(catalogue: Catalogue) -> set[str]:
    """Keys every language needs for the catalogue."""
    keys = {f"item.{item.id}" for item in catalogue.items}
    keys |= {f"tab.{t}" for t in catalogue.tabs}
    keys |= {f"topic.{s}" for s in catalogue.source_order}
    keys |= {f"weather.{w}" for w in catalogue.weather}
    keys |= {f"clothing_set.{c}" for c in catalogue.clothing_sets}
    keys |= {f"luggage.{l}" for l in catalogue.luggage}
    return keys


def missing_keys(catalogue: Catalogue, directory: Path = I18N_DIR) -> dict[str, list[str]]:
    """Missing keys per language. English must also cover every catalogue key;
    other languages must cover every English key."""
    english = load_strings(FALLBACK, directory)
    report: dict[str, list[str]] = {}
    for code in available_languages(directory):
        strings = load_strings(code, directory)
        wanted = required_keys(catalogue) | set(english)
        missing = sorted(k for k in wanted if not strings.get(k))
        if missing:
            report[code] = missing
    return report
