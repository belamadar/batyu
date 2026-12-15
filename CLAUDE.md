# Batyu: notes for Claude

Offline FOSS packing-list app for Android, in Python with Flet. GPL-3.0-or-later.
Inspired by the discontinued PackKing app, but nothing may be taken from it: no
code, name, icons, colour scheme, wording or item catalogue. README.md covers
building, releases and the layout; this file covers how to work on it.

## Working rules

- **Milestones:** 0 proof of build, 1 core, 2 basic UI, 3 editing, 4 polish,
  5 release. Stop after each one so the owner can try it on a phone. They
  install CI builds through Obtainium, and a build appears about 6 minutes
  after a push to the default branch.
- **Dependencies:** ask before adding any. The only runtime dependency is
  `flet==1.1.4`. Lucide icons (ISC licence) were approved; only the SVGs in use
  are bundled.
- **No network:** no accounts, ads, analytics or licence checks. The free and
  paid builds have the same features. The INTERNET permission is removed in
  `pyproject.toml`.
- **Secrets:** the signing key lives only in the repository secrets
  (`ANDROID_KEYSTORE_BASE64`, `ANDROID_KEYSTORE_PASSWORD`, alias `batyu`).
  Never commit a keystore.
- **Application ID:** `io.github.belamadar.batyu`, confirmed. It must never
  change.
- **Versions:** CalVer `YEAR.MONTH.PATCH[-label]` in `pyproject.toml`, month
  without a leading zero (currently `2026.12.0-alpha`). After changing it, run
  `uv lock`. CI derives the dev versions (`…-alpha.dev.<run>`) and uses the run
  number as the Android version code.
- **Builds:** the owner prefers CI to local APK builds; don't run `flet build`
  locally unless asked.
- **Pushing:** pushes go over HTTPS with `gh` credentials (set up in the
  repo's git config). The `gh` token may lack the `workflow` scope, in which
  case GitHub rejects commits that change `.github/workflows/`; ask the owner
  to push those.

## Commands

```bash
uv run pytest -q                                  # all tests, about a second
uv run flet run -r src/main.py                    # phone-sized desktop window, reloads on save
timeout 20 uv run flet run -n src/main.py         # hidden window: start-up errors only
```

## Code layout and conventions

- `src/core/` has no Flet imports (`tests/test_core_is_flet_free.py` enforces
  it). Put logic there so it can be unit-tested: suggestion rules
  (`rules.py`), list arrangement (`listing.py`), translations and date
  formatting (`i18n.py`), storage (`storage.py`) and trip creation
  (`planner.py`).
- `src/ui/` holds the screens. `app.py` routes between them: the trips list
  is always at the bottom of the view stack, then `/new` or `/trip/<id>`.
- Strings: every UI string is a key in `src/data/i18n/<code>.json` (`ui.*`,
  `month.*`, …). English and Hungarian must both have every key; a test lists
  any that are missing. Plurals use `<key>_one` / `<key>_other` with
  `Translator.count`.
- Storage: SQLite with `PRAGMA user_version` migrations. A schema change is a
  new entry appended to `MIGRATIONS`; never edit an old one.
- `tests/test_ui.py` builds the screens without a running app, with
  `BaseControl.update` stubbed out, and drives the handlers. Add a test there
  for each new screen.

## Flet 1.1.4 notes

The 1.x API differs from most examples online. Read the installed source
(`.venv/lib/python3.13/site-packages/flet/`) or https://flet.dev/docs/.

- **Handler arguments:** Flet passes the event only if the handler takes a
  parameter. `lambda x=y: …` therefore receives the event as `x`; use a small
  factory function to bind values instead.
- **Threads and updates:** sync handlers run on the event loop, so
  `page.navigate()` is safe in them. The page updates automatically after each
  handler. For large lists, call `.update()` on just the changed controls.
- **Checkbox and Chip:** don't trust their `value`/`selected` inside a
  handler. Work out the new state from the app's own data and set it
  explicitly.
- **Event data:** `SegmentedButton` and `Tabs` put the new selection or index
  in `e.data`.
- **Date pickers:** they may return local midnight converted to UTC, so pass
  values through `ui.app.picked_date` to get the right day.
- **SVG icons:** `ft.Image(src="icons/lucide/<name>.svg", color=…,
  color_blend_mode=ft.BlendMode.SRC_IN)` tints them with a theme colour.
- **Locale:** English uses Flutter locale `en-GB`, so weeks start on Monday.

## Decisions the owner has confirmed

- **Suggestion rules:** no weather selected means no weather filtering, and
  no clothing set selected means only items for everyone. When an item
  matches several topics, it goes under the first in a fixed order:
  activities, with Essentials first, then transport. Essentials is
  preselected on a new trip.
- **No learning from past trips:** every item on a new trip starts as
  suggested.
- **Duplicating a trip:** packed items go back to "to pack", and shopping
  ticks are cleared.
- **Custom items:** they are remembered and suggested again on later trips
  with the same topic. Topics the user types are stored with a `custom:`
  prefix.
- **Trip screen:** one list.
  - Each row shows **+** for a suggestion, an empty box once it's on the list,
    and a ticked box once packed. Tapping moves it forward, and tapping a
    packed item unticks it.
  - The **Pack mode** switch hides suggestions.
  - Long-press takes an item off the list, with an Undo snackbar.
  - Rows never move when tapped.
- **New trip form:** options are two-column tiles with large Lucide icons.
  "Dresses and skirts" (`triangle`) and "bras" (`ribbon`) have placeholder
  icons, because Lucide has no clothing icons for them.
- **Look:** large text (rows at 16 pt) and a low header. The light and dark
  themes follow the system, with colours seeded from forest green `#3F6E5A`.

## Status

Milestones 0–2 are done. The latest feedback round (larger text, option grid,
Monday weeks, one list) shipped as `2026.12.0-alpha.dev.6`; the owner's
verdict on it is still pending. Next is milestone 3:
- an item details screen with explicit "remove from list";
- adding your own items;
- editing and duplicating trips.

Later milestones:
- **4 (polish):** search, filters, a summary/export screen, the shopping list,
  settings (including language), and the 200-item scrolling check.
- **5 (release):** store listings. Before submitting, check the name on Google
  Play, GitHub, EUIPO and the Irish trademark register, and each store's rules
  on AI-assisted apps. Google Play must be set as paid before the first
  publish, and may require a 12-tester closed test for 14 days. F-Droid main
  is blocked by flet issue #7134; use GitHub Releases and IzzyOnDroid (about
  a 30 MB limit; the APKs are about 25 MB per ABI).
