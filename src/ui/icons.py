"""Lucide icons (https://lucide.dev, ISC licence) for the trip options.

The SVGs are copied from Lucide release 1.92.0 into src/assets/icons/lucide/;
to add one, copy `icons/<name>.svg` from the same release. Which option uses
which icon is set in the catalogue's "icons" (src/data/catalogue.json).
"""

from core.catalogue import Catalogue

ASSET_DIR = "icons/lucide"


def option_icon(catalogue: Catalogue, option_id: str) -> str:
    """Asset path of the icon for a transport, weather, activity or clothing set."""
    return f"{ASSET_DIR}/{catalogue.icons[option_id]}.svg"
