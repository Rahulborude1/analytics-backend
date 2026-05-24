"""Event ingestion and read routes."""

from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)

from app.api.deps import (
    ApiKeyAuth,
    CurrentContext,
    DbSession,
    RequestContext,
    require_role,
)
from app.core.exceptions import ValidationError
from app.middleware.rate_limit import (
    ingestion_rate_key,
    ingestion_rate_limit,
    limiter,
)
from app.models.membership import Role
from app.schemas.event import (
    CsvImportAccepted,
    CsvImportStatus,
    EventBatchIn,
    EventIn,
    EventResponse,
    IngestAccepted,
)
from app.services.ingestion import IngestionService

router = APIRouter(prefix="/events", tags=["events"])

AnalystContext = Annotated[RequestContext, Depends(require_role(Role.ANALYST))]
_MAX_CSV_BYTES = 10 * 1024 * 1024  # 10 MB


@router.post("", response_model=IngestAccepted, status_code=status.HTTP_202_ACCEPTED)
@limiter.limit(ingestion_rate_limit, key_func=ingestion_rate_key)
async def ingest_event(
    request: Request,
    response: Response,
    event: EventIn,
    session: DbSession,
    api_key: ApiKeyAuth,
) -> IngestAccepted:
    """Ingest a single event (API-key authenticated)."""
    accepted = await IngestionService(session).ingest(
        api_key.organization_id, [event]
    )
    return IngestAccepted(accepted=accepted)


@router.post(
    "/batch", response_model=IngestAccepted, status_code=status.HTTP_202_ACCEPTED
)
@limiter.limit(ingestion_rate_limit, key_func=ingestion_rate_key)
async def ingest_event_batch(
    request: Request,
    response: Response,
    batch: EventBatchIn,
    session: DbSession,
    api_key: ApiKeyAuth,
) -> IngestAccepted:
    """Ingest a batch of events in one request (API-key authenticated)."""
    accepted = await IngestionService(session).ingest(
        api_key.organization_id, batch.events
    )
    return IngestAccepted(accepted=accepted)


@router.post(
    "/import",
    response_model=CsvImportAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
async def import_events_csv(
    session: DbSession,
    context: AnalystContext,
    file: Annotated[UploadFile, File()],
    source_id: Annotated[UUID | None, Query()] = None,
) -> CsvImportAccepted:
    """Upload a CSV of events for asynchronous import (Analyst, Admin, Owner)."""
    raw = await file.read()
    if len(raw) > _MAX_CSV_BYTES:
        raise ValidationError("CSV file exceeds the 10 MB limit.")
    try:
        csv_text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValidationError("CSV file must be UTF-8 encoded.") from exc

    task_id = await IngestionService(session).import_csv_file(
        context.organization_id, source_id, csv_text
    )
    return CsvImportAccepted(task_id=task_id)


@router.get("/import/{task_id}", response_model=CsvImportStatus)
async def get_csv_import_status(
    task_id: str, context: CurrentContext, session: DbSession
) -> CsvImportStatus:
    """Check the progress / result summary of a CSV import."""
    return CsvImportStatus(
        **IngestionService(session).get_import_status(task_id)
    )


@router.get("", response_model=list[EventResponse])
async def list_events(
    context: CurrentContext,
    session: DbSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    event_name: Annotated[str | None, Query()] = None,
    distinct_id: Annotated[str | None, Query()] = None,
    source_id: Annotated[UUID | None, Query()] = None,
) -> list[EventResponse]:
    """Return the most recent stored events, newest first."""
    events = await IngestionService(session).list_events(
        context.organization_id,
        limit=limit,
        event_name=event_name,
        distinct_id=distinct_id,
        source_id=source_id,
    )
    return [EventResponse.model_validate(event) for event in events]
