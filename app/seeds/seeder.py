from app.db.session import SessionLocal
from app.seeds.categories_seed import seed_categories


def seed_database() -> None:
    db = SessionLocal()

    try:
        seed_categories(db)
    except Exception as e:
        db.rollback()
        raise
    finally:
        db.close()

if __name__ == "__main__":
    seed_database()