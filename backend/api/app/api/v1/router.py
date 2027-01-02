from fastapi import APIRouter

from app.api.v1 import (
    health,
    auth,
    organizations,
    vendors,
    catalogue,
    requisitions,
    departments,
    approvals,
    rfqs,
    supplier_quotations,
    quotation_comparisons,
    purchase_orders,
    goods_receipts,
    invoices,
    invoice_items,
    three_way_matches,
    ai_copilot,
    supplier_risk,
)
from app.api.v1.finance_approvals import router as finance_approvals_router

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(organizations.router)
api_router.include_router(vendors.router)
api_router.include_router(catalogue.router)
api_router.include_router(requisitions.router)
api_router.include_router(departments.router)
api_router.include_router(approvals.router)
api_router.include_router(rfqs.router)
api_router.include_router(supplier_quotations.router)
api_router.include_router(quotation_comparisons.router)
api_router.include_router(purchase_orders.router)
api_router.include_router(goods_receipts.router)
api_router.include_router(invoices.router)
api_router.include_router(invoice_items.router)
api_router.include_router(three_way_matches.router)
api_router.include_router(finance_approvals_router)
api_router.include_router(ai_copilot.router)
api_router.include_router(supplier_risk.router)
