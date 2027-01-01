
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.approval import (
    ApprovalAssignment,
    ApprovalDecision,
    ApprovalInstance,
    ApprovalStageInstance,
    ApprovalWorkflow,
)
from app.models.budget import (
    Budget,
    BudgetCategoryAllocation,
    BudgetReservation,
)
from app.models.department import Department
from app.models.requisition import Requisition
from app.models.user import User
from app.repositories.approval import ApprovalRepository


class ApprovalService:
    def __init__(self, db: Session):
        self.db = db
        self.repository = ApprovalRepository(db)

    def create_workflow(
        self,
        organization_id: UUID,
        payload,
    ) -> ApprovalWorkflow:
        try:
            if payload.department_id is not None:
                department = self.db.scalar(
                    select(Department).where(
                        Department.id == payload.department_id,
                        Department.organization_id == organization_id,
                        Department.is_active.is_(True),
                    )
                )

                if department is None:
                    raise ValueError("Department not found or inactive.")

            approver_ids = {
                approver.approver_id
                for stage in payload.stages
                for approver in stage.approvers
            }

            users = list(
                self.db.scalars(
                    select(User).where(
                        User.id.in_(approver_ids),
                        User.organization_id == organization_id,
                        User.is_active.is_(True),
                    )
                ).all()
            )

            if {user.id for user in users} != approver_ids:
                raise ValueError(
                    "Every approver must be an active user "
                    "in the same organization."
                )

            stages = [
                {
                    "name": stage.name,
                    "sequence_order": stage.sequence_order,
                    "approval_mode": stage.approval_mode,
                    "approvers": [
                        {"approver_id": approver.approver_id}
                        for approver in stage.approvers
                    ],
                }
                for stage in payload.stages
            ]

            workflow = self.repository.create_workflow(
                organization_id=organization_id,
                department_id=payload.department_id,
                name=payload.name,
                description=payload.description,
                stages=stages,
            )

            self.db.commit()
            return workflow

        except Exception:
            self.db.rollback()
            raise

    def list_workflows(
        self,
        organization_id: UUID,
    ) -> list[ApprovalWorkflow]:
        return self.repository.list_workflows(organization_id)

    def get_workflow(
        self,
        workflow_id: UUID,
        organization_id: UUID,
    ) -> ApprovalWorkflow:
        workflow = self.repository.get_workflow(
            workflow_id,
            organization_id,
        )

        if workflow is None:
            raise ValueError("Approval workflow not found.")

        return workflow

    def activate_workflow(
        self,
        workflow_id: UUID,
        organization_id: UUID,
    ) -> ApprovalWorkflow:
        try:
            workflow = self.repository.get_workflow(
                workflow_id,
                organization_id,
            )

            if workflow is None:
                raise ValueError("Approval workflow not found.")

            if not workflow.stages:
                raise ValueError(
                    "A workflow must contain at least one stage."
                )

            for stage in workflow.stages:
                if not stage.approvers:
                    raise ValueError(
                        f"Stage '{stage.name}' has no approvers."
                    )

                approver_ids = {
                    item.approver_id for item in stage.approvers
                }

                active_ids = set(
                    self.db.scalars(
                        select(User.id).where(
                            User.id.in_(approver_ids),
                            User.organization_id == organization_id,
                            User.is_active.is_(True),
                        )
                    ).all()
                )

                if active_ids != approver_ids:
                    raise ValueError(
                        f"Every approver in stage '{stage.name}' "
                        "must be active and belong to this organization."
                    )

            existing = self.repository.get_active_workflow_for_scope(
                organization_id,
                workflow.department_id,
            )

            if existing is not None and existing.id != workflow.id:
                raise ValueError(
                    "Another active workflow already exists "
                    "for this department or organization scope."
                )

            workflow.is_active = True
            self.db.commit()

            return self.repository.get_workflow(
                workflow.id,
                organization_id,
            )

        except Exception:
            self.db.rollback()
            raise

    def decide(
        self,
        approval_instance_id: UUID,
        organization_id: UUID,
        approver_id: UUID,
        action: str,
        comment: str | None = None,
    ) -> ApprovalInstance:
        """
        Record an approval decision and advance or complete the workflow.

        The decision, requisition update, and budget release are committed
        together in one database transaction.
        """
        try:
            instance = self.db.scalar(
                select(ApprovalInstance)
                .where(
                    ApprovalInstance.id == approval_instance_id,
                    ApprovalInstance.organization_id == organization_id,
                )
                .with_for_update()
            )

            if instance is None:
                raise ValueError("Approval instance not found.")

            if instance.status != "pending":
                raise ValueError(
                    "This approval workflow is no longer pending."
                )

            requisition = self.db.scalar(
                select(Requisition)
                .where(
                    Requisition.id == instance.requisition_id,
                    Requisition.organization_id == organization_id,
                )
                .with_for_update()
            )

            if requisition is None:
                raise ValueError("Requisition not found.")

            if requisition.requester_id == approver_id:
                raise ValueError("Self-approval is not allowed.")

            approver = self.db.scalar(
                select(User).where(
                    User.id == approver_id,
                    User.organization_id == organization_id,
                    User.is_active.is_(True),
                )
            )

            if approver is None:
                raise ValueError(
                    "Active approver not found in this organization."
                )

            stage = self.db.scalar(
                select(ApprovalStageInstance)
                .where(
                    ApprovalStageInstance.approval_instance_id == instance.id,
                    ApprovalStageInstance.sequence_order
                    == instance.current_stage_order,
                )
                .options(
                    selectinload(ApprovalStageInstance.assignments)
                )
                .with_for_update()
            )

            if stage is None or stage.status != "pending":
                raise ValueError(
                    "The current approval stage is not pending."
                )

            assignment = self.db.scalar(
                select(ApprovalAssignment)
                .where(
                    ApprovalAssignment.stage_instance_id == stage.id,
                    ApprovalAssignment.approver_id == approver_id,
                )
                .with_for_update()
            )

            if assignment is None:
                raise ValueError(
                    "You are not assigned to this approval stage."
                )

            if assignment.status != "pending":
                raise ValueError(
                    "You have already submitted a decision."
                )

            if action not in {"approved", "rejected"}:
                raise ValueError("Invalid approval action.")

            now = datetime.now(timezone.utc)

            decision = ApprovalDecision(
                approval_instance_id=instance.id,
                stage_instance_id=stage.id,
                assignment_id=assignment.id,
                approver_id=approver_id,
                action=action,
                comment=comment,
                decided_at=now,
            )
            self.db.add(decision)

            assignment.status = action

            if action == "rejected":
                stage.status = "rejected"
                stage.completed_at = now
                instance.status = "rejected"
                instance.completed_at = now
                requisition.status = "rejected"

                self._release_budget_reservations(requisition.id, now)

            else:
                assignments = stage.assignments

                if stage.approval_mode == "any":
                    stage_completed = True
                else:
                    stage_completed = all(
                        item.status == "approved"
                        for item in assignments
                    )

                if stage_completed:
                    stage.status = "approved"
                    stage.completed_at = now

                    next_stage = self.db.scalar(
                        select(ApprovalStageInstance)
                        .where(
                            ApprovalStageInstance.approval_instance_id
                            == instance.id,
                            ApprovalStageInstance.sequence_order
                            > stage.sequence_order,
                        )
                        .order_by(ApprovalStageInstance.sequence_order)
                        .limit(1)
                    )

                    if next_stage is not None:
                        instance.current_stage_order = (
                            next_stage.sequence_order
                        )
                    else:
                        instance.status = "approved"
                        instance.completed_at = now
                        requisition.status = "approved"

            self.db.commit()

            return self.get_instance(
                approval_instance_id=instance.id,
                organization_id=organization_id,
            )

        except Exception:
            self.db.rollback()
            raise

    def _release_budget_reservations(
        self,
        requisition_id: UUID,
        released_at: datetime,
    ) -> None:
        """
        Release every outstanding reservation for a rejected requisition.

        Consumed and already released reservations are never modified.
        """
        reservations = self.db.scalars(
            select(BudgetReservation)
            .where(
                BudgetReservation.requisition_id == requisition_id,
                BudgetReservation.status == "reserved",
            )
            .order_by(BudgetReservation.budget_id)
            .with_for_update()
        ).all()

        for reservation in reservations:
            budget = self.db.scalar(
                select(Budget)
                .where(Budget.id == reservation.budget_id)
                .with_for_update()
            )

            if budget is None:
                raise ValueError(
                    "Budget linked to a reservation could not be found."
                )

            amount = Decimal(str(reservation.amount))
            current_reserved = Decimal(str(budget.total_reserved))

            if current_reserved < amount:
                raise ValueError(
                    "Budget reservation balance is inconsistent."
                )

            budget.total_reserved = current_reserved - amount

            if reservation.category_allocation_id is not None:
                allocation = self.db.scalar(
                    select(BudgetCategoryAllocation)
                    .where(
                        BudgetCategoryAllocation.id
                        == reservation.category_allocation_id
                    )
                    .with_for_update()
                )

                if allocation is None:
                    raise ValueError(
                        "Category allocation linked to a reservation "
                        "could not be found."
                    )

                category_reserved = Decimal(
                    str(allocation.reserved_amount)
                )

                if category_reserved < amount:
                    raise ValueError(
                        "Category reservation balance is inconsistent."
                    )

                allocation.reserved_amount = category_reserved - amount

            reservation.status = "released"
            reservation.released_at = released_at

    def get_instance(
        self,
        approval_instance_id: UUID,
        organization_id: UUID,
    ) -> ApprovalInstance:
        instance = self.db.scalar(
            select(ApprovalInstance)
            .where(
                ApprovalInstance.id == approval_instance_id,
                ApprovalInstance.organization_id == organization_id,
            )
            .options(
                selectinload(ApprovalInstance.stages).selectinload(
                    ApprovalStageInstance.assignments
                )
            )
        )

        if instance is None:
            raise ValueError("Approval instance not found.")

        return instance

    def list_pending(
        self,
        organization_id: UUID,
        approver_id: UUID,
    ) -> list[dict]:
        rows = self.db.execute(
            select(
                ApprovalInstance,
                Requisition,
                ApprovalStageInstance,
                ApprovalAssignment,
            )
            .join(
                Requisition,
                Requisition.id == ApprovalInstance.requisition_id,
            )
            .join(
                ApprovalStageInstance,
                ApprovalStageInstance.approval_instance_id
                == ApprovalInstance.id,
            )
            .join(
                ApprovalAssignment,
                ApprovalAssignment.stage_instance_id
                == ApprovalStageInstance.id,
            )
            .where(
                ApprovalInstance.organization_id == organization_id,
                ApprovalInstance.status == "pending",
                ApprovalStageInstance.status == "pending",
                ApprovalStageInstance.sequence_order
                == ApprovalInstance.current_stage_order,
                ApprovalAssignment.approver_id == approver_id,
                ApprovalAssignment.status == "pending",
            )
            .order_by(ApprovalAssignment.created_at)
        ).all()

        return [
            {
                "approval_instance_id": instance.id,
                "requisition_id": requisition.id,
                "requisition_number": requisition.requisition_number,
                "requisition_title": requisition.title,
                "requester_id": instance.requester_id,
                "current_stage": stage.name,
                "assigned_at": assignment.created_at,
            }
            for instance, requisition, stage, assignment in rows
        ]
