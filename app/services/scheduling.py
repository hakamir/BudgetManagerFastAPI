"""
Scheduling of recurring transactions: next run, activity and backfill.

Recurrence rules themselves live in app.domain.recurrence; this module applies
them to a stored rule. `today` is always injected: callers at the edge pass
date.today(), tests pass a fixed date.
"""
from datetime import date

from sqlalchemy.orm import Session

from app.domain.recurrence import ensure_end_date_not_before_start, due_occurrences
from app.domain.revisions import initial_revision, revision_at
from app.models import Posting, RecurringTransaction, Transaction
from app.repositories import recurring as recurring_repo


def _instantiate_transaction(recurring: RecurringTransaction, booked_on: date) -> Transaction:
    """The occurrence of `booked_on`, with the amount of the revision in force that day."""
    revision = revision_at(recurring.revisions, booked_on)

    return Transaction(
        created_by_id=recurring.created_by_id,
        kind=recurring.kind,
        currency=recurring.currency,
        label=recurring.label,
        description=recurring.description,
        booked_on=booked_on,
        recurring_transaction_id=recurring.id,
        postings=[
            Posting(
                account_id=rp.account_id,
                category_id=rp.category_id,
                attributed_to_id=rp.attributed_to_id,
                amount=rp.sign * revision.amount,
                currency=recurring.currency,
            )
            for rp in recurring.postings
        ],
    )


def reschedule(db: Session, recurring: RecurringTransaction, *, today: date, backfill: bool,
               since: date | None = None) -> None:
    """
    Recompute next_run_on / is_active from the origin (first revision), and book
    the occurrences due up to `today` if `backfill`. To call after any mutation
    touching the revisions or the scheduling fields.
    `since` restricts the booking to occurrences on or after that date: the scheduled job
    passes the previous next_run_on so occurrences deleted by the user are not re-created.
    """
    origin = initial_revision(recurring.revisions).effective_from
    ensure_end_date_not_before_start(origin, recurring.end_date)

    due, next_run = due_occurrences(
        origin, recurring.interval_unit, recurring.interval_count,
        recurring.anchor_to_month_end, today, recurring.max_occurrences, recurring.end_date,
    )

    if backfill and due:
        already_booked = recurring_repo.booked_occurrence_dates(db, recurring)
        new_occurrences = [day for day in due if day not in already_booked and (since is None or day >= since)]

        if new_occurrences:
            db.add_all(_instantiate_transaction(recurring, day) for day in new_occurrences)
            recurring.occurrences_generated += len(new_occurrences)
            recurring.last_generated_on = new_occurrences[-1]

    recurring.next_run_on = next_run
    recurring.is_active = not (
            (recurring.max_occurrences is not None
             and (recurring.occurrences_generated >= recurring.max_occurrences
                  or len(due) >= recurring.max_occurrences))
            or (recurring.end_date is not None and next_run > recurring.end_date)
    )
