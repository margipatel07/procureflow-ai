from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.permissions import get_current_user
from app.models.user import User
from app.schemas.supplier_risk import SupplierRiskReportResponse
from app.services.supplier_risk import SupplierRiskService


router = APIRouter(
    prefix="/supplier-risk",
    tags=["Supplier Risk"],
)


@router.get(
    "",
    response_model=SupplierRiskReportResponse,
)
def get_supplier_risk_report(
    as_of_date: date | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = SupplierRiskService(db)

    return service.generate_report(
        organization_id=current_user.organization_id,
        as_of_date=as_of_date,
    )
