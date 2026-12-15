"""The catalogue and its translations as one editable document, for the
catalogue editor. No Flet imports, so it is unit-tested.

It reads src/data/catalogue.json and every src/data/i18n/<code>.json, keeps
the changes in memory and writes them back in the files' own layout: one
item per line in the catalogue, and the translations grouped as the app's
catalogue is (tabs, topics, weather, ..., then items by category), followed
by the app's other strings in their original order.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field, replace
from pathlib import Path

from core.catalogue import (
    CATALOGUE_FILE, CATALOGUE_FORMAT, CatalogueError, QuantityRule, parse_catalogue,
)
from core.i18n import FALLBACK, I18N_DIR, available_languages, load_strings
from core.rules import item_quantity

LUCIDE_DIR = Path(__file__).resolve().parents[2] / "src" / "assets" / "icons" / "lucide"


@dataclass(frozen=True)
class OptionKind:
    key: str  # list in catalogue.json
    prefix: str  # translation key prefix
    has_icon: bool


OPTION_KINDS = (
    OptionKind("tabs", "tab", False),
    OptionKind("activities", "topic", True),
    OptionKind("transport", "topic", True),
    OptionKind("weather", "weather", True),
    OptionKind("clothing_sets", "clothing_set", True),
    OptionKind("luggage", "luggage", False),
)
KINDS = {kind.key: kind for kind in OPTION_KINDS}

ID_PATTERN = re.compile(r"[a-z][a-z0-9_]*")


@dataclass
class Item:
    id: str
    tab: str
    sources: list[str]
    weather: list[str] = field(default_factory=list)
    clothing_sets: list[str] = field(default_factory=list)
    per_day: float | None = None
    max: int | None = None
    emoji: str | None = None
    saved: bool = False
    """It was in the file when the editor opened, so trips may refer to its id."""

    def to_json(self) -> dict:
        data: dict = {"id": self.id}
        if self.emoji:
            data["emoji"] = self.emoji
        data.update(
            tab=self.tab, sources=self.sources, weather=self.weather,
            clothing_sets=self.clothing_sets,
            quantity=None if self.per_day is None
            else {"per_day": float(self.per_day), "max": self.max},
        )
        return data


def slug(text: str) -> str:
    """An id made from a name: "Sun hat" -> "sun_hat", "Fürdőruha" -> "furdoruha"."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    if text and not text[0].isalpha():
        text = "x_" + text
    return text


def _dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False)


@dataclass(frozen=True)
class Filters:
    query: str = ""
    tab: str | None = None
    source: str | None = None
    weather: str | None = None
    clothing_set: str | None = None
    missing_language: str | None = None
    """Only items without a name in this language."""
    counted: bool | None = None
    """Only items with (True) or without (False) a quantity rule."""


