from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.permissions import get_current_user, require_roles
from app.models.user import User
from app.schemas.rfq import (
    RFQCreate,
    RFQDetailResponse,
    RFQResponse,
    RFQUpdate,
    RFQVendorCreate,
    RFQVendorResponse,
)
from app.services.rfq import RFQService


router = APIRouter(prefix="/rfqs", tags=["RFQs"])


@router.post(
    "",
    response_model=RFQDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_rfq(
    payload: RFQCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    service = RFQService(db)

    try:
        return service.create_rfq(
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


@router.get("", response_model=list[RFQResponse])
def list_rfqs(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = RFQService(db)

    return service.list_rfqs(
        organization_id=current_user.organization_id,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/by-requisition/{requisition_id}",
    response_model=list[RFQResponse],
)
def list_rfqs_by_requisition(
    requisition_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = RFQService(db)

    return service.list_by_requisition(
        requisition_id=requisition_id,
        organization_id=current_user.organization_id,
    )


@router.get("/{rfq_id}", response_model=RFQDetailResponse)
def get_rfq(
    rfq_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = RFQService(db)

    rfq = service.get_rfq(
        rfq_id=rfq_id,
        organization_id=current_user.organization_id,
    )

    if rfq is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="RFQ not found",
        )

    return rfq


@router.patch("/{rfq_id}", response_model=RFQDetailResponse)
def update_rfq(
    rfq_id: UUID,
    payload: RFQUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    service = RFQService(db)

    try:
        rfq = service.update_rfq(
            rfq_id=rfq_id,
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

    if rfq is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="RFQ not found",
        )

    return rfq


@router.post(
    "/{rfq_id}/vendors",
    response_model=list[RFQVendorResponse],
    status_code=status.HTTP_201_CREATED,
)
def add_rfq_vendors(
    rfq_id: UUID,
    payload: RFQVendorCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    service = RFQService(db)

    try:
        result = service.add_vendors(
            rfq_id=rfq_id,
            organization_id=current_user.organization_id,
            vendor_ids=payload.vendor_ids,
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

    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="RFQ not found",
        )

    return result


@router.get(
    "/{rfq_id}/vendors",
    response_model=list[RFQVendorResponse],
)
def get_rfq_vendors(
    rfq_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = RFQService(db)

    result = service.get_vendor_invitations(
        rfq_id=rfq_id,
        organization_id=current_user.organization_id,
    )

    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="RFQ not found",
        )

    return result


@router.post("/{rfq_id}/publish", response_model=RFQDetailResponse)
def publish_rfq(
    rfq_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    service = RFQService(db)

    try:
        rfq = service.publish_rfq(
            rfq_id=rfq_id,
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

    if rfq is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="RFQ not found",
        )

    return rfq


@router.post("/{rfq_id}/close", response_model=RFQDetailResponse)
def close_rfq(
    rfq_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    service = RFQService(db)

    try:
        rfq = service.close_rfq(
            rfq_id=rfq_id,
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

    if rfq is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="RFQ not found",
        )

    return rfq


@router.post("/{rfq_id}/cancel", response_model=RFQDetailResponse)
def cancel_rfq(
    rfq_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    service = RFQService(db)

    try:
        rfq = service.cancel_rfq(
            rfq_id=rfq_id,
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

    if rfq is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="RFQ not found",
        )

    return rfq
