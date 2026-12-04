import { useId, useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { ArrowDownLeft, ArrowUpRight, Boxes, PackageCheck, Plus } from 'lucide-react';
import { dashboardApi } from '../../modules/dashboard/api/dashboard.api';
import { useAuthStore } from '../../store/auth.store';
import { usePermission } from '../../components/navigation/section-access';
import useDashboardEntrance from './use-dashboard-entrance';
import StockDoughnut from './StockDoughnut';
import OperationsBreakdown from './OperationsBreakdown';
import Card from '../../components/ui/Card';
import Loader from '../../components/common/Loader';

const format = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 3 });
const sum = (rows, key) => rows.reduce((total, row) => total + Number(row[key] ?? 0), 0);
const dateLabel = (date) => new Date(date + 'T00:00:00Z').toLocaleDateString('en-IN', { timeZone: 'UTC', day: 'numeric', month: 'short' });

function linePath(points) {
  return points.map(([x, y], index) => {
    if (!index) return `M${x},${y}`;
    const [lastX, lastY] = points[index - 1];
    const middle = (x + lastX) / 2;
    return `C${middle},${lastY} ${middle},${y} ${x},${y}`;
  }).join(' ');
}

function Throughput({ points }) {
  const id = useId();
  const [hover, setHover] = useState(null);
  const max = Math.max(1, ...points.flatMap((point) => [Number(point.inward_kg), Number(point.outward_kg)]));
  const plot = (key) => points.map((point, i) => [i * 600 / (points.length - 1), 180 - 165 * Number(point[key]) / max]);
  const active = points[hover ?? points.length - 1];
  return (
    <Card className="min-w-0 p-4 sm:p-5">
      <h2 className="font-bold">Supply Chain Throughput</h2>
      <p className="mb-4 text-xs text-slate-500">Posted movements · Recorded gross weight in kg</p>
      <div className="relative">
        <svg viewBox="0 0 600 180" preserveAspectRatio="none" className="h-48 w-full sm:h-56" role="img" aria-label="Daily inward and outward gross weight">
          <defs>
            {[['inward', '#2563eb'], ['outward', '#10b981']].map(([key, color]) => (
              <linearGradient key={key} id={id + key} x1="0" y1="0" x2="0" y2="1">
                <stop stopColor={color} stopOpacity=".34" /><stop offset="100%" stopColor={color} stopOpacity=".04" />
              </linearGradient>
            ))}
          </defs>
          {[15, 70, 125, 180].map((y) => <line key={y} x1="0" x2="600" y1={y} y2={y} stroke="#e2e8f0" />)}
          {[['inward', '#2563eb'], ['outward', '#10b981']].map(([key, color]) => {
            const path = linePath(plot(key + '_kg'));
            return <g key={key}><path d={path + ' L600,180 L0,180 Z'} fill={`url(#${id + key})`} /><path d={path} fill="none" stroke={color} strokeWidth="2.5" vectorEffect="non-scaling-stroke" /></g>;
          })}
          {hover !== null && <line x1={hover * 600 / (points.length - 1)} x2={hover * 600 / (points.length - 1)} y1="0" y2="180" stroke="#94a3b8" />}
        </svg>
        <input type="range" min="0" max={points.length - 1} value={hover ?? points.length - 1} aria-label="Inspect movement date" aria-valuetext={`${dateLabel(active.date)}, inward ${format.format(active.inward_kg)} kg, outward ${format.format(active.outward_kg)} kg`}
          onChange={(event) => setHover(Number(event.target.value))} onBlur={() => setHover(null)}
          onPointerMove={(event) => {
            const rect = event.currentTarget.getBoundingClientRect();
            const fraction = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width));
            setHover(Math.round(fraction * (points.length - 1)));
          }}
          onPointerLeave={() => setHover(null)} className="absolute inset-0 h-full w-full cursor-crosshair opacity-0" />
        {hover !== null && <div className="pointer-events-none absolute top-1 right-1 rounded-lg bg-slate-900/95 px-3 py-2 text-xs text-white shadow-lg">
          <p className="mb-1 font-semibold">{dateLabel(active.date)}</p>
          <p>Inward · {format.format(active.inward_kg)} kg</p><p>Outward · {format.format(active.outward_kg)} kg</p>
        </div>}
      </div>
      <div className="mt-2 flex justify-between gap-2 text-xs text-slate-500">
        {[0, .25, .5, .75, 1].map((position) => {
          const point = points[Math.round(position * (points.length - 1))];
          return <span key={position}>{dateLabel(point.date)}</span>;
        })}
      </div>
      <div className="mt-4 flex gap-4 text-xs text-slate-600">
        <span className="flex items-center gap-1.5"><i className="size-2 rounded-full bg-blue-600" /> Inward</span>
        <span className="flex items-center gap-1.5"><i className="size-2 rounded-full bg-emerald-500" /> Outward</span>
      </div>
    </Card>
  );
}

