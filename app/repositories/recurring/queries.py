from datetime import date
from uuid import UUID

from sqlalchemy import ColumnElement, select

from app.models.account import Account
from app.models.account_holder import AccountHolder
from app.models.category import Category, CategoryGroup
from app.models.recurring import RecurringPosting, RecurringTransaction
from app.models.transaction import TransactionKind


def visible_to_user(user_id: int) -> ColumnElement[bool]:
    """Ownership travels through recurring_postings -> accounts -> account_holders,
    the same path used for Transaction/Posting. A recurring transaction is visible
    as soon as one of its account-linked postings belongs to an account the user holds.
    """
    return RecurringTransaction.id.in_(
        select(RecurringPosting.recurring_transaction_id)
        .join(Account, RecurringPosting.account_id == Account.id)
        .join(AccountHolder, AccountHolder.account_id == Account.id)
        .where(AccountHolder.user_id == user_id)
    )


def matches_account(account_public_id: UUID) -> ColumnElement[bool]:
    return RecurringTransaction.id.in_(
        select(RecurringPosting.recurring_transaction_id)
        .join(Account, RecurringPosting.account_id == Account.id)
        .where(Account.public_id == account_public_id)
    )


def matches_category_groups(group_public_ids: list[UUID]) -> ColumnElement[bool]:
    return RecurringTransaction.id.in_(
        select(RecurringPosting.recurring_transaction_id)
        .join(Category, RecurringPosting.category_id == Category.id)
        .join(CategoryGroup, Category.group_id == CategoryGroup.id)
        .where(CategoryGroup.public_id.in_(group_public_ids))
    )


def build_filters(
        user_id: int,
        account: UUID | None,
        is_active: bool | None,
        kind: TransactionKind | None,
        category_group_public_ids: list[UUID] | None,
        next_run_from: date | None,
        next_run_to: date | None,
) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = [visible_to_user(user_id)]

    if account is not None:
        conditions.append(matches_account(account))
    if is_active is not None:
        conditions.append(RecurringTransaction.is_active.is_(is_active))
    if kind is not None:
        conditions.append(RecurringTransaction.kind == kind)
    if category_group_public_ids:
        conditions.append(matches_category_groups(category_group_public_ids))
    if next_run_from is not None:
        conditions.append(RecurringTransaction.next_run_on >= next_run_from)
    if next_run_to is not None:
        conditions.append(RecurringTransaction.next_run_on <= next_run_to)

    return conditions
