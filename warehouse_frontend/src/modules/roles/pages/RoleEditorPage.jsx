import React, { useEffect, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useNavigate, useParams } from 'react-router-dom';
import PageHeader from '../../../components/common/PageHeader';
import Button from '../../../components/ui/Button';
import { useAuthStore } from '../../../store/auth.store';
import { rolesApi } from '../api/roles.api';
import { useCreateRole, useRole, useUpdateRole } from '../hooks/use-roles';

const actions = [
  ['View', ['read', 'view']],
  ['Create', ['create', 'write']],
  ['Edit', ['update', 'edit', 'write']],
  ['Delete', ['delete']],
  ['Edit Others', ['edit_others', 'update_others']],
  ['Delete Others', ['delete_others']],
  ['Export', ['export']],
  ['Other Actions', []],
];

const fieldClass = 'w-full min-w-0 rounded-lg border border-gray-200 bg-gray-50 px-3 py-2 text-sm text-gray-900 outline-none transition focus:border-primary-500 focus:bg-white focus:ring-2 focus:ring-primary-100 disabled:opacity-70 read-only:bg-gray-100';
const labelClass = 'grid min-w-0 gap-1.5 text-sm font-medium text-gray-700';
const selectionClass = 'inline-flex cursor-pointer items-center gap-2.5 rounded-lg border border-gray-200 bg-white px-3 py-2 font-medium text-gray-700 transition hover:border-primary-300 has-checked:border-primary-300 has-checked:bg-primary-50';

function matchesAction(code, index) {
  if (['reports.inventory', 'reports.financial', 'reports.sales', 'reports.vendor', 'reports.jobwork'].includes(code)) return index === 0;
  const suffix = code.split('.').at(-1);
  if (index === actions.length - 1) {
    return !actions.some(([, suffixes]) => suffixes.includes(suffix));
  }
  return actions[index][1].includes(suffix);
}

function PermissionCheckbox({ permissions, selected, onChange, label }) {
  const input = useRef(null);
  const count = permissions.filter((permission) => selected.has(permission.id)).length;
  useEffect(() => {
    input.current.indeterminate = count > 0 && count < permissions.length;
  }, [count, permissions.length]);

  return (
    <input
      ref={input}
      type="checkbox"
      className="size-[18px] shrink-0 cursor-pointer rounded align-middle accent-primary-600 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-600 disabled:cursor-default disabled:opacity-60"
      aria-label={label}
      title={permissions.length
        ? `${label}: ${permissions.map((permission) => permission.description || permission.code).join('; ')}`
        : `${label}: unavailable`}
      disabled={permissions.length === 0}
      checked={permissions.length > 0 && count === permissions.length}
      onChange={(event) => onChange(permissions, event.target.checked)}
    />
  );
}

