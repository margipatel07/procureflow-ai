from fastapi import APIRouter

from app.api.v1.auth import router as auth_router
from app.api.v1.health import router as health_router
from app.api.v1.organizations import router as organizations_router
from app.api.v1.vendors import router as vendors_router
from app.api.v1.catalogue import router as catalogue_router
from app.api.v1.requisitions import router as requisitions_router
from app.api.v1.departments import router as departments_router
from app.api.v1.approvals import router as approvals_router
from app.api.v1.rfqs import router as rfqs_router
from app.api.v1.supplier_quotations import router as supplier_quotations_router
from app.api.v1.quotation_comparisons import router as quotation_comparisons_router

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(organizations_router)
api_router.include_router(vendors_router)
api_router.include_router(catalogue_router)
api_router.include_router(requisitions_router)
api_router.include_router(departments_router)
api_router.include_router(approvals_router)
api_router.include_router(rfqs_router)
api_router.include_router(supplier_quotations_router)
api_router.include_router(quotation_comparisons_router)
