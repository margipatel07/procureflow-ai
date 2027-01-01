
from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.db import Base
from app.models.approval import (
    ApprovalAssignment,
    ApprovalInstance,
    ApprovalStageInstance,
    ApprovalWorkflow,
)
from app.models.budget import Budget, BudgetReservation
from app.models.department import Department
from app.models.organization import Organization
from app.models.requisition import Requisition
from app.models.user import User
from app.services.approval import ApprovalService


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(bind=engine)

    TestingSession = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine,
    )

    session = TestingSession()

    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def scenario(db_session):
    organization = Organization(
        name="Approval Test Organization",
        slug=f"approval-test-{uuid4().hex[:8]}",
        is_active=True,
    )
    db_session.add(organization)
    db_session.flush()

    department = Department(
        organization_id=organization.id,
        name="Administration",
        code="ADMIN",
        is_active=True,
    )
    db_session.add(department)
    db_session.flush()

    requester = User(
        organization_id=organization.id,
        email=f"requester-{uuid4().hex[:8]}@example.com",
        full_name="Requester",
        password_hash="test-hash",
        role="member",
        is_active=True,
    )

    approver_one = User(
        organization_id=organization.id,
        email=f"approver-one-{uuid4().hex[:8]}@example.com",
        full_name="Approver One",
        password_hash="test-hash",
        role="member",
        is_active=True,
    )

    approver_two = User(
        organization_id=organization.id,
        email=f"approver-two-{uuid4().hex[:8]}@example.com",
        full_name="Approver Two",
        password_hash="test-hash",
        role="member",
        is_active=True,
    )

    outsider = User(
        organization_id=organization.id,
        email=f"outsider-{uuid4().hex[:8]}@example.com",
        full_name="Unassigned User",
        password_hash="test-hash",
        role="member",
        is_active=True,
    )

    db_session.add_all(
        [requester, approver_one, approver_two, outsider]
    )
    db_session.flush()

    requisition = Requisition(
        organization_id=organization.id,
        requester_id=requester.id,
        department_id=department.id,
        requisition_number=f"REQ-{uuid4().hex[:8]}",
        title="Laptop Purchase",
        justification="Development team equipment",
        status="submitted",
        currency_code="INR",
        estimated_total=Decimal("100.00"),
    )
    db_session.add(requisition)
    db_session.flush()

    workflow = ApprovalWorkflow(
        organization_id=organization.id,
        department_id=department.id,
        name="Standard Approval",
        description="Test workflow",
        version=1,
        is_active=True,
    )
    db_session.add(workflow)
    db_session.flush()

    instance = ApprovalInstance(
        organization_id=organization.id,
        requisition_id=requisition.id,
        workflow_id=workflow.id,
        requester_id=requester.id,
        workflow_version=workflow.version,
        current_stage_order=1,
        status="pending",
    )
    db_session.add(instance)
    db_session.flush()

    return {
        "organization": organization,
        "department": department,
        "requester": requester,
        "approver_one": approver_one,
        "approver_two": approver_two,
        "outsider": outsider,
        "requisition": requisition,
        "workflow": workflow,
        "instance": instance,
    }


def add_stage(
    db_session,
    instance,
    sequence_order,
    approvers,
    approval_mode="all",
):
    stage = ApprovalStageInstance(
        approval_instance_id=instance.id,
        name=f"Stage {sequence_order}",
        sequence_order=sequence_order,
        approval_mode=approval_mode,
        status="pending",
    )
    db_session.add(stage)
    db_session.flush()

    assignments = []

    for approver in approvers:
        assignment = ApprovalAssignment(
            stage_instance_id=stage.id,
            approver_id=approver.id,
            status="pending",
        )
        assignments.append(assignment)

    db_session.add_all(assignments)
    db_session.flush()

    return stage, assignments


