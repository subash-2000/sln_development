import uuid
from dataclasses import dataclass

from fastapi import HTTPException
from sqlalchemy import and_, false, or_, select

from app.models.branch import Branch
from app.models.vendor import Vendor
from app.models.warehouse import Warehouse


@dataclass
class DashboardScope:
    options: dict
    assignments: list[tuple[set, set]] | None
    warehouse_ids: set
    supplier_id: uuid.UUID | None
    filter_warehouses: bool

    def warehouse_filter(self, column):
        return (column.in_(self.warehouse_ids),) if self.filter_warehouses else ()

    def filters(self, model):
        filters = self.warehouse_filter(model.warehouse_id)
        if self.assignments is not None:
            filters += (or_(false(), *(
                and_(model.warehouse_id.in_(warehouses), model.vendor_id.in_(suppliers))
                for warehouses, suppliers in self.assignments
            )),)
        if self.supplier_id:
            filters += (model.vendor_id == self.supplier_id,)
        return filters

    @property
    def restricted(self):
        return self.assignments is not None or self.supplier_id is not None or self.filter_warehouses


def ids_from_metadata(metadata, key):
    ids = set()
    values = (metadata or {}).get(key)
    for value in values if isinstance(values, list) else []:
        try:
            ids.add(uuid.UUID(str(value)))
        except (ValueError, TypeError):
            continue
    return ids


async def load_dashboard_scope(db, context, user, branch_id=None, warehouse_id=None, supplier_id=None):
    company = context.company_id
    branches = (await db.execute(select(Branch.id, Branch.name).where(Branch.company_id == company).order_by(Branch.name))).all()
    warehouses = (await db.execute(
        select(Warehouse.id, Warehouse.name, Warehouse.branch_id)
        .where(Warehouse.company_id == company).order_by(Warehouse.name)
    )).all()
    suppliers = (await db.execute(select(Vendor.id, Vendor.name).where(Vendor.company_id == company).order_by(Vendor.name))).all()
    company_warehouses = {row.id for row in warehouses}
    company_suppliers = {row.id for row in suppliers}
    company_branches = {row.id for row in branches}

    assignments = None
    allowed_warehouses = company_warehouses
    allowed_suppliers = company_suppliers
    allowed_branches = company_branches
    if not context.is_global_access:
        assignments = []
        allowed_warehouses, allowed_suppliers, allowed_branches = set(), set(), set()
        for assignment in user.company_branches:
            if assignment.company_id != company or assignment.access_status != "ACTIVE":
                continue
            metadata = assignment.assignment_metadata or {}
            linked_warehouses = ids_from_metadata(metadata, "warehouse_ids")
            if assignment.branch_id:
                branch_warehouses = {row.id for row in warehouses if row.branch_id == assignment.branch_id}
                linked_warehouses = (
                    linked_warehouses & branch_warehouses if "warehouse_ids" in metadata else branch_warehouses
                )
                allowed_branches.add(assignment.branch_id)
            linked_warehouses &= company_warehouses
            linked_suppliers = ids_from_metadata(metadata, "supplier_ids") & company_suppliers
            assignments.append((linked_warehouses, linked_suppliers))
            allowed_warehouses.update(linked_warehouses)
            allowed_suppliers.update(linked_suppliers)
        allowed_branches.update(row.branch_id for row in warehouses if row.id in allowed_warehouses)

    for picked, allowed in ((branch_id, allowed_branches), (warehouse_id, allowed_warehouses), (supplier_id, allowed_suppliers)):
        if picked is not None and picked not in allowed:
            raise HTTPException(status_code=403, detail="This dashboard filter is outside your assigned access.")

    selected_warehouses = {
        row.id for row in warehouses
        if row.id in allowed_warehouses and (branch_id is None or row.branch_id == branch_id)
        and (warehouse_id is None or row.id == warehouse_id)
    }
    return DashboardScope(
        options={
            "branches": [dict(row._mapping) for row in branches if row.id in allowed_branches],
            "warehouses": [dict(row._mapping) for row in warehouses if row.id in allowed_warehouses],
            "suppliers": [dict(row._mapping) for row in suppliers if row.id in allowed_suppliers],
        },
        assignments=assignments,
        warehouse_ids=selected_warehouses,
        supplier_id=supplier_id,
        filter_warehouses=assignments is not None or branch_id is not None or warehouse_id is not None,
    )
