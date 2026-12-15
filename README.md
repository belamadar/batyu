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

## Development

```bash
uv run pytest                    # unit tests, about a second
uv run flet run -r src/main.py   # phone-sized desktop window, reloads on save
```

## Releases and installing on a phone

CI (`.github/workflows/build.yml`) tests every push and builds one APK per ABI.

Versions are CalVer: `YEAR.MONTH.PATCH`, optionally with a label, such as
`2026.12.0-alpha`. Write the month without a leading zero (`2027.1.0`), since
Python and Dart drop it anyway.

- A push to the default branch publishes a signed **development pre-release**,
  such as `v2026.12.0-alpha.dev.12`. Only the five newest are kept.
- Pushing a tag `v<version>` that matches `version` in `pyproject.toml`
  publishes a **release**, and also builds the Google Play bundle (an artifact
  of the run, not a release file). A version with a label (`-alpha`, `-beta`)
  is published as a GitHub pre-release. After each release, set `version` to
  the next one and run `uv lock`.
- The version code is the CI run number, so every build installs as an update.

To follow builds on a phone, add `https://github.com/belamadar/batyu` to
[Obtainium](https://obtainium.imranr.dev/), turn on "Include prereleases" for
development builds, and set the APK filter to `arm64-v8a`.

### Signing key

Releases are signed with a key that exists only on your computer, in your
backups, and in the repository secrets. It is never committed. Every update
must be signed with the same key, so if it is lost, users have to uninstall
and reinstall the app. Create it once:

```bash
mkdir -p ~/keys
keytool -genkeypair -keystore ~/keys/batyu-release.p12 -storetype PKCS12 \
  -alias batyu -keyalg RSA -keysize 4096 -validity 10000 -dname "CN=Batyu"
base64 -w0 ~/keys/batyu-release.p12 | gh secret set ANDROID_KEYSTORE_BASE64 -R belamadar/batyu
gh secret set ANDROID_KEYSTORE_PASSWORD -R belamadar/batyu   # prompts for the password
```

Without the secrets, pull requests and forks still build, signed with a
throwaway debug key, and nothing is published.

## Layout

- `src/core/`: catalogue, suggestion rules, list arrangement, translations,
  models and SQLite storage. No Flet imports, so it is all unit-tested.
- `src/ui/`: the Flet screens. `app.py` routes between them.
- `src/assets/icons/lucide/`: icons from [Lucide](https://lucide.dev) 1.92.0
  (ISC licence, in the same folder); `src/ui/icons.py` maps options to them.
- `src/data/catalogue.json`: the item catalogue. Items have no names; names are in
  `src/data/i18n/<language>.json` (`item.<id>`, `tab.<id>`, `topic.<id>`, ...).
  A new language is one new file; missing keys fall back to English, and
  `tests/test_catalogue.py` lists them.
