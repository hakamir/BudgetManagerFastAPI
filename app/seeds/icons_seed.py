# seeds/icons_seed.py
from sqlalchemy.orm import Session

from app.models.icon import Icon

# Lucide icon catalogue.
#
# Each entry is the canonical Lucide key, as published on
# https://lucide.dev/icons/<key>. It is stored in Icon.src and resolved to a Vue
# component by the frontend registry.
#
# This list is the single source of truth. After editing it, run:
#   python scripts/icons.py check   # keys exist in the installed @lucide/vue
#   python scripts/icons.py gen     # regenerate frontend/src/icons/registry.ts
ICONS: list[str] = [
    "armchair",
    "arrow-right-left",
    "baby",
    "backpack",
    "banknote",
    "bed-double",
    "bone",
    "briefcase",
    "building",
    "building-2",
    "car",
    "car-taxi-front",
    "chart-line",
    "circle-ellipsis",
    "circle-parking",
    "circle-plus",
    "circle-slash",
    "coffee",
    "credit-card",
    "dumbbell",
    "ellipsis",
    "fuel",
    "gem",
    "gift",
    "glasses",
    "graduation-cap",
    "hammer",
    "hand-coins",
    "hand-helping",
    "handshake",
    "heart-handshake",
    "heart-pulse",
    "hospital",
    "house",
    "key",
    "landmark",
    "laptop",
    "leaf",
    "lock",
    "lock-open",
    "monitor",
    "palette",
    "party-popper",
    "paw-print",
    "percent",
    "phone",
    "piggy-bank",
    "pill",
    "plane",
    "receipt",
    "receipt-euro",
    "sandwich",
    "scissors",
    "shield",
    "shield-check",
    "shirt",
    "shopping-bag",
    "shopping-cart",
    "smartphone",
    "sofa",
    "sparkles",
    "stethoscope",
    "store",
    "sun",
    "tag",
    "theater",
    "ticket",
    "toy-brick",
    "tree-palm",
    "trees",
    "trending-up",
    "tv",
    "users-round",
    "utensils",
    "utensils-crossed",
    "wallet",
    "wifi",
    "wrench",
    "zap",
]

# Display labels for keys whose mechanical de-kebab reads badly ("Bed double").
# Anything absent here falls back to _label().
LABELS: dict[str, str] = {
    "arrow-right-left": "Transfer",
    "bed-double": "Accommodation",
    "building-2": "Office building",
    "car-taxi-front": "Taxi",
    "chart-line": "Line chart",
    "circle-ellipsis": "More",
    "circle-parking": "Parking",
    "circle-plus": "Addition",
    "circle-slash": "Excluded",
    "ellipsis": "Miscellaneous",
    "hand-coins": "Cash in hand",
    "hand-helping": "Helping hand",
    "heart-handshake": "Charity",
    "heart-pulse": "Health",
    "lock-open": "Unlocked",
    "receipt-euro": "Tax receipt",
    "tree-palm": "Palm tree",
    "users-round": "People",
    "utensils-crossed": "Restaurant",
}


def _label(key: str) -> str:
    """"shopping-cart" -> "Shopping cart"."""
    return key.replace("-", " ").capitalize()


def icon_name(key: str) -> str:
    return LABELS.get(key, _label(key))


def seed_icons(db: Session) -> None:
    """
    Seed the Lucide icon catalogue.

    Incremental on purpose: only missing keys are inserted, so growing ICONS
    later just means re-running the seeder. Existing rows keep their id, which
    matters because categories reference them by foreign key.
    """

    # Icon.name is unique in the database -- catch a colliding LABELS override
    # here rather than as an IntegrityError halfway through the insert.
    names = [icon_name(key) for key in ICONS]
    duplicates = {name for name in names if names.count(name) > 1}
    if duplicates:
        raise ValueError(f"Duplicate icon names in catalogue: {sorted(duplicates)}")

    existing = {src for (src,) in db.query(Icon.src).all()}

    created = 0
    for key in ICONS:
        if key in existing:
            continue

        db.add(Icon(name=icon_name(key), src=key))
        created += 1

    db.commit()

    print(f"Seeded {created} new icons ({len(ICONS)} in catalogue).")