function Metric({ label, value, detail, trend, icon: Icon, style, points, series }) {
  const progress = useDashboardEntrance();
  const peak = series && Math.max(1, ...points.map((point) => Number(point[series])));
  const spark = series && linePath(points.map((point, index) => [
    index * 72 / (points.length - 1), 25 - Number(point[series]) * 22 / peak,
  ]));
  return (
    <Card className={`min-w-0 p-3 ${style}`}>
      <div className="mb-1.5 flex flex-wrap items-center gap-x-2 gap-y-1">
        <span className="grid size-6 shrink-0 place-items-center rounded-md bg-white/80 text-blue-700"><Icon size={15} /></span>
        <p className="min-w-0 flex-1 text-xs font-semibold leading-tight text-slate-700">{label}</p>
        {trend != null && <span title="Compared with the previous period" className={`rounded-full px-1.5 py-0.5 text-[10px] font-semibold ${trend >= 0 ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'}`}>{trend > 0 ? '+' : ''}{trend.toFixed(1)}%</span>}
      </div>
      <div className="flex flex-wrap items-end justify-between gap-x-1">
        <strong className="break-all text-xl leading-tight">
          {value == null ? '?' : <>
            <span className="sr-only">{format.format(value)}</span>
            <span aria-hidden="true">{format.format(progress === 1 ? value : Math.trunc(Number(value) * progress))}</span>
          </>}
        </strong>
        {spark && <svg viewBox="0 0 72 28" className="ml-auto h-5 w-11 shrink-0 text-blue-600" aria-hidden="true"><path d={spark} fill="none" stroke="currentColor" strokeWidth="2" /></svg>}
      </div>
      <p className="mt-0.5 text-[11px] leading-tight text-slate-600">{detail}</p>
    </Card>
  );
}

