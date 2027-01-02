from io import BytesIO
from pathlib import Path
from urllib.parse import quote
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.permissions import get_current_user, require_roles
from app.models.user import User
from app.schemas.invoice import InvoiceListResponse, InvoiceResponse
from app.services.invoice import InvoiceService


router = APIRouter(prefix="/invoices", tags=["Invoices"])


@router.post(
    "",
    response_model=InvoiceResponse,
    status_code=status.HTTP_201_CREATED,
)
def upload_invoice(
    vendor_id: UUID = Form(...),
    purchase_order_id: UUID | None = Form(None),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "member")),
):
    file_data = file.file.read()

    try:
        return InvoiceService(db).upload_invoice(
            organization_id=current_user.organization_id,
            vendor_id=vendor_id,
            uploaded_by_id=current_user.id,
            file_data=file_data,
            filename=file.filename or "",
            content_type=file.content_type or "",
            purchase_order_id=purchase_order_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Invoice upload failed.",
        ) from exc


@router.get("", response_model=InvoiceListResponse)
def list_invoices(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    invoices, total = InvoiceService(db).list_invoices(
        organization_id=current_user.organization_id,
        skip=skip,
        limit=limit,
    )
    return {
        "items": invoices,
        "total": total,
        "skip": skip,
        "limit": limit,
    }


@router.get("/{invoice_id}", response_model=InvoiceResponse)
def get_invoice(
    invoice_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return InvoiceService(db).get_invoice(
            invoice_id=invoice_id,
            organization_id=current_user.organization_id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{invoice_id}/extract", response_model=InvoiceResponse)
def extract_invoice(
    invoice_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "member")),
):
    try:
        return InvoiceService(db).extract_invoice(
            invoice_id=invoice_id,
            organization_id=current_user.organization_id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Invoice OCR extraction could not be completed.",
        ) from exc


@router.get("/{invoice_id}/file")
def download_invoice(
    invoice_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        file_data, invoice = InvoiceService(db).download_invoice(
            invoice_id=invoice_id,
            organization_id=current_user.organization_id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Invoice file could not be downloaded.",
        ) from exc

    filename = quote(Path(invoice.original_filename).name)
    return StreamingResponse(
        BytesIO(file_data),
        media_type=invoice.content_type,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{filename}"
        },
    )
