# A transaction cannot be hidden from its owner just because its category has no
# translation in the requested locale, so the serializer falls back to English.
from sqlalchemy.orm import selectinload

from app.models import Posting, Category, Transaction, TransactionKind
from app.repositories.account import serialize_account
from app.repositories.category.category import serialize_category

FALLBACK_LOCALE = "en-US"

def _category_options():
    return (
        selectinload(Posting.category).selectinload(Category.translations),
        selectinload(Posting.category).selectinload(Category.icon),
        # The direction of the amount lives on the group, not the category.
        selectinload(Posting.category).selectinload(Category.group),
    )



def _transaction_options():
    return (
        selectinload(Transaction.postings).joinedload(Posting.account),
        selectinload(Transaction.postings).joinedload(Posting.category).joinedload(Category.group),
        selectinload(Transaction.postings).joinedload(Posting.category).joinedload(Category.translations),
        selectinload(Transaction.postings).joinedload(Posting.category).joinedload(Category.icon),
        selectinload(Transaction.recurring_transaction)
    )

def _serialize(transaction: Transaction, locale: str) -> dict:
    category_posting = next((p for p in transaction.postings if p.category_id is not None), None)
    account_posting = [p for p in transaction.postings if p.account_id is not None]

    if transaction.kind is TransactionKind.TRANSFER:
        # No category posting for transfers. Two legs matter, negative source (debited), positive source (credited).
        source = next(p for p in account_posting if p.amount < 0)
        destination = next(p for p in account_posting if p.amount > 0)

        amount = abs(source.amount)
        account = source.account
        counterparty_account = destination.account
        category = None
    else:
        amount = abs(category_posting.amount)
        account = account_posting[0].account
        counterparty_account = None
        category = serialize_category(category_posting.category, locale, FALLBACK_LOCALE)

    return {
        "public_id": transaction.public_id,
        "kind": transaction.kind,
        "amount": amount,
        "currency": transaction.currency,
        "label": transaction.label,
        "description": transaction.description,
        "booked_on": transaction.booked_on,
        "category": category,
        "account": serialize_account(account),
        "counterparty_account": serialize_account(counterparty_account) if counterparty_account else None,
        "recurring_transaction": (
            {
                "public_id": transaction.recurring_transaction.public_id,
                "label": transaction.recurring_transaction.label,
            }
            if transaction.recurring_transaction is not None
            else None
        ),
        "created_at": transaction.created_at,
        "updated_at": transaction.updated_at,
    }
