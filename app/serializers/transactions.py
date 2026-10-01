from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from app.models import Account, Category, Transaction, TransactionKind
from app.schemas.responses.transactions import SearchMatchField, TransactionSearchResultOut
from app.schemas.transaction import RecurringTransactionSummary, TransactionOut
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


def serialize_transaction(transaction: Transaction, locale: str) -> TransactionOut:
    legs = decompose_postings(transaction)
    recurring = transaction.recurring_transaction

    return TransactionOut(
        public_id=transaction.public_id,
        kind=transaction.kind,
        amount=legs.amount,
        currency=transaction.currency,
        label=transaction.label,
        description=transaction.description,
        booked_on=transaction.booked_on,
        # None as well when the category has neither the requested nor the fallback translation.
        category=serialize_category(legs.category, locale) if legs.category else None,
        account=serialize_account_item(legs.account),
        counterparty_account=serialize_account_item(legs.counterparty_account) if legs.counterparty_account else None,
        recurring_transaction=(
            RecurringTransactionSummary(public_id=recurring.public_id, label=recurring.label) if recurring else None
        ),
        sharing_group_public_id=transaction.sharing_group.public_id if transaction.sharing_group else None,
        created_at=transaction.created_at,
        updated_at=transaction.updated_at,
    )


def serialize_transactions(transactions: Iterable[Transaction], locale: str) -> list[TransactionOut]:
    return [serialize_transaction(transaction, locale) for transaction in transactions]


def serialize_search_result(
        transaction: Transaction,
        locale: str,
        matched_fields: list[SearchMatchField],
) -> TransactionSearchResultOut:
    return TransactionSearchResultOut(
        **serialize_transaction(transaction, locale).model_dump(), matched_fields=matched_fields,
    )
