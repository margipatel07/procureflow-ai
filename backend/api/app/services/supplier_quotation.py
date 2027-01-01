from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.models.rfq import (
    RequestForQuotation,
    RequestForQuotationItem,
    RequestForQuotationVendor,
)
from app.models.supplier_quotation import (
    SupplierQuotation,
    SupplierQuotationItem,
)
from app.repositories.supplier_quotation import SupplierQuotationRepository
from app.schemas.supplier_quotation import (
    SupplierQuotationCreate,
    SupplierQuotationUpdate,
)


class SupplierQuotationService:
    MONEY_PLACES = Decimal("0.01")

    def __init__(self, db: Session):
        self.db = db
        self.repository = SupplierQuotationRepository(db)

    @classmethod
    def _money(cls, value: Decimal) -> Decimal:
        return Decimal(value).quantize(
            cls.MONEY_PLACES,
            rounding=ROUND_HALF_UP,
        )

    @staticmethod
    def _ensure_draft(quotation: SupplierQuotation) -> None:
        if quotation.status != "draft":
            raise ValueError("Only draft quotations can be modified.")

    @staticmethod
    def _ensure_invitation_eligible(
        invitation: RequestForQuotationVendor,
    ) -> None:
        if invitation.status not in {"invited", "viewed"}:
            raise ValueError(
                "This vendor invitation is not eligible for quotation entry."
            )

    @staticmethod
    def _ensure_submission_allowed(rfq: RequestForQuotation) -> None:
        if rfq.status != "published":
            raise ValueError(
                "Quotations can only be submitted for published RFQs."
            )

        deadline = rfq.response_deadline

        if deadline is None or deadline.tzinfo is None or deadline.utcoffset() is None:
            raise ValueError(
                "RFQ response deadline must include timezone information."
            )

        if deadline <= datetime.now(timezone.utc):
            raise ValueError("The RFQ response deadline has passed.")

    @staticmethod
    def _item_value(item, field: str):
        if isinstance(item, dict):
            return item[field]
        return getattr(item, field)

    def _get_rfq_and_invitation(
        self,
        rfq_vendor_id: UUID,
        organization_id: UUID,
    ) -> tuple[RequestForQuotation, RequestForQuotationVendor]:
        invitation = (
            self.db.query(RequestForQuotationVendor)
            .filter(RequestForQuotationVendor.id == rfq_vendor_id)
            .with_for_update()
            .first()
        )

        if invitation is None:
            raise LookupError("RFQ vendor invitation not found.")

        rfq = (
            self.db.query(RequestForQuotation)
            .filter(
                RequestForQuotation.id == invitation.rfq_id,
                RequestForQuotation.organization_id == organization_id,
            )
            .with_for_update()
            .first()
        )

        if rfq is None:
            raise LookupError("RFQ not found in this organization.")

        return rfq, invitation

    def _get_rfq_items(
        self,
        rfq_id: UUID,
    ) -> list[RequestForQuotationItem]:
        items = (
            self.db.query(RequestForQuotationItem)
            .filter(RequestForQuotationItem.rfq_id == rfq_id)
            .order_by(RequestForQuotationItem.line_number.asc())
            .all()
        )

        if not items:
            raise ValueError("The RFQ does not contain any items.")

        return items

    def _build_items(
        self,
        quotation_id: UUID,
        rfq_items: list[RequestForQuotationItem],
        supplied_items,
    ) -> tuple[list[SupplierQuotationItem], Decimal, Decimal, Decimal]:
        rfq_items_by_id = {item.id: item for item in rfq_items}

        supplied_ids = [
            self._item_value(item, "rfq_item_id")
            for item in supplied_items
        ]

        if len(supplied_ids) != len(set(supplied_ids)):
            raise ValueError("Duplicate RFQ items are not allowed.")

        if set(supplied_ids) != set(rfq_items_by_id):
            raise ValueError(
                "A quotation must include every RFQ item exactly once."
            )

        result = []
        subtotal = Decimal("0.00")
        tax_total = Decimal("0.00")

        for supplied in supplied_items:
            rfq_item_id = self._item_value(supplied, "rfq_item_id")
            rfq_item = rfq_items_by_id.get(rfq_item_id)

            if rfq_item is None:
                raise ValueError("A quoted item does not belong to this RFQ.")

            quantity = Decimal(
                str(self._item_value(supplied, "quoted_quantity"))
            )

            if quantity != Decimal(str(rfq_item.quantity)):
                raise ValueError(
                    "Quoted quantity must match the RFQ item quantity."
                )

            unit_price = self._money(
                Decimal(str(self._item_value(supplied, "unit_price")))
            )
            tax_rate = Decimal(str(self._item_value(supplied, "tax_rate")))
            item_description = self._item_value(
                supplied,
                "item_description",
            )

            line_subtotal = self._money(quantity * unit_price)
            line_tax = self._money(
                line_subtotal * tax_rate / Decimal("100")
            )
            line_total = self._money(line_subtotal + line_tax)

            result.append(
                SupplierQuotationItem(
                    quotation_id=quotation_id,
                    rfq_item_id=rfq_item.id,
                    line_number=rfq_item.line_number,
                    item_description=item_description,
                    quoted_quantity=quantity,
                    unit_price=unit_price,
                    tax_rate=tax_rate,
                    line_subtotal=line_subtotal,
                    tax_amount=line_tax,
                    line_total=line_total,
                )
            )

            subtotal += line_subtotal
            tax_total += line_tax

        subtotal = self._money(subtotal)
        tax_total = self._money(tax_total)
        total = self._money(subtotal + tax_total)

        return result, subtotal, tax_total, total

    def _replace_items(
        self,
        quotation: SupplierQuotation,
        rfq_items: list[RequestForQuotationItem],
        supplied_items,
    ) -> None:
        new_items, subtotal, tax_total, total = self._build_items(
            quotation.id,
            rfq_items,
            supplied_items,
        )

        existing_by_rfq_item = {
            item.rfq_item_id: item
            for item in quotation.items
        }

        updated_items = []

        for new_item in new_items:
            existing = existing_by_rfq_item.get(new_item.rfq_item_id)

            if existing is None:
                updated_items.append(new_item)
                continue

            existing.line_number = new_item.line_number
            existing.item_description = new_item.item_description
            existing.quoted_quantity = new_item.quoted_quantity
            existing.unit_price = new_item.unit_price
            existing.tax_rate = new_item.tax_rate
            existing.line_subtotal = new_item.line_subtotal
            existing.tax_amount = new_item.tax_amount
            existing.line_total = new_item.line_total

            updated_items.append(existing)

        quotation.items = updated_items
        quotation.subtotal = subtotal
        quotation.tax_amount = tax_total
        quotation.total_amount = total

    def create_quotation(
        self,
        payload: SupplierQuotationCreate,
        organization_id: UUID,
        created_by_id: UUID,
    ) -> SupplierQuotation:
        try:
            rfq, invitation = self._get_rfq_and_invitation(
                payload.rfq_vendor_id,
                organization_id,
            )

            # Check duplicates before deadline validation.
            if self.repository.get_by_rfq_vendor(
                invitation.id,
                organization_id,
            ) is not None:
                raise ValueError(
                    "A quotation already exists for this RFQ invitation."
                )

            self._ensure_invitation_eligible(invitation)
            self._ensure_submission_allowed(rfq)

            if (
                payload.valid_until is not None
                and payload.valid_until < payload.quotation_date
            ):
                raise ValueError(
                    "Quotation validity cannot be before quotation date."
                )

            rfq_items = self._get_rfq_items(rfq.id)
            quotation_id = uuid4()

            items, subtotal, tax_total, total = self._build_items(
                quotation_id,
                rfq_items,
                payload.items,
            )

            quotation = SupplierQuotation(
                id=quotation_id,
                organization_id=organization_id,
                rfq_id=rfq.id,
                rfq_vendor_id=invitation.id,
                vendor_id=invitation.vendor_id,
                created_by_id=created_by_id,
                quotation_number=(
                    f"SQ-{datetime.now(timezone.utc):%Y%m%d}-"
                    f"{uuid4().hex[:8].upper()}"
                ),
                currency_code=rfq.currency_code,
                status="draft",
                quotation_date=payload.quotation_date,
                valid_until=payload.valid_until,
                delivery_lead_time_days=payload.delivery_lead_time_days,
                payment_terms=payload.payment_terms,
                delivery_terms=payload.delivery_terms,
                notes=payload.notes,
                subtotal=subtotal,
                tax_amount=tax_total,
                total_amount=total,
            )

            quotation.items = items
            self.db.add(quotation)
            self.db.flush()
            self.db.commit()

            return self.repository.get_by_id(
                quotation.id,
                organization_id,
            )

        except Exception:
            self.db.rollback()
            raise

    def get_quotation(
        self,
        quotation_id: UUID,
        organization_id: UUID,
    ) -> SupplierQuotation | None:
        return self.repository.get_by_id(quotation_id, organization_id)

    def list_quotations(
        self,
        organization_id: UUID,
        skip: int = 0,
        limit: int = 50,
    ) -> list[SupplierQuotation]:
        return self.repository.list_by_organization(
            organization_id,
            skip,
            limit,
        )

    def list_by_rfq(
        self,
        rfq_id: UUID,
        organization_id: UUID,
    ) -> list[SupplierQuotation]:
        rfq = (
            self.db.query(RequestForQuotation)
            .filter(
                RequestForQuotation.id == rfq_id,
                RequestForQuotation.organization_id == organization_id,
            )
            .first()
        )

        if rfq is None:
            raise LookupError("RFQ not found in this organization.")

        return self.repository.list_by_rfq(rfq_id, organization_id)

    def update_quotation(
        self,
        quotation_id: UUID,
        organization_id: UUID,
        payload: SupplierQuotationUpdate,
    ) -> SupplierQuotation | None:
        try:
            quotation = (
                self.db.query(SupplierQuotation)
                .filter(
                    SupplierQuotation.id == quotation_id,
                    SupplierQuotation.organization_id == organization_id,
                )
                .with_for_update()
                .first()
            )

            if quotation is None:
                return None

            self._ensure_draft(quotation)

            updates = payload.model_dump(exclude_unset=True)
            supplied_items = updates.pop("items", None)

            effective_date = updates.get(
                "quotation_date",
                quotation.quotation_date,
            )
            effective_validity = updates.get(
                "valid_until",
                quotation.valid_until,
            )

            if effective_date is None:
                raise ValueError("Quotation date cannot be null.")

            if (
                effective_validity is not None
                and effective_validity < effective_date
            ):
                raise ValueError(
                    "Quotation validity cannot be before quotation date."
                )

            for field, value in updates.items():
                setattr(quotation, field, value)

            if supplied_items is not None:
                self._replace_items(
                    quotation,
                    self._get_rfq_items(quotation.rfq_id),
                    supplied_items,
                )

            self.db.flush()
            self.db.commit()

            return self.repository.get_by_id(
                quotation.id,
                organization_id,
            )

        except Exception:
            self.db.rollback()
            raise

    def submit_quotation(
        self,
        quotation_id: UUID,
        organization_id: UUID,
    ) -> SupplierQuotation | None:
        try:
            quotation = (
                self.db.query(SupplierQuotation)
                .filter(
                    SupplierQuotation.id == quotation_id,
                    SupplierQuotation.organization_id == organization_id,
                )
                .with_for_update()
                .first()
            )

            if quotation is None:
                return None

            self._ensure_draft(quotation)

            rfq, invitation = self._get_rfq_and_invitation(
                quotation.rfq_vendor_id,
                organization_id,
            )

            self._ensure_invitation_eligible(invitation)
            self._ensure_submission_allowed(rfq)

            if (
                quotation.rfq_id != rfq.id
                or quotation.vendor_id != invitation.vendor_id
            ):
                raise ValueError(
                    "Quotation does not match its RFQ vendor invitation."
                )

            rfq_items = self._get_rfq_items(rfq.id)
            existing_items = list(quotation.items)

            if not existing_items:
                raise ValueError(
                    "A quotation must contain all RFQ items before submission."
                )

            _, subtotal, tax_total, total = self._build_items(
                quotation.id,
                rfq_items,
                existing_items,
            )

            quotation.subtotal = subtotal
            quotation.tax_amount = tax_total
            quotation.total_amount = total
            quotation.status = "submitted"
            quotation.submitted_at = datetime.now(timezone.utc)

            invitation.status = "responded"
            invitation.responded_at = quotation.submitted_at

            self.db.commit()

            return self.repository.get_by_id(
                quotation.id,
                organization_id,
            )

        except Exception:
            self.db.rollback()
            raise
