"""Public webhook receiver routes.

A webhook-type source exposes one of these endpoints; the token in the URL is
the credential, so no other authentication is required.
"""

from fastapi import APIRouter, Request, Response, status

from app.api.deps import DbSession
from app.middleware.rate_limit import (
    ingestion_rate_key,
    ingestion_rate_limit,
    limiter,
)
from app.schemas.event import EventBatchIn, IngestAccepted
from app.services.ingestion import IngestionService

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.post(
    "/{webhook_token}",
    response_model=IngestAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
@limiter.limit(ingestion_rate_limit, key_func=ingestion_rate_key)
async def receive_webhook(
    request: Request,
    response: Response,
    webhook_token: str,
    batch: EventBatchIn,
    session: DbSession,
) -> IngestAccepted:
    """Receive a batch of events at a source's public webhook URL."""
    accepted = await IngestionService(session).ingest_via_webhook(
        webhook_token, batch.events
    )
    return IngestAccepted(accepted=accepted)
