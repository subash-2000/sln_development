import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import Card from '../../../components/ui/Card';
import Button from '../../../components/ui/Button';
import { useAuthStore } from '../../../store/auth.store';
import { dashboardApi } from '../../dashboard/api/dashboard.api';
import { usersApi } from '../api/users.api';

function AssignmentForm({ userId, assignment, choices, onSaved }) {
  const [suppliers, setSuppliers] = useState(assignment.supplier_ids || []);
  const warehouses = choices.warehouses.filter((row) => !assignment.branch_id || row.branch_id === assignment.branch_id);
  const [warehouseIds, setWarehouseIds] = useState(
    assignment.warehouse_ids ?? (assignment.branch_id ? warehouses.map((row) => row.id) : []),
  );
  const [status, setStatus] = useState('');
  const [saving, setSaving] = useState(false);

  async function save(event) {
    event.preventDefault();
    setSaving(true);
    setStatus('');
    try {
      await usersApi.assignTenant(userId, {
        company_id: assignment.company_id,
        branch_id: assignment.branch_id,
        access_status: assignment.access_status,
        supplier_ids: suppliers,
        warehouse_ids: warehouseIds,
      });
      await onSaved();
      setStatus('Dashboard access saved.');
    } catch (error) {
      setStatus(error.message || 'Could not save dashboard access.');
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={save} className="space-y-3 rounded-lg border border-slate-200 p-3">
      <h3 className="text-sm font-semibold">{assignment.branch_name || assignment.company_name}</h3>
      <div className="grid gap-3 sm:grid-cols-2">
        {[
          ['Suppliers', choices.suppliers, suppliers, setSuppliers],
          ['Warehouses', warehouses, warehouseIds, setWarehouseIds],
        ].map(([label, options, values, onChange]) => <fieldset key={label} className="min-w-0">
          <legend className="mb-1 text-xs font-semibold text-slate-600">{label}</legend>
          <div className="max-h-40 space-y-1 overflow-y-auto rounded-md border border-slate-200 p-2">
            {options.map((row) => <label key={row.id} className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={values.includes(row.id)} onChange={(event) => {
                onChange(event.target.checked ? [...values, row.id] : values.filter((id) => id !== row.id));
              }} />{row.name}
            </label>)}
            {!options.length && <p className="text-xs text-slate-500">No options available.</p>}
          </div>
        </fieldset>)}
      </div>
      <div className="flex items-center gap-3">
        <Button type="submit" size="sm" isLoading={saving}>Save dashboard access</Button>
        <span role="status" className="text-xs text-slate-600">{status}</span>
      </div>
    </form>
  );
}

export default function DashboardAccess({ user, onSaved }) {
  const company = useAuthStore((state) => state.companyContext);
  const viewerId = useAuthStore((state) => state.user?.id);
  const { data, isError } = useQuery({
    queryKey: ['dashboard', 'operations-options', viewerId, company],
    queryFn: dashboardApi.options,
    enabled: Boolean(company && viewerId),
  });
  const assignments = (user.company_branches || []).filter((row) => row.company_id === company && row.access_status === 'ACTIVE');
  return (
    <Card className="space-y-3 p-4">
      <h2 className="font-semibold">Dashboard Access</h2>
      <p className="text-sm text-slate-600">Select suppliers and warehouses for each active company or branch assignment.</p>
      {!assignments.length && <p className="text-sm text-slate-500">This user has no active assignment in the current company.</p>}
      {isError && <p role="alert" className="text-sm text-red-700">Could not load suppliers and warehouses.</p>}
      {data && assignments.map((assignment) => <AssignmentForm key={assignment.branch_id || assignment.company_id}
        userId={user.id} assignment={assignment} choices={data} onSaved={onSaved} />)}
    </Card>
  );
}
