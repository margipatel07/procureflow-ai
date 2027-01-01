
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


ApprovalMode = Literal["any", "all"]

ApprovalStatus = Literal[
    "pending",
    "approved",
    "rejected",
    "cancelled",
]

ApprovalStageStatus = Literal[
    "pending",
    "approved",
    "rejected",
    "skipped",
]

ApprovalAction = Literal["approved", "rejected"]


class ApprovalApproverCreate(BaseModel):
    approver_id: UUID


class ApprovalStageCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    sequence_order: int = Field(gt=0)
    approval_mode: ApprovalMode = "all"
    approvers: list[ApprovalApproverCreate] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_unique_approvers(self):
        approver_ids = [item.approver_id for item in self.approvers]

        if len(approver_ids) != len(set(approver_ids)):
            raise ValueError("Duplicate approvers are not allowed.")

        return self


class ApprovalWorkflowCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=1000)
    department_id: UUID | None = None
    stages: list[ApprovalStageCreate] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_stage_orders(self):
        orders = [stage.sequence_order for stage in self.stages]

        if len(orders) != len(set(orders)):
            raise ValueError("Stage sequence orders must be unique.")

        return self


class ApprovalApproverResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    approver_id: UUID


class ApprovalStageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    sequence_order: int
    approval_mode: ApprovalMode
    approvers: list[ApprovalApproverResponse] = Field(default_factory=list)


class ApprovalWorkflowResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    department_id: UUID | None
    name: str
    description: str | None
    version: int
    is_active: bool
    stages: list[ApprovalStageResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ApprovalDecisionCreate(BaseModel):
    action: ApprovalAction
    comment: str | None = Field(default=None, max_length=2000)


class ApprovalAssignmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    approver_id: UUID
    status: ApprovalStatus


class ApprovalStageInstanceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    sequence_order: int
    approval_mode: ApprovalMode
    status: ApprovalStageStatus
    assignments: list[ApprovalAssignmentResponse] = Field(default_factory=list)


class ApprovalInstanceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    requisition_id: UUID
    requester_id: UUID
    workflow_id: UUID
    workflow_version: int
    current_stage_order: int
    status: ApprovalStatus
    started_at: datetime
    completed_at: datetime | None
    stages: list[ApprovalStageInstanceResponse] = Field(default_factory=list)


class ApprovalPendingItem(BaseModel):
    approval_instance_id: UUID
    requisition_id: UUID
    requisition_number: str
    requisition_title: str
    requester_id: UUID
    current_stage: str
    assigned_at: datetime | None = None
