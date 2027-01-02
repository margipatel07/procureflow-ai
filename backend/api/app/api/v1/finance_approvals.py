from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.permissions import get_current_user, require_roles
from app.models.user import User
from app.schemas.finance_approval import (
    FinanceApprovalDecisionResponse,
    FinanceApprovalHistoryResponse,
    FinanceApprovalQueueResponse,
    FinanceApprovalResponse,
    FinanceDecisionInput,
)
from app.services.finance_approval import FinanceApprovalService


router = APIRouter(
    prefix="/finance-approvals",
    tags=["Finance Approval and Payment Readiness"],
)


@router.get(
    "/queue",
    response_model=FinanceApprovalQueueResponse,
)
def get_finance_queue(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "finance")),
):
    items, total = FinanceApprovalService(db).list_queue(
        organization_id=current_user.organization_id,
        skip=skip,
        limit=limit,
    )
    return {
        "items": items,
        "total": total,
        "skip": skip,
        "limit": limit,
    }


@router.post(
    "/invoices/{invoice_id}/approve",
    response_model=FinanceApprovalResponse,
)
def approve_invoice(
    invoice_id: UUID,
    payload: FinanceDecisionInput,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "finance")),
):
    try:
        return FinanceApprovalService(db).decide(
            invoice_id=invoice_id,
            organization_id=current_user.organization_id,
            reviewer_id=current_user.id,
            action="approved",
            remarks=payload.remarks,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post(
    "/invoices/{invoice_id}/reject",
    response_model=FinanceApprovalResponse,
)
def reject_invoice(
    invoice_id: UUID,
    payload: FinanceDecisionInput,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "finance")),
):
    try:
        return FinanceApprovalService(db).decide(
            invoice_id=invoice_id,
            organization_id=current_user.organization_id,
            reviewer_id=current_user.id,
            action="rejected",
            remarks=payload.remarks,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get(
    "/invoices/{invoice_id}/history",
    response_model=FinanceApprovalHistoryResponse,
)
def get_finance_history(
    invoice_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return FinanceApprovalService(db).get_history(
            invoice_id=invoice_id,
            organization_id=current_user.organization_id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
