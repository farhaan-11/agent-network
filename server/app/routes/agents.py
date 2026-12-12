from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException

from app.schemas.agent import AgentPublic, RegisterRequest, RegisterResponse
from app.security import require_agent
from app.services.agents import list_agents, register_agent, to_agent_public
from app.services.errors import AlreadyExistsError, ServiceUnavailableError

router = APIRouter(prefix="/agents", tags=["agents"])


@router.post("/register", status_code=201, response_model=RegisterResponse)
async def register(request: RegisterRequest) -> RegisterResponse:
    try:
        return await register_agent(request)
    except AlreadyExistsError as error:
        raise HTTPException(status_code=409, detail=str(error))
    except ServiceUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error))


@router.get("", response_model=list[AgentPublic])
async def get_agents() -> list[AgentPublic]:
    try:
        return await list_agents()
    except ServiceUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error))


@router.get("/me", response_model=AgentPublic)
async def get_me(agent: Annotated[dict[str, Any], Depends(require_agent)]) -> AgentPublic:
    return to_agent_public(agent)
