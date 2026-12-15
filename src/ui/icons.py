"""Lucide icons (https://lucide.dev, ISC licence) for the trip options.

The SVGs are copied from Lucide release 1.92.0 into src/assets/icons/lucide/;
to add one, copy `icons/<name>.svg` from the same release.
"""

ASSET_DIR = "icons/lucide"

OPTION_ICONS = {
    # transport
    "plane": "plane",
    "car": "car",
    "public_transport": "train-front",
    "motorcycle": "motorbike",
    "camper": "caravan",
    "cruise": "ship",
    # weather
    "cold": "snowflake",
    "mild": "cloud-sun",
    "warm": "sun",
    "hot": "thermometer-sun",
    "rain": "cloud-rain",
    # activities
    "essentials": "backpack",
    "beach": "tree-palm",
    "outdoor": "trees",
    "sightseeing": "landmark",
    "going_out": "martini",
    "photography": "camera",
    "swimming": "person-swimming",
    "international": "globe",
    "hiking": "footprints",
    "cycling": "person-cycling",
    "mobile_office": "laptop",
    "camping": "tent",
    "business": "briefcase",
    "fitness": "dumbbell",
    "wintersport": "mountain-snow",
    "pets": "paw-print",
    # clothing sets (Lucide has no dress or bra icon)
    "dresses_skirts": "triangle",
    "bras": "ribbon",
    "makeup": "brush",
    "period_products": "droplet",
    "baby": "baby",
}


def option_icon(option_id: str) -> str:
    """Asset path of the icon for a transport, weather, activity or clothing set."""
    return f"{ASSET_DIR}/{OPTION_ICONS[option_id]}.svg"
