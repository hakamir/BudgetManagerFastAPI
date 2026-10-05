from celery import Celery
from celery.schedules import crontab
from celery.signals import worker_process_init

from app.config import settings

celery_app = Celery("budget", broker=settings.celery_broker_url, include=["app.worker.tasks"])
celery_app.conf.update(
    timezone="Europe/Paris",
    enable_utc=True,
    task_ignore_result=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_soft_time_limit=240,
    task_time_limit=300,
    broker_connection_retry_on_startup=True,
    beat_schedule={
        "dispatch-due-recurrences": {
            "task": "recurrences.dispatch_due",
            "schedule": crontab(hour=0, minute=10),
        },
        "sync-sharing-periods": {
            "task": "sharing.dispatch_period_sync",
            "schedule": crontab(hour=0, minute=20),
        },
    },
)


@worker_process_init.connect
def _reset_db_pool(**_):
    # Prefork workers inherit the parent SQLAlchemy pool: it must not be shared.
    from app.db.session import engine
    engine.dispose(close=False)
