from decimal import Decimal
from itertools import count

from sqlalchemy.orm import Session

from app.models import (
    Account,
    AccountHolder,
    Category,
    CategoryGroup,
    CategoryGroupTranslation,
    CategoryTranslation,
    User,
    UserProfile,
)
from app.models.category import CategorySource, CategoryType

_sequence = count(1)


def make_user(db: Session, email: str | None = None) -> User:
    user = User(email=email or f"user{next(_sequence)}@example.test", password_hash="not-a-real-hash")
    UserProfile(user=user)
    db.add(user)
    db.flush()
    return user


def make_account(
        db: Session,
        *holders: User,
        label: str = "Checking",
        currency: str = "EUR",
        initial_balance: Decimal = Decimal("0"),
) -> Account:
    account = Account(label=label, currency=currency, initial_balance=initial_balance)
    account.holders.extend(AccountHolder(user_id=holder.id) for holder in holders)
    db.add(account)
    db.flush()
    return account


def make_category(
        db: Session,
        *,
        category_type: CategoryType = CategoryType.EXPENSE,
        owner: User | None = None,
        names: dict[str, str] | None = None,
        group: CategoryGroup | None = None,
) -> Category:
    """System category unless `owner` is given. Creates its own group unless `group` is given."""
    names = names or {"en-US": f"Category {next(_sequence)}"}
    source = CategorySource.USER if owner else CategorySource.SYSTEM
    owner_id = owner.id if owner else None

    if group is None:
        group = CategoryGroup(
            type=category_type,
            source=source,
            owner_id=owner_id,
            translations=[CategoryGroupTranslation(locale=locale, name=f"{name} group") for locale, name in
                          names.items()],
        )

    category = Category(
        group=group,
        source=source,
        owner_id=owner_id,
        translations=[CategoryTranslation(locale=locale, name=name) for locale, name in names.items()],
    )
    db.add(category)
    db.flush()
    return category
