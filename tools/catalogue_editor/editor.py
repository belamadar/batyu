"""The catalogue editor's window: an item list with search and filters, a form
for the selected item, and a page for categories, topics, weather, "also
include" sets and luggage."""

from __future__ import annotations

import flet as ft

from catalogue_editor.document import KINDS, OPTION_KINDS, Document, Filters, Item, slug
from core.catalogue import CatalogueError

LANGUAGE_NAMES = {"en": "English", "hu": "Hungarian"}
KIND_LABELS = {
    "tabs": "Categories",
    "activities": "Activities",
    "transport": "Transport",
    "weather": "Weather",
    "clothing_sets": "Also include",
    "luggage": "Luggage",
}
ICON_DIR_HINT = (
    "Icons are the SVGs in src/assets/icons/lucide/. To use another one, download it "
    "from Lucide 1.92.0 (lucide.dev) into that folder and restart the editor."
)
ANY = ""


def language_name(code: str) -> str:
    return LANGUAGE_NAMES.get(code, code)


def _number(text: str) -> float | None:
    try:
        return float(text.strip().replace(",", "."))
    except ValueError:
        return None


class Editor:
    def __init__(self, page: ft.Page | None, doc: Document):
        self.page = page
        self.doc = doc
        self.filters = Filters()
        self.selected: Item | None = None
        self.auto_id: set[int] = set()
        """New items whose id still follows their English name (by id(item))."""
        self.tiles: dict[int, ft.ListTile] = {}
        self.kind = "activities"

        self.status = ft.Text(expand=True)
        self.discard_button = ft.OutlinedButton("Discard changes", icon=ft.Icons.UNDO,
                                                on_click=self.confirm_discard)
        self.save_button = ft.FilledButton("Save", icon=ft.Icons.SAVE, on_click=self.save)
        self.top_bar = ft.Container(
            ft.Row([ft.Text("Batyu catalogue", size=20, weight=ft.FontWeight.BOLD),
                    self.status, self.discard_button, self.save_button], spacing=16),
            padding=ft.Padding.symmetric(horizontal=16, vertical=10),
        )

        self.search = ft.TextField(
            hint_text="Search names, ids and emoji", prefix_icon=ft.Icons.SEARCH,
            dense=True, width=496, on_change=self._filters_changed,
        )
        self.filter_tab = self._filter_dropdown("Category", self._tab_options())
        self.filter_source = self._filter_dropdown("Topic", self._source_options())
        self.filter_weather = self._filter_dropdown("Weather", self._weather_options())
        self.filter_set = self._filter_dropdown("Also include", self._set_options())
        self.filter_show = self._filter_dropdown("Show", self._show_options())
        self.count = ft.Text(expand=True)
        self.item_list = ft.ListView(expand=True, spacing=2)
        self.item_panel = ft.Column(scroll=ft.ScrollMode.AUTO, expand=True, spacing=16)
        items_page = ft.Row(
            [
                ft.Container(
                    ft.Column([
                        self.search,
                        ft.Row([self.filter_tab, self.filter_source, self.filter_weather,
                                self.filter_set, self.filter_show],
                               wrap=True, spacing=8, run_spacing=8),
                        ft.Row([self.count,
                                ft.FilledTonalButton("New item", icon=ft.Icons.ADD,
                                                     on_click=self.new_item)]),
                        self.item_list,
                    ], spacing=10),
                    width=520, padding=ft.Padding.only(left=16, right=8, bottom=8),
                ),
                ft.VerticalDivider(width=1),
                ft.Container(self.item_panel, expand=True,
                             padding=ft.Padding.only(left=16, right=16, bottom=16)),
            ],
            expand=True, vertical_alignment=ft.CrossAxisAlignment.START, spacing=0,
        )

        self.kind_buttons = ft.Row(spacing=8, wrap=True)
        self.option_list = ft.Column(spacing=8, scroll=ft.ScrollMode.AUTO, expand=True)
        self.new_option = ft.TextField(label="New id (a–z, 0–9, _)", dense=True, width=260,
                                       on_submit=self.add_option)
        options_page = ft.Container(
            ft.Column([
                self.kind_buttons,
                ft.Text(ICON_DIR_HINT, size=12, color=ft.Colors.ON_SURFACE_VARIANT),
                self.option_list,
                ft.Row([self.new_option,
                        ft.FilledTonalButton("Add", icon=ft.Icons.ADD, on_click=self.add_option)]),
            ], spacing=12, expand=True),
            padding=ft.Padding.only(left=16, right=16, bottom=16), expand=True,
        )

        self.pages = [items_page, options_page]
        self.body = ft.Container(items_page, expand=True)
        self.rail = ft.NavigationRail(
            selected_index=0,
            label_type=ft.NavigationRailLabelType.ALL,
            destinations=[
                ft.NavigationRailDestination(icon=ft.Icons.LIST, label="Items"),
                ft.NavigationRailDestination(icon=ft.Icons.TUNE, label="Options"),
            ],
            on_change=self._page_changed,
        )
        self.root = ft.Column([
            self.top_bar,
            ft.Divider(height=1),
            ft.Row([self.rail, ft.VerticalDivider(width=1), self.body], expand=True, spacing=0),
        ], expand=True, spacing=0)
        self.refresh_all()

    # Helpers

    def _filter_dropdown(self, label: str, options: list[tuple[str, str]]) -> ft.Dropdown:
        return ft.Dropdown(
            label=label, value=ANY, dense=True, width=160,
            options=[ft.DropdownOption(key=k, text=t) for k, t in options],
            on_select=self._filters_changed,
        )

    def _tab_options(self):
        return [(ANY, "Any")] + [(t, self.doc.option_name("tabs", t))
                                 for t in self.doc.options["tabs"]]

    def _source_options(self):
        sources = self.doc.options["activities"] + self.doc.options["transport"]
        return [(ANY, "Any")] + [(s, self.doc.option_name(self.doc.source_kind(s), s))
                                 for s in sources]

    def _weather_options(self):
        return [(ANY, "Any")] + [(w, self.doc.option_name("weather", w))
                                 for w in self.doc.options["weather"]]

    def _set_options(self):
        return [(ANY, "Any")] + [(c, self.doc.option_name("clothing_sets", c))
                                 for c in self.doc.options["clothing_sets"]]

    def _show_options(self):
        return [(ANY, "All items"), ("counted", "Counted by trip length"),
                ("uncounted", "Not counted")] + [
            (f"missing:{code}", f"No {language_name(code)} name") for code in self.doc.languages]

    def _dialog(self, dialog: ft.AlertDialog) -> None:
        if self.page:
            self.page.show_dialog(dialog)

    def _close_dialog(self) -> None:
        if self.page:
            self.page.pop_dialog()

    def _snack(self, text: str) -> None:
        if self.page:
            self.page.show_dialog(ft.SnackBar(ft.Text(text), duration=6000))

    def refresh_all(self) -> None:
        for dropdown, options in [(self.filter_tab, self._tab_options()),
                                  (self.filter_source, self._source_options()),
                                  (self.filter_weather, self._weather_options()),
                                  (self.filter_set, self._set_options()),
                                  (self.filter_show, self._show_options())]:
            dropdown.options = [ft.DropdownOption(key=k, text=t) for k, t in options]
            if dropdown.value not in {k for k, _ in options}:
                dropdown.value = ANY
        if self.selected not in self.doc.items:
            self.selected = None
        self.build_list()
        self.build_item_panel()
        self.build_options()
        self.update_status()

    def update_status(self) -> None:
        doc = self.doc
        parts = [f"{len(doc.items)} items"]
        missing = doc.missing_names()
        parts += [f"{n} {language_name(code)} name{'s' if n > 1 else ''} missing"
                  for code, n in missing.items()]
        errors = doc.errors()
        if errors:
            parts.append(f"{len(errors)} problem{'s' if len(errors) > 1 else ''} to fix "
                         "before saving")
        parts.append("unsaved changes" if doc.dirty else "saved")
        self.status.value = " · ".join(parts)
        self.status.color = ft.Colors.ERROR if errors else ft.Colors.ON_SURFACE_VARIANT
        self.save_button.disabled = not doc.dirty
        self.discard_button.disabled = not doc.dirty

    def changed(self) -> None:
        if self.selected:
            self.refresh_tile(self.selected)
        self.update_status()

    def _page_changed(self, e) -> None:
        self.body.content = self.pages[int(e.data if e.data is not None else e.control.selected_index)]
        if self.body.content is self.pages[0]:
            self.refresh_all()

    # Item list

    def _filters_changed(self, e=None) -> None:
        show = self.filter_show.value or ANY
        self.filters = Filters(
            query=self.search.value or "",
            tab=self.filter_tab.value or None,
            source=self.filter_source.value or None,
            weather=self.filter_weather.value or None,
            clothing_set=self.filter_set.value or None,
            missing_language=show.removeprefix("missing:") if show.startswith("missing:") else None,
            counted={"counted": True, "uncounted": False}.get(show),
        )
        self.build_list()

    def build_list(self) -> None:
        items = self.doc.filtered(self.filters)
        self.count.value = f"{len(items)} of {len(self.doc.items)}"
        self.tiles = {}
        controls = []
        previous_tab = None
        for item in items:
            if item.tab != previous_tab:
                controls.append(ft.Container(
                    ft.Text(self.doc.option_name("tabs", item.tab), weight=ft.FontWeight.BOLD,
                            color=ft.Colors.PRIMARY),
                    padding=ft.Padding.only(left=8, top=10, bottom=2),
                ))
                previous_tab = item.tab
            tile = ft.ListTile(on_click=self._select_handler(item), dense=True,
                               shape=ft.RoundedRectangleBorder(radius=8))
            self.tiles[id(item)] = tile
            self.refresh_tile(item)
            controls.append(tile)
        self.item_list.controls = controls

    def _select_handler(self, item: Item):
        def select():
            self.select(item)
        return select

    def refresh_tile(self, item: Item) -> None:
        tile = self.tiles.get(id(item))
        if tile is None:
            return
        doc = self.doc
        key = doc.item_key(item)
        names = [doc.name(key, code) for code in doc.languages]
        topics = ", ".join(doc.option_name(doc.source_kind(s), s) for s in item.sources)
        tile.leading = ft.Text(item.emoji or "", size=22, width=32,
                               text_align=ft.TextAlign.CENTER)
        tile.title = ft.Text(names[0] or f"({item.id})", size=15)
        tile.subtitle = ft.Text(" · ".join([n or "—" for n in names[1:]] + [topics]),
                                max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)
        tile.trailing = (ft.Icon(ft.Icons.WARNING_AMBER, color=ft.Colors.ERROR,
                                 tooltip="Missing names")
                         if not all(names) else None)
        tile.selected = item is self.selected

    def select(self, item: Item | None) -> None:
        previous, self.selected = self.selected, item
        if previous is not None:
            self.refresh_tile(previous)
        if item is not None:
            self.refresh_tile(item)
        self.build_item_panel()

    def new_item(self, e=None) -> None:
        tab = self.filters.tab or (self.selected.tab if self.selected
                                   else self.doc.options["tabs"][0])
        sources = [self.filters.source] if self.filters.source else None
        item = self.doc.new_item(tab, sources)
        self.auto_id.add(id(item))
        self._show_item(item)

    def _show_item(self, item: Item) -> None:
        """Select an item, clearing filters that would hide it."""
        if not self.doc.matches(item, self.filters):
            self.search.value = ""
            for dropdown in (self.filter_tab, self.filter_source, self.filter_weather,
                             self.filter_set, self.filter_show):
                dropdown.value = ANY
            self._filters_changed()
        self.selected = item
        self.build_list()
        self.build_item_panel()
        self.update_status()

    # Item form

    def build_item_panel(self) -> None:
        item = self.selected
        if item is None:
            self.item_panel.controls = [ft.Container(
                ft.Text("Choose an item on the left, or add a new one.",
                        color=ft.Colors.ON_SURFACE_VARIANT),
                padding=ft.Padding.only(top=24),
            )]
            return
        doc = self.doc
        self.heading = ft.Text(size=24, weight=ft.FontWeight.BOLD, expand=True)
        self._update_heading()
        header = ft.Row([
            self.heading,
            ft.IconButton(ft.Icons.ARROW_UPWARD, tooltip="Move up in its category",
                          on_click=lambda: self.move(-1)),
            ft.IconButton(ft.Icons.ARROW_DOWNWARD, tooltip="Move down in its category",
                          on_click=lambda: self.move(1)),
            ft.IconButton(ft.Icons.CONTENT_COPY, tooltip="Duplicate", on_click=self.duplicate),
            ft.IconButton(ft.Icons.DELETE_OUTLINE, tooltip="Delete", on_click=self.confirm_delete),
        ])

        self.id_field = ft.TextField(
            label="Id", value=item.id, read_only=item.saved, width=300, dense=True,
            helper=("Fixed: trips refer to the item by it." if item.saved
                         else "Follows the English name until you change it."),
            on_change=self._id_changed,
        )
        emoji = ft.TextField(label="Emoji", value=item.emoji or "", width=110, dense=True,
                             text_size=20, on_change=self._emoji_changed,
                             tooltip="Emoji picker: Windows key + .  (Windows), "
                                     "Ctrl + Cmd + Space (Mac)")
        names = [
            ft.TextField(label=f"{language_name(code)} name",
                         value=doc.name(doc.item_key(item), code),
                         on_change=self._name_handler(code), expand=True, dense=True)
            for code in doc.languages
        ]
        category = ft.Dropdown(
            label="Category", value=item.tab, dense=True, width=220,
            options=[ft.DropdownOption(key=t, text=doc.option_name("tabs", t))
                     for t in doc.options["tabs"]],
            on_select=self._tab_changed,
        )
        self.sources_error = ft.Text("Choose at least one topic.", color=ft.Colors.ERROR,
                                     visible=not item.sources)

        self.per_day = ft.TextField(
            label="Per day", value="" if item.per_day is None else f"{item.per_day:g}",
            width=230, dense=True, on_change=self._quantity_changed,
            helper="0.5 = one for every 2 days",
        )
        self.max = ft.TextField(
            label="At most", value="" if item.max is None else str(item.max),
            width=130, dense=True, hint_text="no limit", on_change=self._quantity_changed,
        )
        self.counted = ft.Switch(label="The number depends on the trip's length",
                                 value=item.per_day is not None, on_change=self._counted_changed)
        self.preview = ft.Text(color=ft.Colors.ON_SURFACE_VARIANT)
        self._update_quantity_fields()

        self.item_panel.controls = [
            header,
            ft.Row([self.id_field, emoji, category], spacing=16,
                   vertical_alignment=ft.CrossAxisAlignment.START),
            ft.Row(names, spacing=16),
            self._section("Activities", "sources", doc.options["activities"], "activities"),
            self._section("Transport", "sources", doc.options["transport"], "transport"),
            self.sources_error,
            self._section("Weather", "weather", doc.options["weather"], "weather",
                          "None chosen: suggested in any weather."),
            self._section("Also include", "clothing_sets", doc.options["clothing_sets"],
                          "clothing_sets", "None chosen: suggested for everyone. Chosen: only "
                          "when the trip includes one of them."),
            ft.Column([ft.Text("Quantity", weight=ft.FontWeight.BOLD), self.counted,
                       ft.Row([self.per_day, self.max], spacing=16,
                              vertical_alignment=ft.CrossAxisAlignment.START),
                       self.preview], spacing=8),
        ]

    def _section(self, title: str, field_name: str, options: list[str], kind: str,
                 hint: str | None = None) -> ft.Column:
        item = self.selected
        chips = ft.Row(wrap=True, spacing=6, run_spacing=6)
        for option in options:
            chip = ft.Chip(label=ft.Text(self.doc.option_name(kind, option)),
                           selected=option in getattr(item, field_name))
            chip.on_select = self._chip_handler(chip, field_name, option)
            chips.controls.append(chip)
        controls: list[ft.Control] = [ft.Text(title, weight=ft.FontWeight.BOLD)]
        if hint:
            controls.append(ft.Text(hint, size=12, color=ft.Colors.ON_SURFACE_VARIANT))
        controls.append(chips)
        return ft.Column(controls, spacing=6)

    def _chip_handler(self, chip: ft.Chip, field_name: str, option: str):
        def toggle():
            item = self.selected
            self.doc.toggle(item, field_name, option)
            chip.selected = option in getattr(item, field_name)
            self.sources_error.visible = not item.sources
            self.changed()
        return toggle

    def _update_heading(self) -> None:
        item = self.selected
        name = self.doc.name(self.doc.item_key(item), self.doc.languages[0]) or item.id
        self.heading.value = f"{item.emoji or ''} {name}".strip()

    def _name_handler(self, code: str):
        def changed(e):
            item = self.selected
            self.doc.set_name(self.doc.item_key(item), code, e.control.value)
            if code == self.doc.languages[0] and id(item) in self.auto_id:
                new_id = self._free_id(item, slug(e.control.value) or "new_item")
                if new_id != item.id and self.doc.rename_item(item, new_id) is None:
                    self.id_field.value = new_id
                    self.id_field.error_text = None
            self._update_heading()
            self.changed()
        return changed

    def _free_id(self, item: Item, base: str) -> str:
        candidate, n = base, 2
        while (other := self.doc.find(candidate)) is not None and other is not item:
            candidate, n = f"{base}_{n}", n + 1
        return candidate

    def _id_changed(self, e) -> None:
        item = self.selected
        self.auto_id.discard(id(item))
        value = e.control.value.strip()
        error = None if value == item.id else self.doc.rename_item(item, value)
        self.id_field.error_text = error
        self.changed()

    def _emoji_changed(self, e) -> None:
        self.doc.set_fields(self.selected, emoji=e.control.value.strip() or None)
        self._update_heading()
        self.changed()

    def _tab_changed(self, e) -> None:
        self.doc.set_tab(self.selected, e.control.value)
        self.build_list()
        self.update_status()

    def _counted_changed(self, e) -> None:
        item = self.selected
        if self.counted.value:
            per_day = _number(self.per_day.value or "")
            self.doc.set_fields(item, per_day=per_day if per_day and per_day > 0 else 1.0)
        else:
            self.doc.set_fields(item, per_day=None, max=None)
        self.per_day.value = "" if item.per_day is None else f"{item.per_day:g}"
        self.max.value = "" if item.max is None else str(item.max)
        self._update_quantity_fields()
        self.changed()

    def _quantity_changed(self, e) -> None:
        item = self.selected
        per_day = _number(self.per_day.value or "")
        self.per_day.error_text = None if per_day and per_day > 0 else "A number above 0"
        max_text = (self.max.value or "").strip()
        max_ = int(max_text) if max_text.isdigit() and int(max_text) > 0 else None
        self.max.error_text = None if not max_text or max_ else "A whole number above 0"
        if not self.per_day.error_text:
            self.doc.set_fields(item, per_day=per_day)
        if not self.max.error_text:
            self.doc.set_fields(item, max=max_)
        self._update_quantity_fields()
        self.changed()

    def _update_quantity_fields(self) -> None:
        item = self.selected
        on = item.per_day is not None
        self.per_day.disabled = self.max.disabled = not on
        quantities = self.doc.quantities(item)
        self.preview.value = (
            "Suggests " + ",  ".join(f"{n} for {d} days" for d, n in quantities)
            + " (without laundry)." if quantities else "No number is shown on the list."
        )

    def move(self, step: int) -> None:
        if self.selected and self.doc.move_item(self.selected, step):
            self.build_list()
            self.update_status()

    def duplicate(self, e=None) -> None:
        copy = self.doc.duplicate_item(self.selected)
        self._show_item(copy)

    def confirm_delete(self, e=None) -> None:
        item = self.selected
        name = self.doc.name(self.doc.item_key(item), self.doc.languages[0]) or item.id
        text = (f"{name} will no longer be suggested. Trips that already have it keep it, "
                "and its names stay in the translation files for them."
                if item.saved else f"{name} has not been saved yet.")

        def delete():
            self._close_dialog()
            self.delete_selected()

        self._dialog(ft.AlertDialog(
            title=ft.Text(f"Delete {name}?"), content=ft.Text(text),
            actions=[ft.TextButton("Cancel", on_click=self._close_dialog),
                     ft.TextButton("Delete", on_click=delete)],
        ))

    def delete_selected(self) -> None:
        item = self.selected
        same_tab = [i for i in self.doc.filtered(self.filters) if i.tab == item.tab]
        index = same_tab.index(item) if item in same_tab else 0
        if item in same_tab:
            same_tab.remove(item)
        self.doc.delete_item(item)
        # Select the next item of the same category, so several can be deleted in a row.
        self.selected = same_tab[min(index, len(same_tab) - 1)] if same_tab else None
        self.build_list()
        self.build_item_panel()
        self.update_status()

    # Options page

    def build_options(self) -> None:
        self.kind_buttons.controls = [
            (ft.FilledButton if kind.key == self.kind else ft.OutlinedButton)(
                KIND_LABELS[kind.key], on_click=self._kind_handler(kind.key))
            for kind in OPTION_KINDS
        ]
        kind = KINDS[self.kind]
        icons = self.doc.available_icons()
        rows = []
        for option in self.doc.options[self.kind]:
            controls: list[ft.Control] = []
            if kind.has_icon:
                icon = self.doc.icons.get(option, "")
                preview = ft.Image(src=f"icons/lucide/{icon}.svg", width=28, height=28,
                                   color=ft.Colors.PRIMARY,
                                   color_blend_mode=ft.BlendMode.SRC_IN, visible=bool(icon))
                controls.append(ft.Container(preview, width=32))
            usage = self.doc.usage(self.kind, option)
            controls.append(ft.Column([
                ft.Text(option, weight=ft.FontWeight.BOLD),
                ft.Text(f"{usage} items" if self.kind != "luggage" else "",
                        size=12, color=ft.Colors.ON_SURFACE_VARIANT),
            ], spacing=0, width=170))
            for code in self.doc.languages:
                controls.append(ft.TextField(
                    label=f"{language_name(code)} name", dense=True, width=220,
                    value=self.doc.name(f"{kind.prefix}.{option}", code),
                    on_change=self._option_name_handler(f"{kind.prefix}.{option}", code),
                ))
            if kind.has_icon:
                controls.append(ft.Dropdown(
                    label="Icon", value=self.doc.icons.get(option) or None, dense=True,
                    width=220, enable_filter=True, editable=True, menu_height=400,
                    options=[ft.DropdownOption(
                        key=name, text=name,
                        leading_icon=ft.Image(src=f"icons/lucide/{name}.svg", width=20,
                                              height=20, color=ft.Colors.ON_SURFACE,
                                              color_blend_mode=ft.BlendMode.SRC_IN))
                        for name in icons],
                    on_select=self._icon_handler(option),
                ))
            reason = self.doc.can_remove_option(self.kind, option)
            controls += [
                ft.IconButton(ft.Icons.ARROW_UPWARD, tooltip="Move up",
                              on_click=self._move_option_handler(option, -1)),
                ft.IconButton(ft.Icons.ARROW_DOWNWARD, tooltip="Move down",
                              on_click=self._move_option_handler(option, 1)),
                ft.IconButton(ft.Icons.DELETE_OUTLINE, tooltip=reason or "Remove",
                              disabled=reason is not None,
                              on_click=self._remove_option_handler(option)),
            ]
            rows.append(ft.Container(
                ft.Row(controls, spacing=12),
                padding=ft.Padding.symmetric(horizontal=12, vertical=8), border_radius=12,
                bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
            ))
        self.option_list.controls = rows

    def _kind_handler(self, kind: str):
        def choose():
            self.kind = kind
            self.new_option.error_text = None
            self.build_options()
        return choose

    def _option_name_handler(self, key: str, code: str):
        def changed(e):
            self.doc.set_name(key, code, e.control.value)
            self.update_status()
        return changed

    def _icon_handler(self, option: str):
        def changed(e):
            if e.control.value in self.doc.available_icons():
                self.doc.set_icon(option, e.control.value)
                self.build_options()
                self.update_status()
        return changed

    def _move_option_handler(self, option: str, step: int):
        def move():
            if self.doc.move_option(self.kind, option, step):
                self.build_options()
                self.update_status()
        return move

    def _remove_option_handler(self, option: str):
        def remove():
            self.doc.remove_option(self.kind, option)
            self.build_options()
            self.update_status()
        return remove

    def add_option(self, e=None) -> None:
        option = (self.new_option.value or "").strip()
        error = self.doc.add_option(self.kind, option)
        self.new_option.error_text = error
        if error is None:
            self.new_option.value = ""
            self.build_options()
            self.update_status()

    # Saving

    def save(self, e=None) -> bool:
        errors = self.doc.errors()
        if errors:
            self._dialog(ft.AlertDialog(
                title=ft.Text("Fix these before saving"),
                content=ft.Column([ft.Text(f"• {err}") for err in errors],
                                  scroll=ft.ScrollMode.AUTO, tight=True, width=600),
                actions=[ft.TextButton("OK", on_click=self._close_dialog)],
            ))
            return False
        try:
            self.doc.save()
        except (CatalogueError, OSError) as err:
            self._snack(f"Could not save: {err}")
            return False
        missing = self.doc.missing_names()
        note = (" Still missing: " + ", ".join(
            f"{n} {language_name(c)} name{'s' if n > 1 else ''}" for c, n in missing.items())
            + ". The tests need them before you push." if missing else "")
        self._snack("Saved. Run the tests, then commit and push." + note)
        self.refresh_all()
        return True

    def confirm_discard(self, e=None) -> None:
        def discard():
            self._close_dialog()
            self.doc.load()
            self.auto_id.clear()
            self.selected = None
            self.refresh_all()

        self._dialog(ft.AlertDialog(
            title=ft.Text("Discard changes?"),
            content=ft.Text("Everything since the last save is lost."),
            actions=[ft.TextButton("Cancel", on_click=self._close_dialog),
                     ft.TextButton("Discard", on_click=discard)],
        ))

    async def window_event(self, e) -> None:
        if e.type != ft.WindowEventType.CLOSE:
            return
        if not self.doc.dirty:
            await self.page.window.destroy()
            return

        async def save_and_close():
            self._close_dialog()
            if self.save():
                await self.page.window.destroy()

        async def close():
            await self.page.window.destroy()

        self._dialog(ft.AlertDialog(
            title=ft.Text("Save your changes?"),
            actions=[ft.TextButton("Cancel", on_click=self._close_dialog),
                     ft.TextButton("Close without saving", on_click=close),
                     ft.FilledButton("Save", on_click=save_and_close)],
        ))

    def keyboard(self, e) -> None:
        if (e.ctrl or e.meta) and e.key.upper() == "S":
            self.save()
