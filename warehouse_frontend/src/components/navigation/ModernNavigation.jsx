import { useEffect, useRef, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { PanelsTopLeft, LibraryBig, Warehouse, PackageOpen, Workflow, WalletCards, SlidersHorizontal, ChartNoAxesCombined, PanelLeft, Search, X, ChevronRight } from 'lucide-react';
import { useQuery } from '@tanstack/react-query';
import { useAppearance } from '../../store/appearance.store';
import { menuItems } from './TopMenu';
import { useVisibleMenu } from './section-access';
import { productsApi } from '../../modules/products/api/products.api';
import { vendorsApi } from '../../modules/vendors/api/vendors.api';
import { ringsApi } from '../../modules/rings/api/rings.api';
import { useAuthStore } from '../../store/auth.store';

const routes = (items) => items.flatMap((item) => item.items ? routes(item.items) : [item]);
const icons = { Dashboard: PanelsTopLeft, Masters: LibraryBig, Warehouse, Inventory: PackageOpen, Operations: Workflow, Finance: WalletCards, System: SlidersHorizontal, Reports: ChartNoAxesCombined };

function Rail() {
  const menu = useVisibleMenu(menuItems);
  const { pathname } = useLocation();
  const [openMenu, setOpenMenu] = useState(null);
  const rail = useRef(null);
  const triggers = useRef({});
  const activePath = routes(menu)
    .map(({ path }) => path)
    .filter((path) => pathname === path || pathname.startsWith(path + '/'))
    .sort((a, b) => b.length - a.length)[0];
  const selected = menu.find((module) => module.label === openMenu);
  const ModuleIcon = icons[openMenu];

  useEffect(() => {
    if (!openMenu) return;
    const outside = (event) => {
      if (!rail.current?.contains(event.target)) setOpenMenu(null);
    };
    const escape = (event) => {
      if (event.key !== 'Escape') return;
      setOpenMenu(null);
      triggers.current[openMenu]?.focus();
    };
    document.addEventListener('pointerdown', outside);
    document.addEventListener('keydown', escape);
    return () => {
      document.removeEventListener('pointerdown', outside);
      document.removeEventListener('keydown', escape);
    };
  }, [openMenu]);

  return (
    <aside ref={rail} aria-label="Module navigation"
      onPointerLeave={(event) => {
        if (event.pointerType !== 'touch' && !rail.current.contains(document.activeElement)) setOpenMenu(null);
      }}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget) && !event.currentTarget.matches(':hover')) setOpenMenu(null);
      }}
      className="sticky top-0 z-30 flex h-dvh shrink-0 self-start border-r border-blue-100 bg-blue-50 text-slate-700">
      <nav className="flex h-full w-12 shrink-0 flex-col items-center gap-1.5 overflow-y-auto bg-[#e8efff] py-3 sm:w-14" aria-label="Main navigation">
        <Link to="/dashboard" onClick={() => setOpenMenu(null)} aria-label="SLN WMS dashboard" className="mb-3 rounded-xl bg-blue-600 p-2 text-white"><Warehouse size={20} /></Link>
        {menu.map((module) => {
          const active = routes([module]).some(({ path }) => path === activePath);
          const Icon = icons[module.label];
          const className = `relative grid size-9 place-items-center rounded-xl outline-offset-2 transition-colors hover:bg-blue-100 hover:text-blue-800 ${active ? 'bg-blue-600 text-white shadow-md shadow-blue-600/25' : openMenu === module.label ? 'bg-blue-100 text-blue-800 ring-1 ring-inset ring-blue-200' : 'text-blue-800/80'}`;
          const indicator = active && <span aria-hidden="true" className="absolute -left-1.5 h-4 w-0.5 rounded-full bg-blue-400" />;
          return module.path ? (
            <Link key={module.label} to={module.path} onPointerEnter={(event) => { if (event.pointerType === 'mouse') setOpenMenu(null); }} onClick={() => setOpenMenu(null)} aria-label={module.label} title={module.label} aria-current={active ? 'page' : undefined} className={className}><Icon size={18} />{indicator}</Link>
          ) : (
            <button key={module.label} ref={(node) => { triggers.current[module.label] = node; }} type="button"
              aria-label={module.label} title={module.label} aria-expanded={openMenu === module.label}
              aria-controls={openMenu === module.label ? 'modern-module-links' : undefined}
              onPointerEnter={(event) => {
                if (event.pointerType === 'mouse') setOpenMenu(module.label);
              }}
              onClick={(event) => {
                setOpenMenu(module.label);
                if (event.detail === 0) {
                  requestAnimationFrame(() => rail.current?.querySelector('#modern-module-links a')?.focus());
                }
              }}
              className={className}><Icon size={18} />{indicator}</button>
          );
        })}
      </nav>
      {selected && (
        <div id="modern-module-links" className="w-[clamp(9rem,21vw,14rem)] overflow-y-auto overscroll-contain border-l border-blue-100 bg-gradient-to-b from-[#f2f6ff] to-white p-2.5 text-slate-700 sm:p-3">
          <div className="mb-3 flex items-center justify-between border-b border-blue-100 px-2 pb-3">
            <h2 className="flex min-w-0 items-center gap-2 text-sm font-bold text-slate-900">
              <ModuleIcon size={17} className="shrink-0 text-blue-700" />
              {selected.label}
            </h2>
            <button type="button" aria-label="Close module links" className="rounded p-1 hover:bg-blue-100" onClick={() => {
              setOpenMenu(null);
              triggers.current[selected.label]?.focus();
            }}><X size={17} /></button>
          </div>
          {selected.items.map((group) => (
            <section key={group.label} className="mb-3">
              <h3 className="px-2 pb-1 pt-2 text-[10px] font-semibold uppercase tracking-wider text-slate-600">{group.label}</h3>
              {group.items.map(({ path, label, icon: Icon }) => (
                <Link key={path} to={path} onClick={() => setOpenMenu(null)} aria-current={path === activePath ? 'page' : undefined}
                  className={`group flex items-center gap-2 rounded-lg px-2 py-2 text-xs leading-5 transition-colors ${path === activePath ? 'bg-blue-100 font-semibold text-blue-800 ring-1 ring-inset ring-blue-200' : 'hover:bg-blue-50 hover:text-blue-900'}`}>
                  <Icon size={15} className="shrink-0 text-blue-700/80" /><span className="min-w-0 flex-1">{label}</span><ChevronRight size={13} className="shrink-0 opacity-0 group-hover:opacity-100 group-focus-visible:opacity-100" />
                </Link>
              ))}
            </section>
          ))}
        </div>
      )}
    </aside>
  );
}

