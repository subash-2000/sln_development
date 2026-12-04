import uuid

from fastapi import APIRouter, Depends, HTTPException, Query

from app.modules.dashboard.repository import DashboardRepository
from app.modules.dashboard.scope import load_dashboard_scope
from app.models.user import User

from app.core.database import get_db
from app.core.dependencies import get_current_tenant_context, require_permission, TenantContext
from app.core.response import StandardResponse, success_response
from app.modules.dashboard.schemas import DashboardSummary
from app.modules.dashboard.service import DashboardService

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])

def _service(db=Depends(get_db)):
    return DashboardService(db)

@router.get(
    "/summary",
    response_model=StandardResponse[DashboardSummary],
    dependencies=[Depends(require_permission("dashboard.view"))]
)
async def get_dashboard_summary(
    context: TenantContext = Depends(get_current_tenant_context),
    service: DashboardService = Depends(_service),
    user: User = Depends(require_permission("dashboard.view"))
):
    """
    Get consolidated dashboard metrics for the current company.
    Includes inventory, operations, financials, and alerts.
    """
    if not user.is_superuser:
        raise HTTPException(status_code=403, detail="Use the scoped operations dashboard.")
    company_id = context.company_id
    
    summary = await service.get_dashboard_summary(company_id=company_id)
    
    return success_response(
        data=summary,
        message="Dashboard summary retrieved successfully"
    )


@router.get("/operations/options")
async def get_operations_options(
    context: TenantContext = Depends(get_current_tenant_context),
    user: User = Depends(require_permission("dashboard.view")),
    db=Depends(get_db),
):
    scope = await load_dashboard_scope(db, context, user)
    return success_response(data=scope.options)


@router.get("/operations")
async def get_operations_overview(
    days: int = Query(7),
    supplier_id: uuid.UUID | None = None,
    warehouse_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
    user: User = Depends(require_permission("dashboard.view")),
    context: TenantContext = Depends(get_current_tenant_context),
    db=Depends(get_db),
):
    if days not in (7, 30, 90):
        raise HTTPException(status_code=422, detail="Select a 7, 30 or 90 day period.")
    scope = await load_dashboard_scope(db, context, user, branch_id, warehouse_id, supplier_id)
    data = await DashboardRepository(db).get_operations_overview(context.company_id, days, scope)
    return success_response(data=data, message="Operations overview retrieved successfully")
