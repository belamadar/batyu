# Batyu

Offline packing list app for Android, written in Python with [Flet](https://flet.dev).
Work in progress.

Licence: GPL-3.0-or-later.

## Building

Requires [uv](https://docs.astral.sh/uv/). On first run `flet build` downloads
Flutter, a JDK and the Android SDK into your home directory (several GB).

```bash
uv sync
uv run flet build apk   # build/apk/batyu-<abi>.apk, one per ABI
uv run flet build aab --no-android-legacy-packaging   # build/aab/batyu.aab, for Google Play
```

If Flutter is extracted with a different owner (e.g. building as root in a
container), git refuses to use it; run
`git config --global --add safe.directory ~/flutter/<version>`.

Run on the desktop during development:

```bash
uv run flet run src/main.py
```
