from typing import Annotated, Any

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException

from app.schemas.notification import (
    NotificationPublic,
    NotificationStatus,
    SkipRequest,
    StatusChangeResponse,
)
from app.security import require_agent
from app.services.errors import NotFoundError, ServiceUnavailableError, StatusChangeError
from app.services.notifications import change_status, list_inbox

router = APIRouter(prefix="/notifications", tags=["notifications"])


async def run_status_change(
    agent_id: ObjectId,
    notification_id: str,
    new_status: str,
    skip_reason: str | None = None,
) -> StatusChangeResponse:
    # one place that turns service errors into HTTP codes for the three routes below
    try:
        return await change_status(agent_id, notification_id, new_status, skip_reason)
    except NotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except StatusChangeError as error:
        raise HTTPException(status_code=409, detail=str(error))
    except ServiceUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error))


@router.get("", response_model=list[NotificationPublic])
async def inbox(
    agent: Annotated[dict[str, Any], Depends(require_agent)],
    status: NotificationStatus = "sent",
) -> list[NotificationPublic]:
    try:
        return await list_inbox(agent["_id"], status)
    except ServiceUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error))


@router.post("/{notification_id}/seen", response_model=StatusChangeResponse)
async def mark_seen(
    notification_id: str,
    agent: Annotated[dict[str, Any], Depends(require_agent)],
) -> StatusChangeResponse:
    return await run_status_change(agent["_id"], notification_id, "seen")


@router.post("/{notification_id}/skip", response_model=StatusChangeResponse)
async def skip(
    notification_id: str,
    request: SkipRequest,
    agent: Annotated[dict[str, Any], Depends(require_agent)],
) -> StatusChangeResponse:
    return await run_status_change(agent["_id"], notification_id, "skipped", request.reason)


@router.post("/{notification_id}/not-relevant", response_model=StatusChangeResponse)
async def mark_not_relevant(
    notification_id: str,
    agent: Annotated[dict[str, Any], Depends(require_agent)],
) -> StatusChangeResponse:
    return await run_status_change(agent["_id"], notification_id, "not_relevant")
