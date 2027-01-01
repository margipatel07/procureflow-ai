
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.approval import (
    ApprovalAssignment,
    ApprovalInstance,
    ApprovalStageInstance,
    ApprovalWorkflow,
    ApprovalWorkflowStage,
)
from app.models.user import User


def create_approval_instance(
    db: Session,
    organization_id: UUID,
    requisition_id: UUID,
    requester_id: UUID,
    department_id: UUID,
) -> ApprovalInstance:
    """
    Create an approval instance and snapshot workflow stages
    and their assigned approvers.

    Does not commit. The caller manages the transaction.
    """

    workflows = db.scalars(
        select(ApprovalWorkflow)
        .where(
            ApprovalWorkflow.organization_id == organization_id,
            ApprovalWorkflow.is_active.is_(True),
            (
                (ApprovalWorkflow.department_id == department_id)
                | (ApprovalWorkflow.department_id.is_(None))
            ),
        )
        .options(
            selectinload(ApprovalWorkflow.stages)
            .selectinload(ApprovalWorkflowStage.approvers)
        )
    ).all()

    # Prefer department-specific workflow.
    workflow = next(
        (
            item
            for item in workflows
            if item.department_id == department_id
        ),
        None,
    )

    # Fall back to organization-wide workflow.
    if workflow is None:
        workflow = next(
            (
                item
                for item in workflows
                if item.department_id is None
            ),
            None,
        )

    if workflow is None:
        raise ValueError(
            "No active approval workflow is configured "
            "for this department or organization."
        )

    stages = sorted(
        workflow.stages,
        key=lambda stage: stage.sequence_order,
    )

    if not stages:
        raise ValueError(
            "The active approval workflow has no stages."
        )

    approver_ids = {
        approver.approver_id
        for stage in stages
        for approver in stage.approvers
    }

    if not approver_ids:
        raise ValueError(
            "The active approval workflow has no assigned approvers."
        )

    active_users = db.scalars(
        select(User).where(
            User.id.in_(approver_ids),
            User.organization_id == organization_id,
            User.is_active.is_(True),
        )
    ).all()

    active_user_ids = {user.id for user in active_users}

    if active_user_ids != approver_ids:
        raise ValueError(
            "The approval workflow contains an inactive "
            "or invalid approver."
        )

    for stage in stages:
        if not stage.approvers:
            raise ValueError(
                f"Approval stage '{stage.name}' has no approvers."
            )

    approval_instance = ApprovalInstance(
        organization_id=organization_id,
        requisition_id=requisition_id,
        requester_id=requester_id,
        workflow_id=workflow.id,
        workflow_version=workflow.version,
        current_stage_order=stages[0].sequence_order,
        status="pending",
        started_at=datetime.now(timezone.utc),
    )

    db.add(approval_instance)
    db.flush()

    for stage in stages:
        stage_instance = ApprovalStageInstance(
            approval_instance_id=approval_instance.id,
            source_stage_id=stage.id,
            name=stage.name,
            sequence_order=stage.sequence_order,
            approval_mode=stage.approval_mode,
            status="pending",
        )

        db.add(stage_instance)
        db.flush()

        for configured_approver in stage.approvers:
            assignment = ApprovalAssignment(
                stage_instance_id=stage_instance.id,
                approver_id=configured_approver.approver_id,
                status="pending",
            )
            db.add(assignment)

    db.flush()

    return approval_instance
