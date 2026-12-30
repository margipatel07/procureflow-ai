
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.permissions import get_current_user
from app.models.user import User
from app.schemas.catalogue import (
    CatalogueItemCreate,
    CatalogueItemResponse,
    CatalogueItemUpdate,
    VendorCatalogueItemCreate,
    VendorCatalogueItemResponse,
    VendorCatalogueItemUpdate,
)
from app.services.catalogue import CatalogueService


router = APIRouter(prefix="/catalogue", tags=["catalogue"])


@router.post(
    "",
    response_model=CatalogueItemResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_catalogue_item(
    payload: CatalogueItemCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = CatalogueService(db)

    try:
        return service.create_item(
            payload,
            current_user.organization_id,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.get("", response_model=list[CatalogueItemResponse])
def list_catalogue_items(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = CatalogueService(db)

    return service.list_items(
        current_user.organization_id,
        skip,
        limit,
    )


@router.get("/{item_id}", response_model=CatalogueItemResponse)
def get_catalogue_item(
    item_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = CatalogueService(db)

    item = service.get_item(
        item_id,
        current_user.organization_id,
    )

    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Catalogue item not found.",
        )

    return item


@router.patch("/{item_id}", response_model=CatalogueItemResponse)
def update_catalogue_item(
    item_id: UUID,
    payload: CatalogueItemUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = CatalogueService(db)

    try:
        item = service.update_item(
            item_id,
            current_user.organization_id,
            payload,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Catalogue item not found.",
        )

    return item


@router.post(
    "/{item_id}/offerings",
    response_model=VendorCatalogueItemResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_vendor_offering(
    item_id: UUID,
    payload: VendorCatalogueItemCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = CatalogueService(db)

    try:
        return service.create_offering(
            item_id,
            current_user.organization_id,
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


@router.get(
    "/{item_id}/offerings",
    response_model=list[VendorCatalogueItemResponse],
)
def list_vendor_offerings(
    item_id: UUID,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = CatalogueService(db)

    offerings = service.list_offerings(
        item_id,
        current_user.organization_id,
        skip,
        limit,
    )

    if offerings is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Catalogue item not found.",
        )

    return offerings


@router.patch(
    "/offerings/{offering_id}",
    response_model=VendorCatalogueItemResponse,
)
def update_vendor_offering(
    offering_id: UUID,
    payload: VendorCatalogueItemUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = CatalogueService(db)

    offering = service.update_offering(
        offering_id,
        current_user.organization_id,
        payload,
    )

    if offering is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Supplier offering not found.",
        )

    return offering
