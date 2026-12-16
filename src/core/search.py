"""Finding catalogue items by what the user types, in their language."""

from __future__ import annotations

import unicodedata
from collections.abc import Callable, Iterable

from core.catalogue import Catalogue, CatalogueItem
from core.models import TripItem


def fold(text: str) -> str:
    """Lower case without accents, so "furdo" finds "Fürdőruha"."""
    text = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in text if not unicodedata.combining(c))


def search_catalogue(
    catalogue: Catalogue,
    name_of: Callable[[str], str],
    query: str,
    limit: int = 6,
) -> list[CatalogueItem]:
    """Items whose name contains every typed word. Names that start with the
    query come first, then names with a word that starts with it, then the
    rest; each in catalogue order."""
    words = fold(query).split()
    if not words:
        return []
    whole = " ".join(words)
    ranked = []
    for position, item in enumerate(catalogue.items):
        name = fold(name_of(item.id))
        if not all(w in name for w in words):
            continue
        if name.startswith(whole):
            rank = 0
        elif any(part.startswith(words[0]) for part in name.replace("-", " ").split()):
            rank = 1
        else:
            rank = 2
        ranked.append((rank, position, item))
    ranked.sort(key=lambda r: (r[0], r[1]))
    return [item for _, _, item in ranked[:limit]]


def search_items(items: Iterable[TripItem], name_of: Callable[[TripItem], str],
                 query: str) -> list[TripItem]:
    """A trip's items whose name or notes contain every typed word, in order."""
    words = fold(query).split()
    if not words:
        return []
    return [item for item in items
            if all(w in fold(f"{name_of(item)} {item.notes}") for w in words)]
