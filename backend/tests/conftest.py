
import pytest

from app.models.approval import (
    ApprovalWorkflow,
    ApprovalWorkflowStage,
    ApprovalWorkflowStageApprover,
)
from app.models.user import User


@pytest.fixture(autouse=True)
def setup_approval_workflow_for_submission_tests(request):
    """
    Provide a valid approval workflow only for tests that submit
    requisitions and therefore require an active workflow.
    """

    test_name = request.node.name

    if test_name not in {
        "test_submit_requisition_with_items",
        "test_submitted_requisition_cannot_be_modified",
    }:
        yield
        return

    db = request.getfixturevalue("db_session")
    organization = request.getfixturevalue("organization")
    department = request.getfixturevalue("department")
    requester = request.getfixturevalue("requester")

    approver = User(
        organization_id=organization.id,
        email=f"approver-{request.node.nodeid.__hash__() % 100000}@acme.com",
        full_name="Test Approver",
        password_hash="test-password-hash",
        role="member",
        is_active=True,
    )

    db.add(approver)
    db.flush()

    workflow = ApprovalWorkflow(
        organization_id=organization.id,
        department_id=department.id,
        name="Test Approval Workflow",
        description="Workflow for requisition submission tests",
        version=1,
        is_active=True,
    )

    db.add(workflow)
    db.flush()

    stage = ApprovalWorkflowStage(
        workflow_id=workflow.id,
        name="Manager Approval",
        sequence_order=1,
        approval_mode="all",
    )

    db.add(stage)
    db.flush()

    stage_approver = ApprovalWorkflowStageApprover(
        stage_id=stage.id,
        approver_id=approver.id,
    )

    db.add(stage_approver)
    db.commit()

    yield
