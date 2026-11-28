from celery import Celery
from app.config import get_settings

settings = get_settings()

celery_app = Celery(
    "email_automation",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["app.workers.email_worker"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    beat_schedule={
        "process-scheduled-campaigns-every-minute": {
            "task": "app.workers.email_worker.check_scheduled_campaigns",
            "schedule": 60.0,
        },
        "process-delayed-automations-every-minute": {
            "task": "app.workers.email_worker.process_delayed_automations",
            "schedule": 60.0,
        },
    },
)
