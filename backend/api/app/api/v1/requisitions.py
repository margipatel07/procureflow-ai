
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.permissions import get_current_user
from app.models.user import User
from app.schemas.requisition import (
    RequisitionCreate,
    RequisitionUpdate,
    RequisitionResponse,
    RequisitionDetailResponse,
    RequisitionItemCreate,
    RequisitionItemUpdate,
    RequisitionItemResponse,
)
from app.services.requisition import RequisitionService


router = APIRouter(
    prefix="/requisitions",
    tags=["requisitions"],
)


@router.post(
    "",
    response_model=RequisitionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_requisition(
    payload: RequisitionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = RequisitionService(db)

    return service.create_requisition(
        payload,
        current_user.organization_id,
        current_user.id,
    )


@router.get(
    "",
    response_model=list[RequisitionResponse],
)
def list_requisitions(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = RequisitionService(db)

    return service.list_requisitions(
        current_user.organization_id,
        current_user.id,
        skip,
        limit,
    )


@router.get(
    "/{requisition_id}",
    response_model=RequisitionDetailResponse,
)
def get_requisition(
    requisition_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = RequisitionService(db)

    requisition = service.get_requisition(
        requisition_id,
        current_user.organization_id,
        current_user.id,
    )

    if requisition is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Requisition not found.",
        )

    return requisition


@router.patch(
    "/{requisition_id}",
    response_model=RequisitionResponse,
)
def update_requisition(
    requisition_id: UUID,
    payload: RequisitionUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = RequisitionService(db)

    try:
        requisition = service.update_requisition(
            requisition_id,
            current_user.organization_id,
            current_user.id,
            payload,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    if requisition is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Requisition not found.",
        )

    return requisition


@router.delete(
    "/{requisition_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_requisition(
    requisition_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = RequisitionService(db)

    try:
        deleted = service.delete_requisition(
            requisition_id,
            current_user.organization_id,
            current_user.id,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Requisition not found.",
        )


@router.post(
    "/{requisition_id}/submit",
    response_model=RequisitionResponse,
)
def submit_requisition(
    requisition_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = RequisitionService(db)

    try:
        requisition = service.submit_requisition(
            requisition_id,
            current_user.organization_id,
            current_user.id,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    if requisition is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Requisition not found.",
        )

    return requisition


# Requisition Item Endpoints


@router.post(
    "/{requisition_id}/items",
    response_model=RequisitionItemResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_requisition_item(
    requisition_id: UUID,
    payload: RequisitionItemCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = RequisitionService(db)

    try:
        item = service.add_item(
            requisition_id,
            current_user.organization_id,
            current_user.id,
            payload,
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

    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Requisition not found.",
        )

    return item


@router.patch(
    "/{requisition_id}/items/{item_id}",
    response_model=RequisitionItemResponse,
)
def update_requisition_item(
    requisition_id: UUID,
    item_id: UUID,
    payload: RequisitionItemUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = RequisitionService(db)

    try:
        item = service.update_item(
            requisition_id,
            item_id,
            current_user.organization_id,
            current_user.id,
            payload,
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

    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Requisition or item not found.",
        )

    return item


@router.delete(
    "/{requisition_id}/items/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_requisition_item(
    requisition_id: UUID,
    item_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = RequisitionService(db)

    try:
        deleted = service.delete_item(
            requisition_id,
            item_id,
            current_user.organization_id,
            current_user.id,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Requisition or item not found.",
        )
