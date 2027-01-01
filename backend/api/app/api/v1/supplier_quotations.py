from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.permissions import get_current_user, require_roles
from app.models.user import User
from app.schemas.supplier_quotation import (
    SupplierQuotationCreate,
    SupplierQuotationDetailResponse,
    SupplierQuotationResponse,
    SupplierQuotationUpdate,
)
from app.services.supplier_quotation import SupplierQuotationService


router = APIRouter(
    prefix="/supplier-quotations",
    tags=["Supplier Quotations"],
)


@router.post(
    "",
    response_model=SupplierQuotationDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_supplier_quotation(
    payload: SupplierQuotationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "member")),
):
    service = SupplierQuotationService(db)

    try:
        return service.create_quotation(
            payload=payload,
            organization_id=current_user.organization_id,
            created_by_id=current_user.id,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.get("", response_model=list[SupplierQuotationResponse])
def list_supplier_quotations(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = SupplierQuotationService(db)

    return service.list_quotations(
        organization_id=current_user.organization_id,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/by-rfq/{rfq_id}",
    response_model=list[SupplierQuotationResponse],
)
def list_supplier_quotations_by_rfq(
    rfq_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = SupplierQuotationService(db)

    try:
        return service.list_by_rfq(
            rfq_id=rfq_id,
            organization_id=current_user.organization_id,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.get(
    "/{quotation_id}",
    response_model=SupplierQuotationDetailResponse,
)
def get_supplier_quotation(
    quotation_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = SupplierQuotationService(db)

    quotation = service.get_quotation(
        quotation_id=quotation_id,
        organization_id=current_user.organization_id,
    )

    if quotation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Supplier quotation not found",
        )

    return quotation


@router.patch(
    "/{quotation_id}",
    response_model=SupplierQuotationDetailResponse,
)
def update_supplier_quotation(
    quotation_id: UUID,
    payload: SupplierQuotationUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "member")),
):
    service = SupplierQuotationService(db)

    try:
        quotation = service.update_quotation(
            quotation_id=quotation_id,
            organization_id=current_user.organization_id,
            payload=payload,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    if quotation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Supplier quotation not found",
        )

    return quotation


@router.post(
    "/{quotation_id}/submit",
    response_model=SupplierQuotationDetailResponse,
)
def submit_supplier_quotation(
    quotation_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "member")),
):
    service = SupplierQuotationService(db)

    try:
        quotation = service.submit_quotation(
            quotation_id=quotation_id,
            organization_id=current_user.organization_id,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    if quotation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Supplier quotation not found",
        )

    return quotation
