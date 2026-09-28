from decimal import Decimal

from app.models import Account
from app.schemas.account import AccountItemOut, AccountOut


def serialize_account_item(account: Account) -> AccountItemOut:
    """Nested form, embedded in transactions."""
    return AccountItemOut.model_validate(account)


def serialize_account(account: Account, posted: Decimal) -> AccountOut:
    """`posted` is the sum of the account's postings: the balance is computed, never stored."""
    return AccountOut(
        public_id=account.public_id,
        label=account.label,
        currency=account.currency,
        initial_balance=account.initial_balance,
        balance=account.initial_balance + posted,
        created_at=account.created_at,
    )