const sources = [
  { label: 'Products', path: '/products', load: (search) => productsApi.list({ search, page_size: 5 }), name: (row) => row.sku + ' · ' + row.name },
  { label: 'Suppliers', path: '/suppliers', load: (search) => vendorsApi.list({ search, page_size: 5 }), name: (row) => row.name },
  { label: 'Inward', path: '/rings/inward', load: (search) => ringsApi.listDocuments({ search, page_size: 5, document_type: 'INWARD' }), name: (row) => row.document_number },
];

function SearchBar() {
  const menu = routes(useVisibleMenu(menuItems));
  const { railVisible, toggleRail } = useAppearance();
  const company = useAuthStore((state) => state.companyContext);
  const dialog = useRef(null);
  const [input, setInput] = useState('');
  const [search, setSearch] = useState('');
  const matches = menu.filter((item) => item.label.toLowerCase().includes(input.trim().toLowerCase()));
  useEffect(() => {
    const timer = setTimeout(() => setSearch(input.trim()), 250);
    return () => clearTimeout(timer);
  }, [input]);
  useEffect(() => {
    const open = (event) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        if (!dialog.current.open) dialog.current.showModal();
      }
    };
    document.addEventListener('keydown', open);
    return () => document.removeEventListener('keydown', open);
  }, []);
  const results = useQuery({
    queryKey: ['workspace-search', company, search],
    enabled: search.length >= 2,
    queryFn: async () => {
      const available = sources.filter((source) => menu.some((item) => item.path === source.path));
      const responses = await Promise.allSettled(available.map((source) => source.load(search)));
      return responses.map((response, index) => ({
        ...available[index], failed: response.status === 'rejected', rows: response.value?.items ?? [],
      }));
    },
  });
  return (
    <div className="flex shrink-0 items-center gap-1.5">
      <button type="button" aria-label={railVisible ? 'Hide navigation rail' : 'Show navigation rail'} aria-pressed={railVisible} onClick={toggleRail} className="rounded-lg p-2 text-slate-500 hover:bg-slate-100"><PanelLeft size={17} /></button>
      <button type="button" onClick={() => dialog.current.showModal()} aria-label="Search SKUs, GRNs, suppliers" className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white/70 px-2.5 py-1.5 text-xs text-slate-600">
        <Search size={16} /><span className="hidden min-[1700px]:block">Search SKUs, GRNs, suppliers...</span><kbd className="hidden rounded bg-slate-100 px-1.5 py-0.5 lg:inline">{navigator.platform.includes('Mac') ? '⌘K' : 'Ctrl K'}</kbd>
      </button>
      <dialog ref={dialog} onClose={() => setInput('')} className="m-auto w-[min(36rem,calc(100vw-2rem))] rounded-xl border border-slate-200 bg-white p-0 text-slate-900 shadow-2xl backdrop:bg-slate-900/40">
        <div className="flex items-center gap-3 border-b border-slate-200 px-4 py-3">
          <Search size={18} />
          <input autoFocus aria-label="Search workspace" value={input} onChange={(event) => setInput(event.target.value)} placeholder="Search SKUs, GRNs, suppliers..." className="min-w-0 flex-1 rounded-md p-1 text-sm" />
          <button type="button" aria-label="Close search" onClick={() => dialog.current.close()}><X size={18} /></button>
        </div>
        <div className="max-h-[55vh] space-y-3 overflow-y-auto p-3 text-sm">
          {input.trim().length >= 2 && (search !== input.trim() || results.isFetching) && <p role="status" className="px-2 text-slate-500">Searching…</p>}
          {search === input.trim() && search.length >= 2 && results.data?.map(({ label, path, rows, failed, name }) => (rows.length > 0 || failed) && (
            <section key={path}><h3 className="px-2 text-xs font-semibold text-slate-500">{label}</h3>
              {failed && <p className="px-2 py-1 text-slate-500">Results unavailable</p>}
              {rows.map((row) => <Link key={row.id} className="block rounded-md px-2 py-2 hover:bg-blue-50" to={`${path}/${row.id}`} onClick={() => dialog.current.close()}>{name(row)}</Link>)}
            </section>
          ))}
          {matches.length > 0 && <section><h3 className="px-2 text-xs font-semibold text-slate-500">Pages</h3>
            {matches.map(({ path, label }) => <Link key={path} className="block rounded-md px-2 py-2 hover:bg-blue-50" to={path} onClick={() => dialog.current.close()}>{label}</Link>)}
          </section>}
          {!matches.length && search === input.trim() && results.data?.every(({ rows, failed }) => !rows.length && !failed) && <p className="px-2 text-slate-500">No matches found</p>}
        </div>
      </dialog>
    </div>
  );
}

export default { Rail, Search: SearchBar };
