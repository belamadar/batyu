"""A trip's list as plain text, for the summary screen and sharing."""

from __future__ import annotations

from collections.abc import Iterable

from core.catalogue import Catalogue
from core.i18n import Translator
from core.listing import ListFilter, arrange, progress
from core.models import DEFAULT_LUGGAGE, State, Trip, TripItem

PACKED_MARK = "☑"
TO_PACK_MARK = "☐"


def _ordered(items: Iterable[TripItem], catalogue: Catalogue) -> list[TripItem]:
    """The trip screen's order: tabs, topic groups, then position."""
    return [i for tab in arrange(items, catalogue, ListFilter())
            for group in tab.groups for i in group.items]


def item_line(item: TripItem, t: Translator, show_luggage: bool = True) -> str:
    name = item.name or t.item(item.catalogue_id)
    line = f"{PACKED_MARK if item.state == State.PACKED else TO_PACK_MARK} {name}"
    if item.quantity and item.quantity > 1:
        line += f" ×{item.quantity}"
    details = []
    if show_luggage and item.luggage != DEFAULT_LUGGAGE:
        details.append(t(f"luggage.{item.luggage}"))
    if item.notes:
        details.append(item.notes.splitlines()[0])
    return f"{line} ({', '.join(details)})" if details else line


def summary_text(
    trip: Trip,
    items: Iterable[TripItem],
    catalogue: Catalogue,
    t: Translator,
    *,
    by_luggage: bool = False,
    only_to_pack: bool = False,
) -> str:
    """The items on the list, by category or by luggage. Suggestions are left out."""
    items = list(items)
    packed, added = progress(items)
    lines = [
        trip.name,
        f"{t.date_range(trip.start_date, trip.end_date)} · {t.count('ui.days', trip.days)}",
        t.format("ui.progress", packed=packed, added=added),
    ]
    wanted = {State.TO_PACK} if only_to_pack else {State.TO_PACK, State.PACKED}
    listed = _ordered((i for i in items if i.state in wanted), catalogue)
    if by_luggage:
        keys = list(catalogue.luggage) + sorted({i.luggage for i in listed} - set(catalogue.luggage))
        groups = [(t(f"luggage.{k}"), [i for i in listed if i.luggage == k]) for k in keys]
    else:
        tabs = list(dict.fromkeys(i.tab for i in listed))
        groups = [(t(f"tab.{k}"), [i for i in listed if i.tab == k]) for k in tabs]
    groups = [(label, group) for label, group in groups if group]
    if not groups:
        lines += ["", t("ui.summary_empty")]
    for label, group in groups:
        lines += ["", f"{label}:"]
        lines += [item_line(i, t, show_luggage=not by_luggage) for i in group]
    return "\n".join(lines) + "\n"
