"""Celery application.

The broker and result backend are Redis. Task modules (ingestion, CSV import,
partition maintenance) are added under `app.tasks` in Step 3 and picked up by
`autodiscover_tasks`. Defining the app here in Step 1 lets the `worker`
container boot alongside the rest of the stack.
"""

from celery import Celery

from app.core.config import get_settings

_settings = get_settings()

celery_app = Celery(
    "analytics",
    broker=_settings.celery_broker_url,
    backend=_settings.celery_result_backend,
    # Task modules imported at worker startup.
    include=[
        "app.tasks.ingestion",
        "app.tasks.csv_import",
        "app.tasks.partitions",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    # acks_late + prefetch=1: a task is acknowledged only after it completes, so
    # a crashed worker re-queues its in-flight work instead of dropping it.
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    # Default retry policy for tasks that opt in via `autoretry_for`.
    task_default_retry_delay=10,
    task_max_retries=3,
    # Persist results even when tasks run eagerly (used by the test suite).
    task_store_eager_result=True,
)
