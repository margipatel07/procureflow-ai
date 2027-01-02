from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.permissions import get_current_user, require_roles
from app.models.invoice_item import InvoiceItem
from app.repositories.invoice import InvoiceRepository
from app.schemas.invoice import (
    InvoiceItemResponse,
    InvoiceItemsReplace,
    InvoiceItemsResponse,
)
from app.services.three_way_matching import ThreeWayMatchingService


router = APIRouter(prefix="/invoices", tags=["Invoice Items"])


@router.get(
    "/{invoice_id}/items",
    response_model=InvoiceItemsResponse,
)
def get_invoice_items(
    invoice_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    invoice = InvoiceRepository(db).get_by_id(
        invoice_id=invoice_id,
        organization_id=current_user.organization_id,
    )

    if invoice is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invoice not found.",
        )

    items = (
        db.query(InvoiceItem)
        .filter(InvoiceItem.invoice_id == invoice.id)
        .order_by(InvoiceItem.created_at.asc())
        .all()
    )

    return InvoiceItemsResponse(
        invoice_id=invoice.id,
        items=[InvoiceItemResponse.model_validate(item) for item in items],
        subtotal=invoice.subtotal or 0,
        tax_amount=invoice.tax_amount or 0,
        total_amount=invoice.total_amount or 0,
    )


@router.put(
    "/{invoice_id}/items",
    response_model=InvoiceItemsResponse,
)
def replace_invoice_items(
    invoice_id: UUID,
    payload: InvoiceItemsReplace,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("admin", "member")),
):
    service = ThreeWayMatchingService(db)

    try:
        invoice = service.replace_invoice_items(
            invoice_id=invoice_id,
            organization_id=current_user.organization_id,
            items=payload.items,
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

    items = (
        db.query(InvoiceItem)
        .filter(InvoiceItem.invoice_id == invoice.id)
        .order_by(InvoiceItem.created_at.asc())
        .all()
    )

    return InvoiceItemsResponse(
        invoice_id=invoice.id,
        items=[InvoiceItemResponse.model_validate(item) for item in items],
        subtotal=invoice.subtotal or 0,
        tax_amount=invoice.tax_amount or 0,
        total_amount=invoice.total_amount or 0,
    )
