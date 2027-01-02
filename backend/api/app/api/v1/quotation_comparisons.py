from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.permissions import get_current_user
from app.models.user import User
from app.schemas.quotation_comparison import QuotationComparisonResponse
from app.services.quotation_comparison import QuotationComparisonService


router = APIRouter(
    prefix="/quotation-comparisons",
    tags=["Quotation Comparisons"],
)


@router.get(
    "/by-rfq/{rfq_id}",
    response_model=QuotationComparisonResponse,
)
def compare_rfq_quotations(
    rfq_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = QuotationComparisonService(db)

    try:
        return service.compare_quotations(
            rfq_id=rfq_id,
            organization_id=current_user.organization_id,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
