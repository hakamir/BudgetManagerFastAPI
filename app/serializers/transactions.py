from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from app.models import Account, Category, Transaction, TransactionKind

from app.schemas.responses.transactions import SearchMatchField, TransactionSearchResultOut
from app.schemas.transaction import RecurringTransactionSummary, TransactionOut, IncomeAllocationSummary

from app.serializers.accounts import serialize_account_item
from app.serializers.categories import serialize_category


@dataclass(frozen=True)
class PostingLegs:
    """A transaction's postings read back in the terms of the API, the reverse of domain.ledger."""
    amount: Decimal  # always positive, as the client sent it
    account: Account  # debited for an expense, credited for an income, source of a transfer
    counterparty_account: Account | None  # destination of a transfer
    category: Category | None  # None for a transfer


def decompose_postings(transaction: Transaction) -> PostingLegs:
    # Relationships rather than foreign keys: loaded by transaction_load_options, and
    # also set on objects not flushed yet (ck_posting_account_xor_category: one or the other).
    category_leg = next((p for p in transaction.postings if p.category is not None), None)
    account_legs = [p for p in transaction.postings if p.account is not None]

    if transaction.kind is TransactionKind.TRANSFER:
        source = next(p for p in account_legs if p.amount < 0)
        destination = next(p for p in account_legs if p.amount > 0)
        return PostingLegs(abs(source.amount), source.account, destination.account, None)

    if category_leg is None or len(account_legs) != 1:
        raise ValueError(f"Transaction {transaction.public_id} does not have one account and one category leg")

    return PostingLegs(abs(category_leg.amount), account_legs[0].account, None, category_leg.category)


def _hides_account(transaction: Transaction, account: Account, viewer_user_id: int | None) -> bool:
    """
    A group member who holds no account of a shared expense sees what was paid, not where from. The same goes for
    the transfer of a settlement: each member sees his own account, never the other member's.
    """
    if viewer_user_id is None:
        return False
    if transaction.sharing_group_id is None and transaction.sharing_settlement is None:
        return False
    return all(holder.user_id != viewer_user_id for holder in account.holders)


def serialize_transaction(transaction: Transaction, locale: str, viewer_user_id: int | None = None) -> TransactionOut:
    legs = decompose_postings(transaction)
    recurring = transaction.recurring_transaction
    payer = next((p.attributed_to for p in transaction.postings if p.account is not None and p.attributed_to), None)

    return TransactionOut(
        public_id=transaction.public_id,
        kind=transaction.kind,
        amount=legs.amount,
        currency=transaction.currency,
        label=transaction.label,
        description=transaction.description,
        booked_on=transaction.booked_on,
        category=serialize_category(legs.category, locale) if legs.category else None,
        account=None if _hides_account(transaction, legs.account, viewer_user_id)
        else serialize_account_item(legs.account),
        counterparty_account=(
            None if legs.counterparty_account is None or _hides_account(transaction, legs.counterparty_account,
                                                                        viewer_user_id)
            else serialize_account_item(legs.counterparty_account)
        ),
        recurring_transaction=(
            RecurringTransactionSummary(public_id=recurring.public_id, label=recurring.label) if recurring else None
        ),
        sharing_group_public_id=transaction.sharing_group.public_id if transaction.sharing_group else None,
        sharing_settlement_public_id=transaction.sharing_settlement.public_id if transaction.sharing_settlement else None,
        paid_by_user_public_id=payer.public_id if payer else None,
        sharing_income_allocations=[
            IncomeAllocationSummary(group_public_id=allocation.group.public_id, amount=allocation.amount)
            for allocation in transaction.sharing_income_allocations
        ],
        created_at=transaction.created_at,
        updated_at=transaction.updated_at,
    )


def serialize_transactions(
        transactions: Iterable[Transaction], locale: str, viewer_user_id: int | None = None,
) -> list[TransactionOut]:
    return [serialize_transaction(transaction, locale, viewer_user_id) for transaction in transactions]


def serialize_search_result(
        transaction: Transaction,
        locale: str,
        matched_fields: list[SearchMatchField],
        viewer_user_id: int | None = None,
) -> TransactionSearchResultOut:
    return TransactionSearchResultOut(
        **serialize_transaction(transaction, locale, viewer_user_id).model_dump(), matched_fields=matched_fields,
    )