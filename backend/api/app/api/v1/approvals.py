
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.permissions import get_current_user, require_roles
from app.models.user import User
from app.schemas.approval import (
    ApprovalWorkflowCreate,
    ApprovalWorkflowResponse,
    ApprovalDecisionCreate,
    ApprovalInstanceResponse,
    ApprovalPendingItem,
)
from app.services.approval import ApprovalService


router = APIRouter(prefix="/approvals", tags=["Approvals"])


@router.post(
    "/workflows",
    response_model=ApprovalWorkflowResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_workflow(
    payload: ApprovalWorkflowCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    try:
        return ApprovalService(db).create_workflow(
            organization_id=current_user.organization_id,
            payload=payload,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get(
    "/workflows",
    response_model=list[ApprovalWorkflowResponse],
)
def list_workflows(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    return ApprovalService(db).list_workflows(
        organization_id=current_user.organization_id,
    )


@router.get(
    "/workflows/{workflow_id}",
    response_model=ApprovalWorkflowResponse,
)
def get_workflow(
    workflow_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    try:
        return ApprovalService(db).get_workflow(
            workflow_id=workflow_id,
            organization_id=current_user.organization_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post(
    "/workflows/{workflow_id}/activate",
    response_model=ApprovalWorkflowResponse,
)
def activate_workflow(
    workflow_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    try:
        return ApprovalService(db).activate_workflow(
            workflow_id=workflow_id,
            organization_id=current_user.organization_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.get(
    "/pending",
    response_model=list[ApprovalPendingItem],
)
def list_pending_approvals(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApprovalService(db).list_pending(
        organization_id=current_user.organization_id,
        approver_id=current_user.id,
    )


@router.get(
    "/instances/{approval_instance_id}",
    response_model=ApprovalInstanceResponse,
)
def get_approval_instance(
    approval_instance_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = ApprovalService(db)

    try:
        instance = service.get_instance(
            approval_instance_id=approval_instance_id,
            organization_id=current_user.organization_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    authorized = (
        current_user.role == "admin"
        or instance.requester_id == current_user.id
        or any(
            assignment.approver_id == current_user.id
            for stage in instance.stages
            for assignment in stage.assignments
        )
    )

    if not authorized:
        raise HTTPException(
            status_code=403,
            detail="You are not authorized to view this approval instance.",
        )

    return instance


@router.post(
    "/instances/{approval_instance_id}/decision",
    response_model=ApprovalInstanceResponse,
)
def submit_approval_decision(
    approval_instance_id: UUID,
    payload: ApprovalDecisionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return ApprovalService(db).decide(
            approval_instance_id=approval_instance_id,
            organization_id=current_user.organization_id,
            approver_id=current_user.id,
            action=payload.action,
            comment=payload.comment,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

