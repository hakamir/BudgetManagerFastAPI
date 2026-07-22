from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from app.models.category import CategoryGroup, CategorySource


def get_category_groups(
        db: Session,
        user_id: int,
        locale: str,
) -> dict:
    groups = db.scalars(
        select(CategoryGroup)
        .where(
            (CategoryGroup.source == CategorySource.SYSTEM)
            |
            (
                    (CategoryGroup.source == CategorySource.USER)
                    & (CategoryGroup.owner_id == user_id)
            )
        )
        .options(
            selectinload(CategoryGroup.translations),
            selectinload(CategoryGroup.icon),
        )
        .order_by(CategoryGroup.type, CategoryGroup.id)
    ).all()

    response = {
        "locale": locale,
        "system": {
            "expense": [],
            "income": [],
        },
        "user": {
            "expense": [],
            "income": [],
        },
    }

    for group in groups:
        translation = next(
            (
                item
                for item in group.translations
                if item.locale == locale
            ),
            None,
        )

        # Si aucune traduction n'existe dans la langue demandée,
        # on ignore actuellement le groupe.
        # On pourra ajouter un fallback plus tard.
        if translation is None:
            continue

        group_data = {
            "public_id": group.public_id,
            "name": translation.name,
            "icon": group.icon.src if group.icon else None,
        }

        source = group.source.value
        category_type = group.type.value

        response[source][category_type].append(group_data)

    return response
