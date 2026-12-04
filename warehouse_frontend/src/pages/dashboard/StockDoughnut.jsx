import { useState } from 'react';
import useDashboardEntrance from './use-dashboard-entrance';
import Card from '../../components/ui/Card';

const colors = ['#2563eb', '#0f9b88', '#7c3aed', '#db7706', '#0284c7', '#db4277', '#4f46e5', '#18864a'];
const number = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 3 });
const compactNumber = new Intl.NumberFormat('en-IN', { notation: 'compact', maximumFractionDigits: 1 });
const percent = new Intl.NumberFormat('en-IN', { style: 'percent', maximumFractionDigits: 1 });

export default function StockDoughnut({ title, rows, fallbackName, countKey, description = 'Current stock share by quantity' }) {
  const progress = useDashboardEntrance();
  const [metric, setMetric] = useState('on_hand');
  const [limit, setLimit] = useState(5);
  const [activeKey, setActiveKey] = useState(null);
  const ranked = (rows || []).map((row) => ({
    key: row.id ?? 'unassigned',
    label: row.name || fallbackName,
    sku: row.sku,
    value: Number(row[countKey || metric]),
  })).filter((row) => row.value > 0).sort((a, b) => b.value - a.value || a.label.localeCompare(b.label));
  const total = ranked.reduce((sum, row) => sum + row.value, 0);
  const slices = ranked.slice(0, limit).map((row, index) => ({ ...row, color: colors[index] }));
  if (ranked.length > limit) {
    slices.push({ key: 'other', label: `Other (${ranked.length - limit})`, color: '#94a3b8',
      value: ranked.slice(limit).reduce((sum, row) => sum + row.value, 0) });
  }
  const active = slices.find((row) => row.key === activeKey);
  let offset = 0;
  const arcs = slices.map((row) => {
    const start = offset;
    const length = row.value / total * 100;
    offset += length;
    return { ...row, start, length };
  });
  const centerValue = active?.value ?? (progress === 1 ? total : Math.trunc(total * progress));
  const centerText = number.format(centerValue);

  return (
    <Card className="min-w-0 p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div><h2 className="font-bold">{title}</h2><p className="text-xs text-slate-500">{description}</p></div>
        <div className="flex flex-wrap gap-1.5">
          {!countKey && <select aria-label={`${title} stock measure`} value={metric} onChange={(event) => { setMetric(event.target.value); setActiveKey(null); }}
            className="rounded-md border border-slate-200 bg-white px-2 py-1 text-xs">
            <option value="on_hand">On hand</option><option value="available">Available</option><option value="reserved">Reserved</option>
          </select>}
          <select aria-label={`${title} category limit`} value={limit} onChange={(event) => { setLimit(Number(event.target.value)); setActiveKey(null); }}
            className="rounded-md border border-slate-200 bg-white px-2 py-1 text-xs">
            {[3, 5, 8].map((count) => <option key={count} value={count}>Top {count}</option>)}
          </select>
        </div>
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-4">
          <div className="relative mx-auto size-[160px] max-w-full shrink-0" aria-hidden="true">
            <svg viewBox="0 0 160 160" className="absolute inset-0 block h-full w-full">
              <circle cx="80" cy="80" r="67" fill="none" stroke="#e2e8f0" strokeWidth="20" />
              {arcs.map((arc) => <circle key={arc.key} cx="80" cy="80" r="67" fill="none"
                transform="rotate(-90 80 80)" pathLength="100" stroke={arc.color} strokeWidth="20"
                strokeDasharray={`${arc.length * progress} 100`} strokeDashoffset={-arc.start * progress}
                opacity={active && active.key !== arc.key ? 0.35 : 1} />)}
            </svg>
            <div className="absolute inset-[24px] flex flex-col items-center justify-center gap-0.5 text-center leading-tight">
              <strong title={centerText} className="whitespace-nowrap text-base tabular-nums">
                {centerText.length > 11 ? compactNumber.format(centerValue) : centerText}
              </strong>
              <span className="whitespace-nowrap text-xs text-slate-500">
                {active ? percent.format(active.value / total) : countKey ? 'Dispatches' : 'Units'}
              </span>
            </div>
          </div>
          {total > 0 ? <ul className="min-w-44 flex-1 space-y-0.5">
            {slices.map((row) => <li key={row.key}>
              <button type="button" aria-pressed={activeKey === row.key} onClick={() => setActiveKey(activeKey === row.key ? null : row.key)}
                className={`flex w-full items-center gap-2 rounded px-1.5 py-1 text-left text-xs hover:bg-slate-50 ${activeKey === row.key ? 'bg-blue-50' : ''}`}>
                <span aria-hidden="true" className="size-2 shrink-0 rounded-full" style={{ backgroundColor: row.color }} />
                <span className="min-w-0 flex-1 break-words">{row.label}{row.sku && row.sku !== row.label && <span className="block text-slate-500">{row.sku}</span>}</span>
                <span className="shrink-0 text-right font-semibold">{number.format(row.value)} <span className="font-normal text-slate-500">{percent.format(row.value / total)}</span></span>
              </button>
            </li>)}
          </ul> : <p className="min-w-0 flex-1 text-sm text-slate-500">
            {countKey ? 'No completed dispatches match this period and filters.' : 'No positive stock quantities match these filters.'}
          </p>}
        </div>
    </Card>
  );
}