def test_any_mode_advances_after_first_approval(
    db_session,
    scenario,
):
    instance = scenario["instance"]

    add_stage(
        db_session,
        instance,
        1,
        [
            scenario["approver_one"],
            scenario["approver_two"],
        ],
        approval_mode="any",
    )

    add_stage(
        db_session,
        instance,
        2,
        [scenario["approver_two"]],
    )

    db_session.commit()

    service = ApprovalService(db_session)

    result = service.decide(
        approval_instance_id=instance.id,
        organization_id=scenario["organization"].id,
        approver_id=scenario["approver_one"].id,
        action="approved",
        comment="Approved by first approver.",
    )

    assert result.status == "pending"
    assert result.current_stage_order == 2

    first_stage = result.stages[0]
    assert first_stage.status == "approved"

    decision_count = len(result.decisions)
    assert decision_count == 1


def test_all_mode_waits_for_every_approver(
    db_session,
    scenario,
):
    instance = scenario["instance"]

    add_stage(
        db_session,
        instance,
        1,
        [
            scenario["approver_one"],
            scenario["approver_two"],
        ],
        approval_mode="all",
    )

    db_session.commit()

    service = ApprovalService(db_session)

    first_result = service.decide(
        approval_instance_id=instance.id,
        organization_id=scenario["organization"].id,
        approver_id=scenario["approver_one"].id,
        action="approved",
    )

    assert first_result.status == "pending"
    assert first_result.current_stage_order == 1
    assert first_result.stages[0].status == "pending"

    second_result = service.decide(
        approval_instance_id=instance.id,
        organization_id=scenario["organization"].id,
        approver_id=scenario["approver_two"].id,
        action="approved",
    )

    assert second_result.status == "approved"
    assert second_result.stages[0].status == "approved"

    requisition = db_session.get(
        Requisition,
        scenario["requisition"].id,
    )
    assert requisition.status == "approved"


def test_rejection_releases_budget_reservation(
    db_session,
    scenario,
):
    instance = scenario["instance"]

    add_stage(
        db_session,
        instance,
        1,
        [scenario["approver_one"]],
    )

    budget = Budget(
        organization_id=scenario["organization"].id,
        department_id=scenario["department"].id,
        financial_year_start=date(2026, 4, 1),
        financial_year_end=date(2027, 3, 31),
        currency_code="INR",
        total_allocated=Decimal("1000.00"),
        total_reserved=Decimal("100.00"),
        total_consumed=Decimal("0.00"),
        is_active=True,
    )
    db_session.add(budget)
    db_session.flush()

    reservation = BudgetReservation(
        budget_id=budget.id,
        category_allocation_id=None,
        requisition_id=scenario["requisition"].id,
        category="equipment",
        amount=Decimal("100.00"),
        status="reserved",
    )
    db_session.add(reservation)
    db_session.commit()

    service = ApprovalService(db_session)

    result = service.decide(
        approval_instance_id=instance.id,
        organization_id=scenario["organization"].id,
        approver_id=scenario["approver_one"].id,
        action="rejected",
        comment="Budget request rejected.",
    )

    assert result.status == "rejected"
    assert result.stages[0].status == "rejected"

    db_session.refresh(scenario["requisition"])
    db_session.refresh(budget)
    db_session.refresh(reservation)

    assert scenario["requisition"].status == "rejected"
    assert budget.total_reserved == Decimal("0.00")
    assert reservation.status == "released"
    assert reservation.released_at is not None


def test_unassigned_user_cannot_approve(
    db_session,
    scenario,
):
    instance = scenario["instance"]

    add_stage(
        db_session,
        instance,
        1,
        [scenario["approver_one"]],
    )

    db_session.commit()

    service = ApprovalService(db_session)

    with pytest.raises(
        ValueError,
        match="not assigned",
    ):
        service.decide(
            approval_instance_id=instance.id,
            organization_id=scenario["organization"].id,
            approver_id=scenario["outsider"].id,
            action="approved",
        )

    db_session.refresh(instance)
    assert instance.status == "pending"


def test_requester_cannot_approve_own_requisition(
    db_session,
    scenario,
):
    instance = scenario["instance"]

    add_stage(
        db_session,
        instance,
        1,
        [scenario["requester"]],
    )

    db_session.commit()

    service = ApprovalService(db_session)

    with pytest.raises(
        ValueError,
        match="Self-approval",
    ):
        service.decide(
            approval_instance_id=instance.id,
            organization_id=scenario["organization"].id,
            approver_id=scenario["requester"].id,
            action="approved",
        )

    db_session.refresh(instance)
    assert instance.status == "pending"
