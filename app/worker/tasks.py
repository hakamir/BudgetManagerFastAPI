import logging
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy.exc import OperationalError

from app.db.session import SessionLocal
from app.repositories import recurring as recurring_repo
from app.services.scheduling import reschedule
from app.worker.celery_app import celery_app

log = logging.getLogger(__name__)
TZ = ZoneInfo("Europe/Paris")


@celery_app.task(name="recurrences.dispatch_due")
def dispatch_due(today_iso: str | None = None) -> int:
    today = date.fromisoformat(today_iso) if today_iso else datetime.now(TZ).date()
    with SessionLocal() as db:
        ids = recurring_repo.list_due_ids(db, today)
    for rid in ids:
        generate_recurring.delay(rid, today.isoformat())  # same "today" for all, even across midnight
    log.info("recurrences dispatched: %d", len(ids))
    return len(ids)


@celery_app.task(
    name="recurrences.generate",
    autoretry_for=(OperationalError,),
    retry_backoff=True, retry_jitter=True, max_retries=5,
)
def generate_recurring(recurring_id: int, today_iso: str) -> int:
    today = date.fromisoformat(today_iso)
    with SessionLocal() as db:
        recurring = recurring_repo.lock_due_recurring(db, recurring_id, today)
        if recurring is None:
            return 0
        before = recurring.occurrences_generated
        reschedule(db, recurring, today=today, backfill=True, since=recurring.next_run_on)
        created = recurring.occurrences_generated - before
        db.commit()
    log.info("recurring %s: %d transactions booked", recurring_id, created)
    return created