class Document:
    def __init__(self, catalogue_path: Path = CATALOGUE_FILE, i18n_dir: Path = I18N_DIR,
                 icon_dir: Path = LUCIDE_DIR):
        self.catalogue_path = Path(catalogue_path)
        self.i18n_dir = Path(i18n_dir)
        self.icon_dir = Path(icon_dir)
        self.load()

    # Loading and saving

    def load(self) -> None:
        with open(self.catalogue_path, encoding="utf-8") as f:
            data = json.load(f)
        parse_catalogue(data)  # refuse to open a broken file
        self.options: dict[str, list[str]] = {k: list(data[k]) for k in KINDS}
        self.icons: dict[str, str] = dict(data["icons"])
        self.items: list[Item] = []
        for raw in data["items"]:
            quantity = raw.get("quantity")
            self.items.append(Item(
                id=raw["id"], tab=raw["tab"], sources=list(raw["sources"]),
                weather=list(raw.get("weather", [])),
                clothing_sets=list(raw.get("clothing_sets", [])),
                per_day=quantity["per_day"] if quantity else None,
                max=quantity.get("max") if quantity else None,
                emoji=raw.get("emoji"), saved=True,
            ))
        codes = available_languages(self.i18n_dir)
        self.languages = [FALLBACK] + [c for c in codes if c != FALLBACK]
        self.strings = {code: load_strings(code, self.i18n_dir) for code in self.languages}
        self.saved_options = {k: set(v) for k, v in self.options.items()}
        self.dirty = False

    def catalogue_data(self) -> dict:
        data: dict = {"format": CATALOGUE_FORMAT}
        data.update({k: list(v) for k, v in self.options.items()})
        data["icons"] = {o: self.icons.get(o, "") for o in self.icon_options()}
        data["items"] = [item.to_json() for item in self.items]
        return data

    def catalogue_text(self) -> str:
        data = self.catalogue_data()
        lines = ["{", f'  "format": {data["format"]},']
        lines += [f'  "{k}": {_dumps(data[k])},' for k in KINDS]
        icons = [f"    {_dumps(o)}: {_dumps(i)}" for o, i in data["icons"].items()]
        lines += ['  "icons": {', ",\n".join(icons), "  },", '  "items": [']
        rows = []
        for n, item in enumerate(data["items"]):  # a blank line between categories
            if n and item["tab"] != data["items"][n - 1]["tab"]:
                rows.append("")
            rows.append(f"    {_dumps(item)}")
        lines.append(",\n".join(rows).replace(",\n,\n", ",\n\n"))
        lines += ["  ]", "}"]
        return "\n".join(lines) + "\n"

    def strings_text(self, code: str) -> str:
        strings = self.strings[code]
        groups: list[list[str]] = []
        for prefix in dict.fromkeys(kind.prefix for kind in OPTION_KINDS):
            groups.append([f"{prefix}.{o}" for k in OPTION_KINDS if k.prefix == prefix
                           for o in self.options[k.key]])
        for tab in self.options["tabs"]:
            groups.append([f"item.{i.id}" for i in self.items if i.tab == tab])
        catalogue_keys = {key for group in groups for key in group}
        option_prefixes = {f"{kind.prefix}." for kind in OPTION_KINDS}
        # Names of deleted items stay, so trips that have them still show them.
        groups.append([k for k in strings if k.startswith("item.") and k not in catalogue_keys])
        rest = [k for k in strings if k not in catalogue_keys and not k.startswith("item.")
                and not any(k.startswith(p) for p in option_prefixes)]
        previous = None
        for key in rest:  # the app's own strings: a new group where the prefix changes
            prefix = key.split(".")[0]
            if prefix != previous:
                groups.append([])
            groups[-1].append(key)
            previous = prefix
        blocks = []
        for group in groups:
            lines = [f"  {_dumps(k)}: {_dumps(strings[k])}" for k in group if strings.get(k)]
            if lines:
                blocks.append(",\n".join(lines))
        return "{\n" + ",\n\n".join(blocks) + "\n}\n"

    def save(self) -> None:
        """Write every file. Raises CatalogueError if the catalogue is invalid."""
        errors = self.errors()
        if errors:
            raise CatalogueError("\n".join(errors))
        self.catalogue_path.write_text(self.catalogue_text(), encoding="utf-8")
        for code in self.languages:
            (self.i18n_dir / f"{code}.json").write_text(self.strings_text(code), encoding="utf-8")
        for item in self.items:
            item.saved = True
        self.saved_options = {k: set(v) for k, v in self.options.items()}
        self.dirty = False

    def errors(self) -> list[str]:
        """Problems that would break the app. Saving is refused until they are fixed."""
        errors = []
        try:
            parse_catalogue(self.catalogue_data())
        except CatalogueError as e:
            errors.append(str(e))
        for item in self.items:
            if not ID_PATTERN.fullmatch(item.id):
                errors.append(f"{item.id or '(empty)'}: the id may only have a–z, 0–9 and _")
            if not self.name(self.item_key(item), FALLBACK):
                errors.append(f"{item.id}: no English name")
        for kind in OPTION_KINDS:
            for option in self.options[kind.key]:
                if not self.name(f"{kind.prefix}.{option}", FALLBACK):
                    errors.append(f"{kind.prefix} {option}: no English name")
        for option in self.icon_options():
            icon = self.icons.get(option)
            if icon and not (self.icon_dir / f"{icon}.svg").is_file():
                errors.append(f"{option}: icon {icon}.svg is not in {self.icon_dir.name}/")
        return errors

    def missing_names(self) -> dict[str, int]:
        """Catalogue names missing per language (the tests require them all)."""
        keys = [self.item_key(i) for i in self.items] + [
            f"{k.prefix}.{o}" for k in OPTION_KINDS for o in self.options[k.key]]
        return {code: n for code in self.languages
                if (n := sum(not self.name(k, code) for k in keys))}

    # Names

    @staticmethod
    def item_key(item: Item) -> str:
        return f"item.{item.id}"

    def name(self, key: str, code: str) -> str:
        return self.strings[code].get(key, "")

    def set_name(self, key: str, code: str, value: str) -> None:
        value = value.strip()
        if value:
            self.strings[code][key] = value
        else:
            self.strings[code].pop(key, None)
        self.dirty = True

    def option_name(self, kind: str, option: str, code: str = FALLBACK) -> str:
        return self.name(f"{KINDS[kind].prefix}.{option}", code) or option

    def source_kind(self, option: str) -> str:
        return "activities" if option in self.options["activities"] else "transport"

    def icon_options(self) -> list[str]:
        return [o for k in OPTION_KINDS if k.has_icon for o in self.options[k.key]]

    def available_icons(self) -> list[str]:
        return sorted(p.stem for p in self.icon_dir.glob("*.svg"))

    # Items

    def find(self, item_id: str) -> Item | None:
        return next((i for i in self.items if i.id == item_id), None)

    def _unique_id(self, base: str) -> str:
        base = base or "new_item"
        taken = {i.id for i in self.items}
        candidate, n = base, 2
        while candidate in taken:
            candidate, n = f"{base}_{n}", n + 1
        return candidate

    def _insert_in_tab(self, item: Item, after: Item | None = None) -> None:
        if after is not None:
            index = self.items.index(after) + 1
        else:
            last = [n for n, i in enumerate(self.items) if i.tab == item.tab]
            index = last[-1] + 1 if last else len(self.items)
        self.items.insert(index, item)
        self.dirty = True

    def new_item(self, tab: str, sources: list[str] | None = None) -> Item:
        item = Item(id=self._unique_id("new_item"), tab=tab,
                    sources=list(sources or [self.options["activities"][0]]))
        self._insert_in_tab(item)
        return item

    def duplicate_item(self, item: Item) -> Item:
        copy = replace(item, id=self._unique_id(item.id), sources=list(item.sources),
                       weather=list(item.weather), clothing_sets=list(item.clothing_sets),
                       saved=False)
        for code in self.languages:
            if name := self.name(self.item_key(item), code):
                self.strings[code][self.item_key(copy)] = name
        self._insert_in_tab(copy, after=item)
        return copy

    def delete_item(self, item: Item) -> None:
        self.items.remove(item)
        if not item.saved:  # nobody can have it, so its names can go too
            for code in self.languages:
                self.strings[code].pop(self.item_key(item), None)
        self.dirty = True

    def rename_item(self, item: Item, new_id: str) -> str | None:
        """Change a new item's id. Returns why it can't, or None."""
        if item.saved:
            return "Saved items keep their id: trips refer to items by it."
        if not ID_PATTERN.fullmatch(new_id):
            return "Use a–z, 0–9 and _, starting with a letter."
        if new_id != item.id and self.find(new_id):
            return f"{new_id} is already taken."
        for code in self.languages:
            name = self.strings[code].pop(self.item_key(item), None)
            if name:
                self.strings[code][f"item.{new_id}"] = name
        item.id = new_id
        self.dirty = True
        return None

    def set_tab(self, item: Item, tab: str) -> None:
        if tab != item.tab:
            self.items.remove(item)
            item.tab = tab
            self._insert_in_tab(item)

    def move_item(self, item: Item, step: int) -> bool:
        """Swap with the previous (-1) or next (+1) item of the same category."""
        same = [i for i in self.items if i.tab == item.tab]
        n = same.index(item) + step
        if not 0 <= n < len(same):
            return False
        a, b = self.items.index(item), self.items.index(same[n])
        self.items[a], self.items[b] = self.items[b], self.items[a]
        self.dirty = True
        return True

    def toggle(self, item: Item, field_name: str, option: str) -> None:
        """Add or remove an option from sources, weather or clothing_sets, in
        the catalogue's order."""
        values = set(getattr(item, field_name))
        values ^= {option}
        order = {"sources": self.options["activities"] + self.options["transport"],
                 "weather": self.options["weather"],
                 "clothing_sets": self.options["clothing_sets"]}[field_name]
        setattr(item, field_name, [o for o in order if o in values])
        self.dirty = True

    def set_fields(self, item: Item, **fields) -> None:
        for key, value in fields.items():
            setattr(item, key, value)
        self.dirty = True

    @staticmethod
    def quantities(item: Item, days=(3, 7, 14)) -> list[tuple[int, int]]:
        """How many a trip of each length suggests, without laundry."""
        if item.per_day is None or item.per_day <= 0:
            return []
        rule = QuantityRule(float(item.per_day), item.max)
        return [(d, item_quantity(rule, d, None)) for d in days]

    def matches(self, item: Item, f: Filters) -> bool:
        if f.tab and item.tab != f.tab:
            return False
        if f.source and f.source not in item.sources:
            return False
        if f.weather and f.weather not in item.weather:
            return False
        if f.clothing_set and f.clothing_set not in item.clothing_sets:
            return False
        if f.missing_language and self.name(self.item_key(item), f.missing_language):
            return False
        if f.counted is not None and (item.per_day is not None) != f.counted:
            return False
        query = f.query.strip().casefold()
        if query:
            names = [self.name(self.item_key(item), code) for code in self.languages]
            haystack = " ".join([item.id, item.emoji or "", *names]).casefold()
            if not all(word in haystack for word in query.split()):
                return False
        return True

    def filtered(self, f: Filters) -> list[Item]:
        return [item for item in self.items if self.matches(item, f)]

    # Options: categories, topics, weather, "also include" sets and luggage

    def usage(self, kind: str, option: str) -> int:
        field_name = {"tabs": "tab", "activities": "sources", "transport": "sources",
                      "weather": "weather", "clothing_sets": "clothing_sets"}.get(kind)
        if field_name is None:
            return 0
        if field_name == "tab":
            return sum(i.tab == option for i in self.items)
        return sum(option in getattr(i, field_name) for i in self.items)

    def add_option(self, kind: str, option: str) -> str | None:
        """Add a category, topic, ... Returns why it can't, or None."""
        if not ID_PATTERN.fullmatch(option):
            return "Use a–z, 0–9 and _, starting with a letter."
        same_keys = [k.key for k in OPTION_KINDS if k.prefix == KINDS[kind].prefix]
        if any(option in self.options[k] for k in same_keys):
            return f"{option} already exists."
        self.options[kind].append(option)
        if KINDS[kind].has_icon:
            self.icons[option] = ""
        self.dirty = True
        return None

    def can_remove_option(self, kind: str, option: str) -> str | None:
        """Why an option can't be removed, or None."""
        if option in self.saved_options[kind]:
            return "Saved options stay, because trips may use them."
        if self.usage(kind, option):
            return "Items still use it."
        return None

    def remove_option(self, kind: str, option: str) -> None:
        if reason := self.can_remove_option(kind, option):
            raise ValueError(reason)
        self.options[kind].remove(option)
        self.icons.pop(option, None)
        for code in self.languages:
            self.strings[code].pop(f"{KINDS[kind].prefix}.{option}", None)
        self.dirty = True

    def move_option(self, kind: str, option: str, step: int) -> bool:
        values = self.options[kind]
        a = values.index(option)
        b = a + step
        if not 0 <= b < len(values):
            return False
        values[a], values[b] = values[b], values[a]
        self.dirty = True
        return True

    def set_icon(self, option: str, icon: str) -> None:
        self.icons[option] = icon
        self.dirty = True