function RoleForm({ role, catalog, editable, creating }) {
  const navigate = useNavigate();
  const create = useCreateRole();
  const update = useUpdateRole();
  const [code, setCode] = useState(role?.code || '');
  const [name, setName] = useState(role?.name || '');
  const [description, setDescription] = useState(role?.description || '');
  const [selected, setSelected] = useState(() => new Set(role?.permissions.filter((p) => p.is_active).map((p) => p.id)));
  const [error, setError] = useState('');
  const groups = new Map();
  for (const permission of catalog.filter((p) => p.is_active)) {
    const group = permission.module;
    if (!groups.has(group)) groups.set(group, []);
    groups.get(group).push(permission);
  }
  const saving = create.isPending || update.isPending;
  const available = [...groups.values()].flat();
  const commonAccess = available.filter((permission) => matchesAction(permission.code, 0));

  function togglePermissions(permissions, checked) {
    setSelected((previous) => {
      const next = new Set(previous);
      for (const { id } of permissions) {
        if (checked) next.add(id);
        else next.delete(id);
      }
      return next;
    });
  }

  async function submit(event) {
    event.preventDefault();
    if (!editable || saving) return;
    setError('');
    if (name.trim().length < 2 || (creating && code.trim().length < 2)) {
      setError('Enter a name and code of at least two characters.');
      return;
    }
    const data = { name: name.trim(), description: description.trim(), permission_ids: [...selected] };
    try {
      const saved = creating
        ? await create.mutateAsync({ ...data, code: code.trim() })
        : await update.mutateAsync({ id: role.id, data });
      navigate(`/roles/${saved.id}`);
    } catch (err) {
      setError(err.response?.data?.message || err.message || 'Unable to save role.');
    }
  }

  return (
    <form onSubmit={submit} className="min-w-0 space-y-4 rounded-xl border border-gray-200 bg-white p-4 sm:p-5">
      <fieldset disabled={!editable || saving} className="min-w-0 space-y-5">
        <div className="grid max-w-4xl gap-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
          <label className={labelClass}>Code
            <input className={fieldClass} required minLength={2} maxLength={50} readOnly={!creating} value={code} onChange={(e) => setCode(e.target.value)} />
          </label>
          <label className={labelClass}>Role name
            <input className={fieldClass} required minLength={2} maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />
          </label>
          <label className={`${labelClass} sm:col-span-2`}>Description
            <textarea rows={2} className={`${fieldClass} resize-y`} maxLength={500} value={description} onChange={(e) => setDescription(e.target.value)} />
          </label>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-gray-100 pt-4">
          <h2 id="role-permissions-heading" className="text-base font-semibold text-gray-900">Permissions</h2>
        {editable && (
          <div className="flex flex-wrap gap-2 text-sm">
            <label className={selectionClass}>
              <PermissionCheckbox permissions={commonAccess} selected={selected} onChange={togglePermissions} label="Common Access: View permissions" />
              Common Access (View)
            </label>
            <label className={selectionClass}>
              <PermissionCheckbox permissions={available} selected={selected} onChange={togglePermissions} label="Select All permissions" />
              Select All
            </label>
          </div>
        )}
        </div>
        <p id="role-permissions-help" className="text-xs text-gray-600">
          Shared Write permissions link Create and Edit. A dash marks an unavailable action.
        </p>
        <div className="max-w-full overflow-x-auto rounded-lg border border-gray-200 focus-visible:outline-2 focus-visible:outline-primary-600" role="region" aria-labelledby="role-permissions-heading" tabIndex={0}>
          <table aria-describedby="role-permissions-help" className="w-full min-w-[48rem] text-center text-sm">
            <thead className="bg-gray-50 text-xs text-gray-700">
              <tr>
                <th scope="col" className="sticky left-0 bg-gray-50 px-3 py-2 text-left">Module</th>
                <th scope="col" className="p-2">All</th>
                {actions.map(([label]) => <th key={label} scope="col" className="p-2">{label}</th>)}
              </tr>
            </thead>
            <tbody>
              {[...groups].map(([module, permissions]) => (
                <tr key={module} className="group border-t border-gray-100 hover:bg-gray-50">
                  <th scope="row" className="sticky left-0 bg-white px-3 py-2 text-left font-medium capitalize group-hover:bg-gray-50">{module.replaceAll('_', ' ')}</th>
                  <td className="p-2">
                    <PermissionCheckbox permissions={permissions} selected={selected} onChange={togglePermissions} label={`All ${module} permissions`} />
                  </td>
                  {actions.map(([label], index) => {
                    const matching = permissions.filter((permission) => matchesAction(permission.code, index));
                    return (
                      <td key={label} className="p-2">
                        {matching.length > 0
                          ? <PermissionCheckbox permissions={matching} selected={selected} onChange={togglePermissions} label={`${module} ${label}`} />
                          : <span className="text-gray-400" aria-label="Unavailable">—</span>}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </fieldset>
      {error && <p role="alert" className="text-red-700">{error}</p>}
      {editable && <div className="flex justify-end border-t border-gray-100 pt-4"><Button type="submit" isLoading={saving}>Save role</Button></div>}
    </form>
  );
}

export default function RoleEditorPage({ mode }) {
  const { id } = useParams();
  const canManage = useAuthStore((state) => state.user?.is_superuser === true);
  const creating = mode === 'create';
  const role = useRole(id);
  const catalog = useQuery({
    queryKey: ['permissions'],
    queryFn: rolesApi.permissions,
    enabled: !creating || canManage,
  });
  const editable = canManage && mode !== 'view' && !role.data?.is_system_role;
  const title = creating ? 'Create Role' : mode === 'edit' ? 'Edit Role' : 'Role Permissions';
  return (
    <div className="min-w-0 space-y-3">
      <PageHeader
        title={title}
        breadcrumbs={[
          { label: 'Dashboard', to: '/dashboard' },
          { label: 'System' },
          { label: 'Roles', to: '/roles' },
          { label: title },
        ]}
      />
      {creating && !canManage ? <p>Only Super Admin can create roles.</p>
        : role.isError || catalog.isError ? <p role="alert">Unable to load role permissions.</p>
          : (!creating && !role.data) || !catalog.data ? <p>Loading permissions…</p>
            : <RoleForm key={`${mode}-${id || 'new'}`} role={role.data} catalog={catalog.data.items || []} editable={editable} creating={creating} />}
    </div>
  );
}