export default function OperationsOverview() {
  const [days, setDays] = useState(90);
  const [filters, setFilters] = useState({});
  const company = useAuthStore((state) => state.companyContext);
  const viewerId = useAuthStore((state) => state.user?.id);
  const useGlobalScope = useAuthStore((state) => state.user?.is_superuser);
  const canInward = usePermission('logistics.inward');
  const canReadStock = usePermission('inventory.read');
  const options = useQuery({
    queryKey: ['dashboard', 'operations-options', viewerId, company],
    queryFn: dashboardApi.options,
    enabled: Boolean(company && viewerId),
  });
  const { data, isPending, isError, refetch, dataUpdatedAt } = useQuery({
    queryKey: ['dashboard', 'operations', viewerId, company, days, filters],
    queryFn: () => dashboardApi.operations(days, filters),
    enabled: Boolean(company && viewerId),
    refetchInterval: 30_000,
  });
  const delta = (current, previous) => previous ? (current - previous) * 100 / previous : null;
  const warehouses = data?.warehouses;

  return (
    <div className="modern-dashboard min-w-0">
    <div className="space-y-4 pb-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div><h1 className="text-2xl font-bold tracking-tight sm:text-3xl">Operations Overview</h1>
          {dataUpdatedAt > 0 && !isError && <p className="mt-1 flex items-center gap-2 text-xs text-slate-600"><span className="size-2 rounded-full bg-emerald-500 motion-safe:animate-pulse" />Live Sync · {new Date(dataUpdatedAt).toLocaleTimeString('en-IN', { timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit' })} IST</p>}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex min-w-0 flex-wrap items-center gap-2" role="group" aria-label="Dashboard filters">
        {[
          ['supplier_id', 'Supplier', options.data?.suppliers],
          ['warehouse_id', 'Warehouse', options.data?.warehouses.filter((row) => !filters.branch_id || row.branch_id === filters.branch_id)],
          ['branch_id', 'Branch', options.data?.branches],
        ].map(([key, label, choices]) => (
          <label key={key} className="min-w-0">
            <span className="sr-only">{label}</span>
            <select value={filters[key] || ''} disabled={options.isPending || options.isError}
              onChange={(event) => {
                const value = event.target.value || undefined;
                setFilters((current) => ({
                  ...current, [key]: value,
                  ...(key === 'branch_id' && { warehouse_id: undefined }),
                }));
              }}
              className="h-9 w-36 max-w-full rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-sm text-slate-900">
              <option value="">All {label.toLowerCase()}{label === 'Branch' ? 'es' : 's'}</option>
              {choices?.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}
            </select>
          </label>
        ))}
        {Object.values(filters).some(Boolean) && <button type="button" className="px-2 py-2 text-xs font-semibold text-blue-700" onClick={() => setFilters({})}>Clear filters</button>}
        {options.isError && <button type="button" className="text-xs text-red-700 underline" onClick={() => options.refetch()}>Could not load filters. Retry</button>}
          </div>
          <div className="flex rounded-lg border border-slate-200 bg-white p-1" role="group" aria-label="Movement period">
            {[7, 30, 90].map((period) => <button key={period} type="button" aria-pressed={days === period} onClick={() => setDays(period)} className={`rounded-md px-3 py-1.5 text-xs font-semibold ${days === period ? 'bg-blue-50 text-blue-700' : 'text-slate-600 hover:bg-slate-50'}`}>{period}D</button>)}
          </div>
          {canInward && <Link to="/rings/inward/new" className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-2 text-sm font-semibold text-white hover:bg-blue-700"><Plus size={16} />New Inward</Link>}
        </div>
      </header>
      {options.data && (!options.data.suppliers.length || !options.data.warehouses.length) && !useGlobalScope && (
        <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900">Your account needs a supplier and warehouse assignment to show dashboard data.</p>
      )}
      {isError && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">Could not load operations data. <button onClick={() => refetch()} className="font-semibold underline">Retry</button></div>}
      {isPending && <Loader />}
      {data && <>
        <div className="modern-kpis grid gap-3">
          <Metric label="Total Inventory" value={data.inventory} detail="Units on hand · Current" icon={Boxes} style="bg-gradient-to-br from-indigo-50 to-blue-100" />
          <Metric label="Outward Dispatch" value={sum(data.points, 'outward')} detail={`Dispatches · ${format.format(sum(data.points, 'outward_kg'))} kg`} trend={delta(sum(data.points, 'outward'), data.previous_outward)} series="outward_kg" points={data.points} icon={ArrowUpRight} style="bg-gradient-to-br from-sky-50 to-indigo-100" />
          <Metric label="Available Stock" value={warehouses && sum(warehouses, 'available')} detail="Units available (current)" icon={PackageCheck} style="bg-gradient-to-br from-white to-emerald-50" />
          <Metric label="Inward Volume" value={sum(data.points, 'inward')} detail={`Receipts · ${format.format(sum(data.points, 'inward_kg'))} kg`} trend={delta(sum(data.points, 'inward'), data.previous_inward)} series="inward_kg" points={data.points} icon={ArrowDownLeft} style="bg-gradient-to-br from-emerald-50 to-teal-100" />
        </div>
        <div className="modern-detail-grid grid gap-4">
          <StockDoughnut title="Supplier-wise Stock" rows={data.suppliers} fallbackName="Unassigned supplier" />
          <StockDoughnut title="Product-wise Stock" rows={data.products} fallbackName="Unnamed product" />
        </div>
        <div className="modern-chart-grid grid gap-4">
          <Throughput key={days} points={data.points} />
          <StockDoughnut title="Customer-wise Dispatches" rows={data.customer_dispatches}
            fallbackName="Unassigned customer" countKey="dispatches"
            description={`Completed dispatch counts over the last ${days} days`} />
        </div>
        <OperationsBreakdown suppliers={data.suppliers} warehouses={data.warehouses} days={days} />
        <div className="modern-detail-grid grid gap-4">
          <Card className="min-w-0 p-4">
            <h2 className="font-bold">Live Inward Stream</h2>
            {data.recent.length ? <div className="mt-3 overflow-x-auto"><table className="w-full text-left text-xs">
              <thead className="text-slate-500"><tr>{['Reference', 'Supplier', 'Gross weight', 'Status'].map((label) => <th key={label} scope="col" className="px-2 py-2">{label}</th>)}</tr></thead>
              <tbody>{data.recent.map((row) => <tr key={row.id} className="border-t border-slate-100">
                <td className="whitespace-nowrap px-2 py-2 font-mono">{canInward || canReadStock ? <Link className="text-blue-700 hover:underline" to={`/rings/inward/${row.id}`}>{row.document_number}</Link> : row.document_number}{row.grn && <span className="block text-slate-500">{row.grn}</span>}</td>
                <td className="px-2 py-2">{row.supplier || '—'}</td>
                <td className="whitespace-nowrap px-2 py-2">{format.format(row.gross_weight)} kg</td>
                <td className="px-2 py-2"><span className="whitespace-nowrap rounded-full bg-emerald-50 px-2 py-1 text-emerald-800">● Posted</span></td>
              </tr>)}</tbody>
            </table></div> : <p className="mt-3 text-sm text-slate-500">No posted inward receipts in this period.</p>}
          </Card>
          <Card className="min-w-0 p-4">
            <h2 className="font-bold">Critical Reorder Queue</h2>
            {data.queue.length ? <ul className="mt-3 divide-y divide-slate-100">{data.queue.map((row) => <li key={row.id} className="grid grid-cols-[1fr_minmax(4rem,1fr)_auto] items-center gap-3 py-2 text-xs">
              <span className="break-words font-mono font-semibold">{row.sku}</span>
              <div><progress className="h-2 w-full accent-blue-600" max={row.reorder_level} value={Math.max(0, row.available)} aria-label={`${row.sku} available versus reorder level`} /><span className="block text-slate-500">{format.format(row.available)} / {format.format(row.reorder_level)}</span></div>
              {canInward && <Link to="/rings/inward/new" state={{ restockSku: row.sku }} className="rounded-md border border-blue-200 px-2 py-1 text-blue-700 hover:bg-blue-50">Restock</Link>}
            </li>)}</ul> : <p className="mt-3 text-sm text-slate-500">No SKUs below their reorder level.</p>}
          </Card>
        </div>
      </>}
    </div>
    </div>
  );
}
