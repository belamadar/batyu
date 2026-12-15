"""Loading and validating the item catalogue (src/data/catalogue.json)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
CATALOGUE_FILE = DATA_DIR / "catalogue.json"
CATALOGUE_FORMAT = 1


class CatalogueError(ValueError):
    pass


@dataclass(frozen=True)
class QuantityRule:
    per_day: float
    max: int | None = None


@dataclass(frozen=True)
class CatalogueItem:
    id: str
    tab: str
    sources: tuple[str, ...]
    weather: tuple[str, ...] = ()
    clothing_sets: tuple[str, ...] = ()
    quantity: QuantityRule | None = None
    emoji: str | None = None


@dataclass(frozen=True)
class Catalogue:
    tabs: tuple[str, ...]
    activities: tuple[str, ...]
    transport: tuple[str, ...]
    weather: tuple[str, ...]
    clothing_sets: tuple[str, ...]
    luggage: tuple[str, ...]
    items: tuple[CatalogueItem, ...]
    icons: dict[str, str] = field(default_factory=dict)
    """Lucide icon name of each activity, transport, weather and clothing set."""

    @property
    def source_order(self) -> tuple[str, ...]:
        """Fixed order used to pick an item's group: activities, then transport."""
        return self.activities + self.transport

    @property
    def by_id(self) -> dict[str, CatalogueItem]:
        return {item.id: item for item in self.items}

    def position(self, item_id: str) -> int:
        """Index of an item in catalogue order."""
        for i, item in enumerate(self.items):
            if item.id == item_id:
                return i
        raise KeyError(item_id)


def _names(data: dict, key: str) -> tuple[str, ...]:
    values = data.get(key)
    if not isinstance(values, list) or not all(isinstance(v, str) and v for v in values):
        raise CatalogueError(f"'{key}' must be a list of non-empty strings")
    if len(set(values)) != len(values):
        raise CatalogueError(f"'{key}' contains duplicates")
    return tuple(values)


def _subset(item_id: str, field: str, values, allowed: tuple[str, ...]) -> tuple[str, ...]:
    if not isinstance(values, list):
        raise CatalogueError(f"{item_id}: '{field}' must be a list")
    unknown = [v for v in values if v not in allowed]
    if unknown:
        raise CatalogueError(f"{item_id}: unknown {field} {unknown}")
    return tuple(values)


def _quantity(item_id: str, raw) -> QuantityRule | None:
    if raw is None:
        return None
    if not isinstance(raw, dict) or set(raw) - {"per_day", "max"}:
        raise CatalogueError(f"{item_id}: 'quantity' must be null or {{per_day, max}}")
    per_day = raw.get("per_day")
    max_ = raw.get("max")
    if not isinstance(per_day, (int, float)) or isinstance(per_day, bool) or per_day <= 0:
        raise CatalogueError(f"{item_id}: 'per_day' must be a positive number")
    if max_ is not None and (not isinstance(max_, int) or isinstance(max_, bool) or max_ < 1):
        raise CatalogueError(f"{item_id}: 'max' must be null or a positive integer")
    return QuantityRule(float(per_day), max_)


def parse_catalogue(data: dict) -> Catalogue:
    if data.get("format") != CATALOGUE_FORMAT:
        raise CatalogueError(f"unsupported catalogue format {data.get('format')!r}")
    tabs = _names(data, "tabs")
    activities = _names(data, "activities")
    transport = _names(data, "transport")
    weather = _names(data, "weather")
    clothing_sets = _names(data, "clothing_sets")
    luggage = _names(data, "luggage")
    if set(activities) & set(transport):
        raise CatalogueError("activities and transport overlap")
    sources = activities + transport

    items: list[CatalogueItem] = []
    seen: set[str] = set()
    allowed_keys = {"id", "emoji", "tab", "sources", "weather", "clothing_sets", "quantity"}
    for raw in data.get("items", []):
        item_id = raw.get("id")
        if not isinstance(item_id, str) or not item_id:
            raise CatalogueError(f"item without id: {raw!r}")
        if item_id in seen:
            raise CatalogueError(f"duplicate item id {item_id}")
        seen.add(item_id)
        extra = set(raw) - allowed_keys
        if extra:
            raise CatalogueError(f"{item_id}: unknown keys {sorted(extra)}")
        if raw.get("tab") not in tabs:
            raise CatalogueError(f"{item_id}: unknown tab {raw.get('tab')!r}")
        item_sources = _subset(item_id, "sources", raw.get("sources"), sources)
        if not item_sources:
            raise CatalogueError(f"{item_id}: needs at least one source")
        emoji = raw.get("emoji")
        if emoji is not None and (not isinstance(emoji, str) or not emoji):
            raise CatalogueError(f"{item_id}: 'emoji' must be a non-empty string")
        items.append(
            CatalogueItem(
                id=item_id,
                tab=raw["tab"],
                sources=item_sources,
                weather=_subset(item_id, "weather", raw.get("weather", []), weather),
                clothing_sets=_subset(
                    item_id, "clothing_sets", raw.get("clothing_sets", []), clothing_sets
                ),
                quantity=_quantity(item_id, raw.get("quantity")),
                emoji=emoji,
            )
        )
    icons = data.get("icons")
    if not isinstance(icons, dict):
        raise CatalogueError("'icons' must be an object")
    options = sources + weather + clothing_sets
    for option in options:
        if not isinstance(icons.get(option), str) or not icons[option]:
            raise CatalogueError(f"no icon for option {option!r}")
    unknown = sorted(set(icons) - set(options))
    if unknown:
        raise CatalogueError(f"icons for unknown options {unknown}")
    return Catalogue(tabs, activities, transport, weather, clothing_sets, luggage, tuple(items),
                     dict(icons))


def load_catalogue(path: Path | str = CATALOGUE_FILE) -> Catalogue:
    with open(path, encoding="utf-8") as f:
        return parse_catalogue(json.load(f))
