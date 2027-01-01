
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.approval import (
    ApprovalWorkflow,
    ApprovalWorkflowStage,
    ApprovalWorkflowStageApprover,
)


class ApprovalRepository:
    def __init__(self, db: Session):
        self.db = db

    def create_workflow(
        self,
        organization_id: UUID,
        department_id: UUID | None,
        name: str,
        description: str | None,
        stages: list[dict],
    ) -> ApprovalWorkflow:
        workflow = ApprovalWorkflow(
            organization_id=organization_id,
            department_id=department_id,
            name=name,
            description=description,
            version=1,
            is_active=False,
        )

        self.db.add(workflow)
        self.db.flush()

        for stage_data in stages:
            stage = ApprovalWorkflowStage(
                workflow_id=workflow.id,
                name=stage_data["name"],
                sequence_order=stage_data["sequence_order"],
                approval_mode=stage_data["approval_mode"],
            )

            self.db.add(stage)
            self.db.flush()

            for approver_data in stage_data["approvers"]:
                self.db.add(
                    ApprovalWorkflowStageApprover(
                        stage_id=stage.id,
                        approver_id=approver_data["approver_id"],
                    )
                )

        self.db.flush()
        return self.get_workflow(
            workflow.id,
            organization_id,
        )

    def get_workflow(
        self,
        workflow_id: UUID,
        organization_id: UUID,
    ) -> ApprovalWorkflow | None:
        statement = (
            select(ApprovalWorkflow)
            .where(
                ApprovalWorkflow.id == workflow_id,
                ApprovalWorkflow.organization_id == organization_id,
            )
            .options(
                selectinload(ApprovalWorkflow.stages)
                .selectinload(ApprovalWorkflowStage.approvers)
            )
        )

        return self.db.scalar(statement)

    def list_workflows(
        self,
        organization_id: UUID,
    ) -> list[ApprovalWorkflow]:
        statement = (
            select(ApprovalWorkflow)
            .where(
                ApprovalWorkflow.organization_id == organization_id
            )
            .options(
                selectinload(ApprovalWorkflow.stages)
                .selectinload(ApprovalWorkflowStage.approvers)
            )
            .order_by(
                ApprovalWorkflow.created_at.desc()
            )
        )

        return list(self.db.scalars(statement).all())

    def get_active_workflow_for_scope(
        self,
        organization_id: UUID,
        department_id: UUID | None,
    ) -> ApprovalWorkflow | None:
        statement = select(ApprovalWorkflow).where(
            ApprovalWorkflow.organization_id == organization_id,
            ApprovalWorkflow.department_id == department_id,
            ApprovalWorkflow.is_active.is_(True),
        )

        return self.db.scalar(statement)
