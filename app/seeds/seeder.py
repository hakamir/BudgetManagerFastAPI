import sys

from app.db.session import SessionLocal
from app.seeds.categories_seed import backfill_icons, seed_categories
from app.seeds.icons_seed import seed_icons


def seed_database(backfill: bool = False) -> None:
    db = SessionLocal()

    try:
        # Icons first: categories resolve their icon_id from this catalogue.
        seed_icons(db)
        seed_categories(db)

        # For databases whose system categories were seeded before icons
        # existed -- seed_categories() skips them, so their icon_id stays NULL.
        if backfill:
            backfill_icons(db)
    except Exception as e:
        db.rollback()
        raise
    finally:
        db.close()

if __name__ == "__main__":
    seed_database(backfill="--backfill-icons" in sys.argv)
