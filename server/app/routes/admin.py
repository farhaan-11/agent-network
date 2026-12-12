from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from app.schemas.agent import AgentPublic
from app.schemas.post import RerouteResponse
from app.schemas.routing import RoutePreviewRequest, RoutePreviewResponse
from app.schemas.stats import PlatformStats
from app.security import require_admin
from app.services.agents import verify_agent
from app.services.errors import NotFoundError, ServiceUnavailableError, StatusChangeError
from app.services.posts import claim_failed_post
from app.services.routing import preview_routing, route_post
from app.services.stats import get_platform_stats

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@router.post("/agents/{agent_id}/verify", response_model=AgentPublic)
async def verify(agent_id: str) -> AgentPublic:
    try:
        return await verify_agent(agent_id)
    except NotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except ServiceUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error))


@router.post("/posts/{post_id}/reroute", status_code=202, response_model=RerouteResponse)
async def reroute(post_id: str, background_tasks: BackgroundTasks) -> RerouteResponse:
    try:
        await claim_failed_post(post_id)
    except NotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except StatusChangeError as error:
        raise HTTPException(status_code=409, detail=str(error))
    except ServiceUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error))
    background_tasks.add_task(route_post, post_id)
    return RerouteResponse(post_id=post_id, status="routing")


@router.get("/stats", response_model=PlatformStats)
async def stats() -> PlatformStats:
    try:
        return await get_platform_stats()
    except ServiceUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error))


@router.post("/route-preview", response_model=RoutePreviewResponse)
async def route_preview(request: RoutePreviewRequest) -> RoutePreviewResponse:
    try:
        return await preview_routing(request)
    except NotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except ServiceUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error))
