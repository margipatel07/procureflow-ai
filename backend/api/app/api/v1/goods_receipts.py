from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.permissions import get_current_user, require_roles
from app.models.user import User
from app.schemas.goods_receipt import (
    GoodsReceiptCreate,
    GoodsReceiptDetailResponse,
    GoodsReceiptResponse,
    GoodsReceiptSummaryResponse,
)
from app.services.goods_receipt import GoodsReceiptService


router = APIRouter(
    prefix="/goods-receipts",
    tags=["Goods Receipts"],
)


@router.post(
    "",
    response_model=GoodsReceiptDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_goods_receipt(
    payload: GoodsReceiptCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "member")),
):
    service = GoodsReceiptService(db)
    try:
        return service.create_receipt(
            payload=payload,
            organization_id=current_user.organization_id,
            received_by_id=current_user.id,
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


@router.get("", response_model=list[GoodsReceiptDetailResponse])
def list_goods_receipts(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return GoodsReceiptService(db).list_receipts(
        organization_id=current_user.organization_id,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/purchase-orders/{purchase_order_id}/summary",
    response_model=GoodsReceiptSummaryResponse,
)
def get_purchase_order_receipt_summary(
    purchase_order_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    summary = GoodsReceiptService(db).get_purchase_order_summary(
        purchase_order_id=purchase_order_id,
        organization_id=current_user.organization_id,
    )
    if summary is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Purchase order not found.",
        )
    return summary


@router.get("/{receipt_id}", response_model=GoodsReceiptDetailResponse)
def get_goods_receipt(
    receipt_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    receipt = GoodsReceiptService(db).get_receipt(
        receipt_id=receipt_id,
        organization_id=current_user.organization_id,
    )
    if receipt is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Goods receipt not found.",
        )
    return receipt
