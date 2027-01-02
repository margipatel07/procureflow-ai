from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models
from app.core.db import Base
from app.models.organization import Organization
from app.models.user import User
from app.models.requisition import Requisition
from app.services.ai_copilot import AICopilotService


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine,
    )

    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()

    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def organization(db_session):
    item = Organization(
        name="Test Organization",
        slug=f"test-org-{uuid4().hex[:8]}",
        is_active=True,
    )
    db_session.add(item)
    db_session.flush()
    return item


@pytest.fixture
def second_organization(db_session):
    item = Organization(
        name="Second Organization",
        slug=f"second-org-{uuid4().hex[:8]}",
        is_active=True,
    )
    db_session.add(item)
    db_session.flush()
    return item


def create_user(db_session, organization_id, role="member"):
    user = User(
        organization_id=organization_id,
        email=f"{uuid4().hex}@example.com",
        full_name="Test User",
        password_hash="test-password-hash",
        role=role,
        is_active=True,
    )
    db_session.add(user)
    db_session.flush()
    return user


def create_requisition(
    db_session,
    organization_id,
    requester_id,
    number,
    title,
):
    requisition = Requisition(
        organization_id=organization_id,
        requester_id=requester_id,
        requisition_number=number,
        title=title,
        status="submitted",
        estimated_total=Decimal("1500.00"),
        currency_code="INR",
    )
    db_session.add(requisition)
    db_session.flush()
    return requisition


def test_member_sees_only_own_requisitions(
    db_session,
    organization,
    second_organization,
):
    requester = create_user(db_session, organization.id)
    another_user = create_user(db_session, organization.id)
    external_user = create_user(db_session, second_organization.id)

    create_requisition(
        db_session, organization.id, requester.id, "REQ-001", "My request"
    )
    create_requisition(
        db_session, organization.id, another_user.id, "REQ-002", "Other request"
    )
    create_requisition(
        db_session, second_organization.id, external_user.id,
        "REQ-003", "External request"
    )

    context = AICopilotService(db_session).build_context(
        organization_id=organization.id,
        user_id=requester.id,
        role="member",
    )

    visible_numbers = [
        item["number"] for item in context["requisitions"]["recent"]
    ]

    assert visible_numbers == ["REQ-001"]


def test_admin_sees_organization_requisitions_only(
    db_session,
    organization,
    second_organization,
):
    admin = create_user(db_session, organization.id, role="admin")
    requester = create_user(db_session, organization.id)
    external_user = create_user(db_session, second_organization.id)

    create_requisition(
        db_session, organization.id, admin.id, "REQ-001", "Admin request"
    )
    create_requisition(
        db_session, organization.id, requester.id, "REQ-002", "Team request"
    )
    create_requisition(
        db_session, second_organization.id, external_user.id,
        "REQ-003", "External request"
    )

    context = AICopilotService(db_session).build_context(
        organization_id=organization.id,
        user_id=admin.id,
        role="admin",
    )

    visible_numbers = {
        item["number"] for item in context["requisitions"]["recent"]
    }

    assert visible_numbers == {"REQ-001", "REQ-002"}
    assert "REQ-003" not in visible_numbers


@pytest.mark.parametrize("role", ["member", "requester", "approver"])
def test_non_financial_roles_do_not_receive_financial_context(
    db_session,
    organization,
    role,
):
    user = create_user(db_session, organization.id, role=role)

    context = AICopilotService(db_session).build_context(
        organization_id=organization.id,
        user_id=user.id,
        role=role,
    )

    assert "invoices" not in context
    assert "budgets" not in context


@pytest.mark.parametrize("role", ["admin", "finance"])
def test_financial_roles_receive_financial_context(
    db_session,
    organization,
    role,
):
    user = create_user(db_session, organization.id, role=role)

    context = AICopilotService(db_session).build_context(
        organization_id=organization.id,
        user_id=user.id,
        role=role,
    )

    assert "invoices" in context
    assert "budgets" in context
    assert "ocr_processing_status_counts" in context["invoices"]


def test_ask_sends_context_and_question_to_provider(
    db_session,
    organization,
    monkeypatch,
):
    user = create_user(db_session, organization.id)
    captured = {}

    class FakeProvider:
        def generate_response(self, *, system_instruction, prompt):
            captured["system_instruction"] = system_instruction
            captured["prompt"] = prompt
            return "There are no procurement records to summarize."

    monkeypatch.setattr(
        "app.services.ai_copilot.get_ai_provider",
        lambda: FakeProvider(),
    )

    answer = AICopilotService(db_session).ask(
        organization_id=organization.id,
        user_id=user.id,
        role="member",
        question="Summarize my pending requisitions.",
    )

    assert answer == "There are no procurement records to summarize."
    assert "Summarize my pending requisitions." in captured["prompt"]
    assert "requisitions" in captured["prompt"]
    assert "read-only" in captured["system_instruction"].lower()
    assert "Never approve" in captured["system_instruction"]


@pytest.mark.parametrize(
    "question",
    [
        "   ",
        "x" * 2001,
    ],
)
def test_ask_rejects_invalid_question_before_provider_call(
    db_session,
    organization,
    monkeypatch,
    question,
):
    user = create_user(db_session, organization.id)

    def unexpected_provider_call():
        pytest.fail("Provider must not be called for an invalid question.")

    monkeypatch.setattr(
        "app.services.ai_copilot.get_ai_provider",
        unexpected_provider_call,
    )

    with pytest.raises(ValueError):
        AICopilotService(db_session).ask(
            organization_id=organization.id,
            user_id=user.id,
            role="member",
            question=question,
        )
