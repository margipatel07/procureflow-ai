from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.permissions import get_current_user
from app.integrations.ai.base import AIProviderError
from app.schemas.ai_copilot import (
    AICopilotAskRequest,
    AICopilotAskResponse,
)
from app.services.ai_copilot import AICopilotService


router = APIRouter(
    prefix="/ai-copilot",
    tags=["AI Procurement Copilot"],
)


@router.post(
    "/ask",
    response_model=AICopilotAskResponse,
)
def ask_copilot(
    payload: AICopilotAskRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    service = AICopilotService(db)

    try:
        answer = service.ask(
            organization_id=current_user.organization_id,
            user_id=current_user.id,
            role=current_user.role,
            question=payload.question,
        )

        return AICopilotAskResponse(answer=answer)

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    except AIProviderError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI service is temporarily unavailable.",
        ) from None