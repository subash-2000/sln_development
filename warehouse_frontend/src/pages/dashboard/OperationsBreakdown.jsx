import { useState } from 'react';
import { Building2, Search, Warehouse } from 'lucide-react';
import Card from '../../components/ui/Card';

const number = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 3 });
const metrics = [
  ['on_hand', 'On hand'],
  ['available', 'Available'],
  ['reserved', 'Reserved'],
  ['skus', 'Stocked SKUs'],
  ['inward', 'Receipts'],
  ['outward', 'Dispatches'],
  ['inward_kg', 'Received kg'],
  ['outward_kg', 'Dispatched kg'],
];

export default function OperationsBreakdown({ suppliers = [], warehouses = [], days }) {
  const [view, setView] = useState('suppliers');
  const [search, setSearch] = useState('');
  const [sort, setSort] = useState({ key: 'on_hand', direction: -1 });
  const rows = view === 'suppliers' ? suppliers : warehouses;
  const label = view === 'suppliers' ? 'Supplier' : 'Warehouse';
  const name = (row) => row.name || `Unassigned ${label.toLowerCase()}`;
  const visible = rows.filter((row) => name(row).toLowerCase().includes(search.trim().toLowerCase()))
    .sort((left, right) => (sort.key === 'name'
      ? name(left).localeCompare(name(right))
      : Number(left[sort.key]) - Number(right[sort.key])) * sort.direction || name(left).localeCompare(name(right)));
  const total = rows.reduce((acc, row) => acc + Number(row.on_hand), 0);
  const summary = [
    ['On hand', total],
    ['Available', rows.reduce((acc, row) => acc + Number(row.available), 0)],
    ['Reserved', rows.reduce((acc, row) => acc + Number(row.reserved), 0)],
    [`Active in ${days} days`, rows.filter((row) => row.id && (row.inward || row.outward)).length],
  ];
  function changeSort(key) {
    setSort((current) => ({
      key,
      direction: current.key === key ? -current.direction : key === 'name' ? 1 : -1,
    }));
  }
  return (
    <Card className="min-w-0 p-4 sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="font-bold">Supplier & Warehouse Analysis</h2>
          <p className="text-xs text-slate-500">Current stock and posted movements over the last {days} days</p>
        </div>
        <div role="group" aria-label="Analyze by" className="flex flex-wrap gap-1 rounded-lg bg-slate-100 p-1">
          {[['suppliers', 'By supplier', Building2], ['warehouses', 'By warehouse', Warehouse]].map(([value, text, Icon]) => (
            <button key={value} type="button" aria-pressed={view === value} onClick={() => { setView(value); setSearch(''); }}
              className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-semibold ${view === value ? 'bg-white text-blue-700 shadow-xs' : 'text-slate-600 hover:text-slate-900'}`}>
              <Icon size={14} />{text}
            </button>
          ))}
        </div>
      </div>
      <dl className="my-4 grid grid-cols-2 gap-2 rounded-xl bg-slate-50 p-3 sm:grid-cols-4">
        {summary.map(([title, value]) => <div key={title}><dt className="text-xs text-slate-500">{title}</dt><dd className="font-semibold">{number.format(value)}</dd></div>)}
      </dl>
      <label className="mb-3 flex w-full max-w-64 items-center gap-2 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs text-slate-500">
        <Search size={15} className="shrink-0" />
        <input aria-label={`Filter by ${label.toLowerCase()} name`} placeholder={`Search ${view}…`} value={search} onChange={(event) => setSearch(event.target.value)} className="w-full min-w-0 rounded-sm text-slate-900" />
      </label>
      {visible.length ? <div className="overflow-x-auto rounded-lg border border-slate-200">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 text-slate-600"><tr>
            {[['name', label], ...metrics].map(([key, title]) => (
              <th key={key} scope="col" aria-sort={sort.key === key ? (sort.direction === 1 ? 'ascending' : 'descending') : 'none'}
                className={`whitespace-nowrap px-3 py-2 ${key === 'name' ? '' : 'text-right'}`}>
                <button type="button" onClick={() => changeSort(key)}>{title}{sort.key === key && <span aria-hidden="true"> {sort.direction === 1 ? '↑' : '↓'}</span>}</button>
              </th>
            ))}
          </tr></thead>
          <tbody>{visible.map((row) => {
            const share = total > 0 ? Math.max(0, Math.min(100, Number(row.on_hand) / total * 100)) : 0;
            return <tr key={row.id ?? 'unassigned'} className="border-t border-slate-100 hover:bg-slate-50">
              <th scope="row" className="min-w-36 px-3 py-2 font-medium">
                {name(row)}
                {share > 0 && <progress aria-label={`${name(row)} share of on-hand stock`} title={`${share.toFixed(1)}% of on-hand stock`} className="mt-1 block h-1 w-16 accent-blue-600" max="100" value={share} />}
              </th>
              {metrics.map(([key]) => <td key={key} className="whitespace-nowrap px-3 py-2 text-right tabular-nums">{number.format(row[key])}</td>)}
            </tr>;
          })}</tbody>
        </table>
      </div> : <p className="py-3 text-sm text-slate-500">{search.trim() ? 'No matching records.' : 'No stock or posted movements to show.'}</p>}
    </Card>
  );
}
