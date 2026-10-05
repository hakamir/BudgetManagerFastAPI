import logging
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy.exc import OperationalError

from app.db.session import SessionLocal
from app.repositories import recurring as recurring_repo
from app.repositories import sharing as sharing_repo
from app.services.scheduling import reschedule
from app.services import sharing as sharing_service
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


@celery_app.task(name="sharing.dispatch_period_sync")
def dispatch_period_sync(today_iso: str | None = None) -> int:
    today = date.fromisoformat(today_iso) if today_iso else datetime.now(TZ).date()
    with SessionLocal() as db:
        ids = sharing_repo.list_group_ids_to_sync(db, today)
    for group_id in ids:
        sync_group_periods.delay(group_id, today.isoformat())  # same "today" for all, even across midnight
    log.info("sharing period sync dispatched: %d groups", len(ids))
    return len(ids)


@celery_app.task(
    name="sharing.sync_periods",
    autoretry_for=(OperationalError,),
    retry_backoff=True, retry_jitter=True, max_retries=5,
)
def sync_group_periods(group_id: int, today_iso: str) -> int:
    today = date.fromisoformat(today_iso)
    with SessionLocal() as db:
        result = sharing_service.sync_sharing_periods(db, group_id=group_id, today=today)
    log.info("sharing group %s: %d periods created, %d merged", group_id, result.created, result.merged)
    return result.created + result.merged
