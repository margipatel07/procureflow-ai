
import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


class ApprovalWorkflow(Base):
    __tablename__ = "approval_workflows"

    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "name",
            "version",
            name="uq_approval_workflow_org_name_version",
        ),
        CheckConstraint(
            "version > 0",
            name="ck_approval_workflow_positive_version",
        ),
        Index(
            "ix_approval_workflows_org_active",
            "organization_id",
            "is_active",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    department_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("departments.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default="1",
    )

    is_active: Mapped[bool] = mapped_column(
        nullable=False,
        default=False,
        server_default="false",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    stages: Mapped[list["ApprovalWorkflowStage"]] = relationship(
        back_populates="workflow",
        cascade="all, delete-orphan",
        order_by="ApprovalWorkflowStage.sequence_order",
    )


class ApprovalWorkflowStage(Base):
    __tablename__ = "approval_workflow_stages"

    __table_args__ = (
        UniqueConstraint(
            "workflow_id",
            "sequence_order",
            name="uq_approval_workflow_stage_sequence",
        ),
        CheckConstraint(
            "sequence_order > 0",
            name="ck_approval_workflow_stage_positive_order",
        ),
        CheckConstraint(
            "approval_mode IN ('any', 'all')",
            name="ck_approval_workflow_stage_mode",
        ),
        Index(
            "ix_approval_workflow_stages_workflow",
            "workflow_id",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    workflow_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("approval_workflows.id", ondelete="CASCADE"),
        nullable=False,
    )

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    sequence_order: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    approval_mode: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
        default="all",
        server_default="all",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    workflow: Mapped["ApprovalWorkflow"] = relationship(
        back_populates="stages",
    )

    approvers: Mapped[list["ApprovalWorkflowStageApprover"]] = relationship(
        back_populates="stage",
        cascade="all, delete-orphan",
    )


class ApprovalWorkflowStageApprover(Base):
    __tablename__ = "approval_workflow_stage_approvers"

    __table_args__ = (
        UniqueConstraint(
            "stage_id",
            "approver_id",
            name="uq_approval_workflow_stage_approver",
        ),
        Index(
            "ix_approval_workflow_stage_approvers_user",
            "approver_id",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    stage_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("approval_workflow_stages.id", ondelete="CASCADE"),
        nullable=False,
    )

    approver_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    stage: Mapped["ApprovalWorkflowStage"] = relationship(
        back_populates="approvers",
    )


class ApprovalInstance(Base):
    __tablename__ = "approval_instances"

    __table_args__ = (
        UniqueConstraint(
            "requisition_id",
            name="uq_approval_instance_requisition",
        ),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'cancelled')",
            name="ck_approval_instance_status",
        ),
        CheckConstraint(
            "current_stage_order >= 1",
            name="ck_approval_instance_stage_order",
        ),
        Index(
            "ix_approval_instances_org_status",
            "organization_id",
            "status",
        ),
        Index(
            "ix_approval_instances_requester",
            "requester_id",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )

    requisition_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("requisitions.id", ondelete="RESTRICT"),
        nullable=False,
    )

    workflow_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("approval_workflows.id", ondelete="RESTRICT"),
        nullable=False,
    )

    requester_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    workflow_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    current_stage_order: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default="1",
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
        server_default="pending",
    )

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    stages: Mapped[list["ApprovalStageInstance"]] = relationship(
        back_populates="approval_instance",
        cascade="all, delete-orphan",
        order_by="ApprovalStageInstance.sequence_order",
    )

    decisions: Mapped[list["ApprovalDecision"]] = relationship(
        back_populates="approval_instance",
        foreign_keys="ApprovalDecision.approval_instance_id",
    )


class ApprovalStageInstance(Base):
    __tablename__ = "approval_stage_instances"

    __table_args__ = (
        UniqueConstraint(
            "approval_instance_id",
            "sequence_order",
            name="uq_approval_instance_stage_sequence",
        ),
        CheckConstraint(
            "sequence_order > 0",
            name="ck_approval_instance_stage_order",
        ),
        CheckConstraint(
            "approval_mode IN ('any', 'all')",
            name="ck_approval_instance_stage_mode",
        ),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'skipped')",
            name="ck_approval_instance_stage_status",
        ),
        Index(
            "ix_approval_stage_instances_instance_status",
            "approval_instance_id",
            "status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    approval_instance_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("approval_instances.id", ondelete="CASCADE"),
        nullable=False,
    )

    source_stage_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("approval_workflow_stages.id", ondelete="SET NULL"),
        nullable=True,
    )

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    sequence_order: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    approval_mode: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
        server_default="pending",
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    approval_instance: Mapped["ApprovalInstance"] = relationship(
        back_populates="stages",
    )

    assignments: Mapped[list["ApprovalAssignment"]] = relationship(
        back_populates="stage_instance",
        cascade="all, delete-orphan",
    )

    decisions: Mapped[list["ApprovalDecision"]] = relationship(
        back_populates="stage_instance",
        foreign_keys="ApprovalDecision.stage_instance_id",
    )


class ApprovalAssignment(Base):
    __tablename__ = "approval_assignments"

    __table_args__ = (
        UniqueConstraint(
            "stage_instance_id",
            "approver_id",
            name="uq_approval_assignment_stage_approver",
        ),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')",
            name="ck_approval_assignment_status",
        ),
        Index(
            "ix_approval_assignments_approver_status",
            "approver_id",
            "status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    stage_instance_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("approval_stage_instances.id", ondelete="CASCADE"),
        nullable=False,
    )

    approver_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
        server_default="pending",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    stage_instance: Mapped["ApprovalStageInstance"] = relationship(
        back_populates="assignments",
    )

    decisions: Mapped[list["ApprovalDecision"]] = relationship(
        back_populates="assignment",
        foreign_keys="ApprovalDecision.assignment_id",
    )


class ApprovalDecision(Base):
    __tablename__ = "approval_decisions"

    __table_args__ = (
        UniqueConstraint(
            "assignment_id",
            name="uq_approval_decision_assignment",
        ),
        CheckConstraint(
            "action IN ('approved', 'rejected')",
            name="ck_approval_decision_action",
        ),
        Index(
            "ix_approval_decisions_instance",
            "approval_instance_id",
        ),
        Index(
            "ix_approval_decisions_approver",
            "approver_id",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    approval_instance_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("approval_instances.id", ondelete="RESTRICT"),
        nullable=False,
    )

    stage_instance_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("approval_stage_instances.id", ondelete="RESTRICT"),
        nullable=False,
    )

    assignment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("approval_assignments.id", ondelete="RESTRICT"),
        nullable=False,
    )

    approver_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    action: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    comment: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    decided_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    approval_instance: Mapped["ApprovalInstance"] = relationship(
        back_populates="decisions",
        foreign_keys=[approval_instance_id],
    )

    stage_instance: Mapped["ApprovalStageInstance"] = relationship(
        back_populates="decisions",
        foreign_keys=[stage_instance_id],
    )

    assignment: Mapped["ApprovalAssignment"] = relationship(
        back_populates="decisions",
        foreign_keys=[assignment_id],
    )
