
from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.models.approval import ApprovalInstance
from app.models.requisition import Requisition, RequisitionItem
from app.models.rfq import (
    RequestForQuotation,
    RequestForQuotationItem,
    RequestForQuotationVendor,
)
from app.models.vendor import Vendor
from app.repositories.rfq import RFQRepository
from app.schemas.rfq import RFQCreate, RFQUpdate


class RFQService:
    def __init__(self, db: Session):
        self.db = db
        self.repository = RFQRepository(db)

    # Shared Helpers

    def _commit(self) -> None:
        try:
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    @staticmethod
    def _ensure_draft(rfq: RequestForQuotation) -> None:
        if rfq.status != "draft":
            raise ValueError(
                "Only draft RFQs can be modified."
            )

    @staticmethod
    def _ensure_future_deadline(deadline: datetime) -> None:
        if deadline.tzinfo is None or deadline.utcoffset() is None:
            raise ValueError(
                "Response deadline must include timezone information."
            )

        if deadline <= datetime.now(timezone.utc):
            raise ValueError(
                "Response deadline must be in the future."
            )

    def _get_owned_rfq(
        self,
        rfq_id: UUID,
        organization_id: UUID,
    ) -> RequestForQuotation | None:
        return (
            self.db.query(RequestForQuotation)
            .filter(
                RequestForQuotation.id == rfq_id,
                RequestForQuotation.organization_id == organization_id,
            )
            .first()
        )

    def _get_active_vendors(
        self,
        vendor_ids: list[UUID],
        organization_id: UUID,
    ) -> list[Vendor]:
        if len(vendor_ids) != len(set(vendor_ids)):
            raise ValueError(
                "Duplicate vendor IDs are not allowed."
            )

        vendors = (
            self.db.query(Vendor)
            .filter(
                Vendor.id.in_(vendor_ids),
                Vendor.organization_id == organization_id,
                Vendor.is_active.is_(True),
            )
            .order_by(Vendor.id)
            .all()
        )

        if len(vendors) != len(vendor_ids):
            raise ValueError(
                "One or more vendors are inactive or do not belong "
                "to this organization."
            )

        return vendors

    # RFQ Operations

    def create_rfq(
        self,
        payload: RFQCreate,
        organization_id: UUID,
        created_by_id: UUID,
    ) -> RequestForQuotation:
        try:
            self._ensure_future_deadline(
                payload.response_deadline
            )

            if not payload.vendor_ids:
                raise ValueError(
                    "At least one vendor must be selected."
                )

            if len(payload.vendor_ids) != len(set(payload.vendor_ids)):
                raise ValueError(
                    "Duplicate vendor IDs are not allowed."
                )

            # Lock and verify the source requisition.

            requisition = (
                self.db.query(Requisition)
                .filter(
                    Requisition.id == payload.requisition_id,
                    Requisition.organization_id == organization_id,
                )
                .with_for_update()
                .first()
            )

            if requisition is None:
                raise LookupError(
                    "Requisition not found in this organization."
                )

            if requisition.status != "approved":
                raise ValueError(
                    "An RFQ can only be created from an approved requisition."
                )

            # Verify the corresponding approval instance.

            approval_instance = (
                self.db.query(ApprovalInstance)
                .filter(
                    ApprovalInstance.requisition_id == requisition.id,
                    ApprovalInstance.organization_id == organization_id,
                )
                .with_for_update()
                .first()
            )

            if approval_instance is None:
                raise ValueError(
                    "Approved requisition approval record was not found."
                )

            if approval_instance.status != "approved":
                raise ValueError(
                    "The requisition approval workflow is not completed."
                )

            # Load requisition items in their original line order.

            requisition_items = (
                self.db.query(RequisitionItem)
                .filter(
                    RequisitionItem.requisition_id == requisition.id,
                )
                .order_by(RequisitionItem.line_number.asc())
                .all()
            )

            if not requisition_items:
                raise ValueError(
                    "The approved requisition does not contain any items."
                )

            # Validate all selected vendors.

            vendors = self._get_active_vendors(
                payload.vendor_ids,
                organization_id,
            )

            # Create RFQ header.

            rfq = RequestForQuotation(
                organization_id=organization_id,
                requisition_id=requisition.id,
                created_by_id=created_by_id,
                rfq_number=(
                    f"RFQ-{datetime.now(timezone.utc):%Y%m%d}-"
                    f"{uuid4().hex[:8].upper()}"
                ),
                title=payload.title.strip(),
                description=payload.description,
                currency_code=requisition.currency_code,
                status="draft",
                response_deadline=payload.response_deadline,
            )

            self.db.add(rfq)
            self.db.flush()

            # Snapshot every requisition item into the RFQ.

            for source_item in requisition_items:
                rfq_item = RequestForQuotationItem(
                    rfq_id=rfq.id,
                    source_requisition_item_id=source_item.id,
                    line_number=source_item.line_number,
                    item_name=source_item.item_name,
                    category=source_item.category,
                    description=source_item.description,
                    specifications=None,
                    quantity=source_item.quantity,
                    unit_of_measure=source_item.unit_of_measure,
                    estimated_unit_price=(
                        source_item.estimated_unit_price
                    ),
                    tax_rate=source_item.tax_rate,
                    notes=source_item.notes,
                )

                self.db.add(rfq_item)

            # Create vendor invitations in pending state.

            for vendor in vendors:
                invitation = RequestForQuotationVendor(
                    rfq_id=rfq.id,
                    vendor_id=vendor.id,
                    status="pending",
                )

                self.db.add(invitation)

            # Save all RFQ records together.

            self.db.commit()

            return self.repository.get_by_id(
                rfq.id,
                organization_id,
            )

        except Exception:
            self.db.rollback()
            raise

    def get_rfq(
        self,
        rfq_id: UUID,
        organization_id: UUID,
    ) -> RequestForQuotation | None:
        return self.repository.get_by_id(
            rfq_id,
            organization_id,
        )

    def list_rfqs(
        self,
        organization_id: UUID,
        skip: int = 0,
        limit: int = 50,
    ) -> list[RequestForQuotation]:
        return self.repository.list_by_organization(
            organization_id,
            skip,
            limit,
        )

    def list_by_requisition(
        self,
        requisition_id: UUID,
        organization_id: UUID,
    ) -> list[RequestForQuotation]:
        return self.repository.list_by_requisition(
            requisition_id,
            organization_id,
        )

    def update_rfq(
        self,
        rfq_id: UUID,
        organization_id: UUID,
        payload: RFQUpdate,
    ) -> RequestForQuotation | None:
        try:
            rfq = (
                self.db.query(RequestForQuotation)
                .filter(
                    RequestForQuotation.id == rfq_id,
                    RequestForQuotation.organization_id == organization_id,
                )
                .with_for_update()
                .first()
            )

            if rfq is None:
                return None

            self._ensure_draft(rfq)

            updates = payload.model_dump(exclude_unset=True)

            if (
                "response_deadline" in updates
                and updates["response_deadline"] is not None
            ):
                self._ensure_future_deadline(
                    updates["response_deadline"]
                )

            for field, value in updates.items():
                if field == "title" and value is not None:
                    value = value.strip()

                setattr(rfq, field, value)

            self._commit()
            self.db.refresh(rfq)

            return rfq

        except Exception:
            self.db.rollback()
            raise

    # Vendor Invitation Operations

    def add_vendors(
        self,
        rfq_id: UUID,
        organization_id: UUID,
        vendor_ids: list[UUID],
    ) -> list[RequestForQuotationVendor] | None:
        try:
            rfq = (
                self.db.query(RequestForQuotation)
                .filter(
                    RequestForQuotation.id == rfq_id,
                    RequestForQuotation.organization_id == organization_id,
                )
                .with_for_update()
                .first()
            )

            if rfq is None:
                return None

            self._ensure_draft(rfq)

            if not vendor_ids:
                raise ValueError(
                    "At least one vendor must be selected."
                )

            vendors = self._get_active_vendors(
                vendor_ids,
                organization_id,
            )

            existing_vendor_ids = {
                invitation.vendor_id
                for invitation in self.repository.list_vendor_invitations(
                    rfq.id
                )
            }

            duplicate_ids = (
                set(vendor_ids) & existing_vendor_ids
            )

            if duplicate_ids:
                raise ValueError(
                    "One or more vendors have already been added to this RFQ."
                )

            invitations = []

            for vendor in vendors:
                invitation = RequestForQuotationVendor(
                    rfq_id=rfq.id,
                    vendor_id=vendor.id,
                    status="pending",
                )

                self.db.add(invitation)
                invitations.append(invitation)

            self.db.flush()
            self.db.commit()

            return self.repository.list_vendor_invitations(
                rfq.id
            )

        except Exception:
            self.db.rollback()
            raise

    def get_vendor_invitations(
        self,
        rfq_id: UUID,
        organization_id: UUID,
    ) -> list[RequestForQuotationVendor] | None:
        rfq = self._get_owned_rfq(
            rfq_id,
            organization_id,
        )

        if rfq is None:
            return None

        return self.repository.list_vendor_invitations(
            rfq.id
        )

    # RFQ Publication and Closure

    def publish_rfq(
        self,
        rfq_id: UUID,
        organization_id: UUID,
    ) -> RequestForQuotation | None:
        try:
            rfq = (
                self.db.query(RequestForQuotation)
                .filter(
                    RequestForQuotation.id == rfq_id,
                    RequestForQuotation.organization_id == organization_id,
                )
                .with_for_update()
                .first()
            )

            if rfq is None:
                return None

            self._ensure_draft(rfq)

            self._ensure_future_deadline(
                rfq.response_deadline
            )

            items = self.repository.list_items(rfq.id)

            if not items:
                raise ValueError(
                    "An RFQ must contain at least one item before publication."
                )

            invitations = self.repository.list_vendor_invitations(
                rfq.id
            )

            if not invitations:
                raise ValueError(
                    "At least one vendor must be invited before publication."
                )

            published_at = datetime.now(timezone.utc)

            rfq.status = "published"
            rfq.published_at = published_at

            for invitation in invitations:
                if invitation.status == "pending":
                    invitation.status = "invited"
                    invitation.invited_at = published_at

            self.db.commit()

            return self.repository.get_by_id(
                rfq.id,
                organization_id,
            )

        except Exception:
            self.db.rollback()
            raise

    def close_rfq(
        self,
        rfq_id: UUID,
        organization_id: UUID,
    ) -> RequestForQuotation | None:
        try:
            rfq = (
                self.db.query(RequestForQuotation)
                .filter(
                    RequestForQuotation.id == rfq_id,
                    RequestForQuotation.organization_id == organization_id,
                )
                .with_for_update()
                .first()
            )

            if rfq is None:
                return None

            if rfq.status != "published":
                raise ValueError(
                    "Only published RFQs can be closed."
                )

            rfq.status = "closed"
            rfq.closed_at = datetime.now(timezone.utc)

            self.db.commit()

            return self.repository.get_by_id(
                rfq.id,
                organization_id,
            )

        except Exception:
            self.db.rollback()
            raise

    def cancel_rfq(
        self,
        rfq_id: UUID,
        organization_id: UUID,
    ) -> RequestForQuotation | None:
        try:
            rfq = (
                self.db.query(RequestForQuotation)
                .filter(
                    RequestForQuotation.id == rfq_id,
                    RequestForQuotation.organization_id == organization_id,
                )
                .with_for_update()
                .first()
            )

            if rfq is None:
                return None

            if rfq.status not in {"draft", "published"}:
                raise ValueError(
                    "Only draft or published RFQs can be cancelled."
                )

            rfq.status = "cancelled"
            rfq.closed_at = datetime.now(timezone.utc)

            for invitation in self.repository.list_vendor_invitations(
                rfq.id
            ):
                if invitation.status in {"pending", "invited", "viewed"}:
                    invitation.status = "withdrawn"

            self.db.commit()

            return self.repository.get_by_id(
                rfq.id,
                organization_id,
            )

        except Exception:
            self.db.rollback()
            raise
