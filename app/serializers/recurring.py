from app.domain.i18n import pick_translation
from app.domain.revisions import initial_revision, revision_at
from app.models.recurring import RecurringPosting, RecurringTransaction, RecurringTransactionRevision
from app.schemas.recurring import RecurringPostingRead, RecurringTransactionRead


def serialize_recurring_posting(
        posting: RecurringPosting,
        revision: RecurringTransactionRevision,
        locale: str,
) -> RecurringPostingRead:
    """`revision` is the one in force at the next run: it gives the amount the posting will be booked with."""
    category = posting.category
    translation = pick_translation(category.translations, locale) if category else None

    return RecurringPostingRead(
        account_public_id=posting.account.public_id if posting.account else None,
        category_public_id=category.public_id if category else None,
        category_name=translation.name if translation else None,
        attributed_to_public_id=posting.attributed_to.public_id if posting.attributed_to else None,
        amount=posting.sign * revision.amount,
        icon=category.icon if category else None,
    )


def serialize_recurring(recurring: RecurringTransaction, locale: str) -> RecurringTransactionRead:
    upcoming = revision_at(recurring.revisions, recurring.next_run_on)

    return RecurringTransactionRead(
        public_id=recurring.public_id,
        kind=recurring.kind,
        currency=recurring.currency,
        label=recurring.label,
        description=recurring.description,
        interval_unit=recurring.interval_unit,
        interval_count=recurring.interval_count,
        anchor_to_month_end=recurring.anchor_to_month_end,
        start_date=initial_revision(recurring.revisions).effective_from,
        end_date=recurring.end_date,
        max_occurrences=recurring.max_occurrences,
        occurrences_generated=recurring.occurrences_generated,
        next_run_on=recurring.next_run_on,
        last_generated_on=recurring.last_generated_on,
        is_active=recurring.is_active,
        postings=[serialize_recurring_posting(posting, upcoming, locale) for posting in recurring.postings],
    )
