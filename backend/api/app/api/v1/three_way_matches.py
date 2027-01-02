from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.permissions import get_current_user, require_roles
from app.models.three_way_match import ThreeWayMatch
from app.schemas.three_way_match import (
    ThreeWayMatchListResponse,
    ThreeWayMatchResponse,
)
from app.services.three_way_matching import ThreeWayMatchingService


router = APIRouter(prefix="/three-way-matches", tags=["Three-Way Matching"])


@router.post(
    "/invoices/{invoice_id}/run",
    response_model=ThreeWayMatchResponse,
)
def run_three_way_match(
    invoice_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("admin", "member")),
):
    service = ThreeWayMatchingService(db)

    try:
        return service.run_match(
            invoice_id=invoice_id,
            organization_id=current_user.organization_id,
            matched_by_id=current_user.id,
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
    "",
    response_model=ThreeWayMatchListResponse,
)
def list_three_way_matches(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    query = db.query(ThreeWayMatch).filter(
        ThreeWayMatch.organization_id == current_user.organization_id
    )

    total = query.count()

    matches = (
        query.order_by(ThreeWayMatch.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    return ThreeWayMatchListResponse(
        items=matches,
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/{match_id}",
    response_model=ThreeWayMatchResponse,
)
def get_three_way_match(
    match_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    match = (
        db.query(ThreeWayMatch)
        .filter(
            ThreeWayMatch.id == match_id,
            ThreeWayMatch.organization_id == current_user.organization_id,
        )
        .first()
    )

    if match is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Three-way match not found.",
        )

    return match
