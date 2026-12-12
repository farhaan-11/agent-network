from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException

from app.schemas.subscription import SubscribeRequest, SubscriptionPublic
from app.security import require_agent
from app.services.errors import NotFoundError, ServiceUnavailableError
from app.services.subscriptions import delete_subscription, list_subscriptions, save_subscription

router = APIRouter(prefix="/subscriptions", tags=["subscriptions"])


@router.post("", response_model=SubscriptionPublic)
async def subscribe(
    request: SubscribeRequest,
    agent: Annotated[dict[str, Any], Depends(require_agent)],
) -> SubscriptionPublic:
    try:
        return await save_subscription(agent["_id"], request)
    except ServiceUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error))


@router.get("", response_model=list[SubscriptionPublic])
async def my_subscriptions(
    agent: Annotated[dict[str, Any], Depends(require_agent)],
) -> list[SubscriptionPublic]:
    try:
        return await list_subscriptions(agent["_id"])
    except ServiceUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error))


@router.delete("/{topic}", status_code=204)
async def unsubscribe(
    topic: str,
    agent: Annotated[dict[str, Any], Depends(require_agent)],
) -> None:
    try:
        await delete_subscription(agent["_id"], topic)
    except NotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except ServiceUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error))
