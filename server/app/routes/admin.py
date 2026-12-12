from fastapi import APIRouter, Depends, HTTPException

from app.schemas.routing import RoutePreviewRequest, RoutePreviewResponse
from app.security import require_admin
from app.services.errors import NotFoundError, ServiceUnavailableError
from app.services.routing import preview_routing

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@router.post("/route-preview", response_model=RoutePreviewResponse)
async def route_preview(request: RoutePreviewRequest) -> RoutePreviewResponse:
    try:
        return await preview_routing(request)
    except NotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except ServiceUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error))
