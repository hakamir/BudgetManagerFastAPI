from app.models.category import Category
from app.models.recurring import RecurringPosting, RecurringTransaction
from app.schemas.recurring import RecurringPostingRead, RecurringTransactionRead


def resolve_category_name(category: Category | None, locale: str) -> str | None:
    if category is None:
        return None

    translations = category.translations
    if not translations:
        return None

    exact = next((t.name for t in translations if t.locale == locale), None)
    if exact:
        return exact

    lang = locale.split("-")[0]
    prefix_match = next((t.name for t in translations if t.locale.split("-")[0] == lang), None)
    if prefix_match:
        return prefix_match

    return translations[0].name


def to_posting_read(posting: RecurringPosting, locale: str) -> RecurringPostingRead:
    return RecurringPostingRead(
        account_public_id=posting.account.public_id if posting.account else None,
        category_public_id=posting.category.public_id if posting.category else None,
        category_name=resolve_category_name(posting.category, locale),
        attributed_to_public_id=posting.attributed_to.public_id if posting.attributed_to else None,
        amount=posting.amount,
        currency=posting.currency,
    )


def to_recurring_read(recurring: RecurringTransaction, locale: str) -> RecurringTransactionRead:
    return RecurringTransactionRead(
        public_id=recurring.public_id,
        kind=recurring.kind,
        currency=recurring.currency,
        label=recurring.label,
        description=recurring.description,
        interval_unit=recurring.interval_unit,
        interval_count=recurring.interval_count,
        anchor_to_month_end=recurring.anchor_to_month_end,
        start_date=recurring.start_date,
        end_date=recurring.end_date,
        max_occurrences=recurring.max_occurrences,
        occurrences_generated=recurring.occurrences_generated,
        next_run_on=recurring.next_run_on,
        last_generated_on=recurring.last_generated_on,
        is_active=recurring.is_active,
        postings=[to_posting_read(p, locale) for p in recurring.postings],
    )
