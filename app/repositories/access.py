"""
Access control predicates, the only place defining who may see what.

Every predicate returns a SQL boolean expression to add to a WHERE clause. An
inaccessible entity is filtered out, never distinguished from a missing one: the
caller reports both as NotFoundError. See docs/CONVENTIONS.md, "Access control".
"""
from sqlalchemy import ColumnElement, Select, or_, select, and_
from sqlalchemy.orm import aliased

from app.models import Account, AccountHolder, Category, CategoryGroup, Posting, RecurringPosting, RecurringTransaction, \
    Transaction
from app.models.category import CategorySource
from app.models.sharing import SharingGroup, SharingGroupMember, SharingMemberStatus


def can_access_account(user_id: int) -> ColumnElement[bool]:
    """Accounts are shared: every holder has access, whoever created the account."""
    return Account.holders.any(AccountHolder.user_id == user_id)


def can_access_transaction(user_id: int) -> ColumnElement[bool]:
    """
    A transaction is accessible through any of its account legs held by the user:
    every holder of a shared account sees its transactions. created_by_id is an
    audit field, not an access rule.

    The leg is an alias so the predicate can be used in queries that already
    select from Posting (analytics select the category leg).
    """
    account_leg = aliased(Posting, name="access_account_leg")

    return (
        select(account_leg.id)
        .join(AccountHolder, AccountHolder.account_id == account_leg.account_id)
        .where(account_leg.transaction_id == Transaction.id, AccountHolder.user_id == user_id)
        .exists()
    )


def select_accessible_transaction_ids(user_id: int) -> Select[tuple[int]]:
    """
    The same rule as can_access_transaction, as a set of transaction ids rather
    than a per-row predicate.

    For queries whose other filters are expensive and unselective (text search):
    starting from the user's transactions lets them run on a few hundred rows,
    where the planner tends to evaluate them on the whole table and apply the
    EXISTS last.
    """
    return (
        select(Posting.transaction_id)
        .join(AccountHolder, AccountHolder.account_id == Posting.account_id)
        .where(AccountHolder.user_id == user_id)
        .distinct()
    )


def can_access_recurring(user_id: int) -> ColumnElement[bool]:
    """Same rule as a transaction, through the recurring postings."""
    return (
        select(RecurringPosting.id)
        .join(AccountHolder, AccountHolder.account_id == RecurringPosting.account_id)
        .where(
            RecurringPosting.recurring_transaction_id == RecurringTransaction.id,
            AccountHolder.user_id == user_id,
        )
        .exists()
    )


def can_access_category_group(user_id: int) -> ColumnElement[bool]:
    """System groups, or the user's own (ck_category_group_owner_source guarantees user groups have an owner)."""
    return or_(CategoryGroup.source == CategorySource.SYSTEM, CategoryGroup.owner_id == user_id)


def can_access_category(user_id: int) -> ColumnElement[bool]:
    """System categories, or the user's own (ck_category_owner_source guarantees user categories have an owner)."""
    return or_(Category.source == CategorySource.SYSTEM, Category.owner_id == user_id)


def can_access_sharing_group(user_id: int) -> ColumnElement[bool]:
    """Check if the user is a member of the sharing group and has not left."""
    return SharingGroup.members.any(
        and_(SharingGroupMember.user_id == user_id, SharingGroupMember.status != SharingMemberStatus.LEFT)
    )


def can_view_group_transaction(user_id: int) -> ColumnElement[bool]:
    """
    A shared transaction is visible to the active members of its group, whether they hold its
    account. Only used by the `?sharing_group=` listing: can_access_transaction (which feeds the
    analytics) is deliberately left untouched.
    """
    return (
        select(SharingGroupMember.id)
        .where(
            SharingGroupMember.group_id == Transaction.sharing_group_id,
            SharingGroupMember.user_id == user_id,
            SharingGroupMember.status == SharingMemberStatus.ACTIVE,
        )
        .exists()
    )