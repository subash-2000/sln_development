import { useState } from 'react';
import { useLocation } from 'react-router-dom';
import Breadcrumb from './Breadcrumb';
import { BreadcrumbContext } from './BreadcrumbContext';
import { menuItems } from './TopMenu';

const dashboard = { label: 'Dashboard', to: '/dashboard' };
const routes = menuItems.flatMap((section) =>
  (section.items || []).flatMap((group) =>
    (group.items || [group]).filter((item) => item.path).map((item) => ({
      label: item.label,
      to: item.path,
      section: section.label,
    })),
  ),
).sort((a, b) => b.to.length - a.to.length);

const fallbackGroups = {
  rings: 'Operations',
  logistics: 'Operations',
  inventory: 'Inventory',
  finance: 'Finance',
  billing: 'Finance',
  invoicing: 'Finance',
  reports: 'Reports',
  'supplier-stock': 'Inventory',
  'job-work': 'Operations',
};

const titleCase = (segment) => segment.replace(/[-_]/g, ' ').replace(/\b\w/g, (letter) => letter.toUpperCase());
const actionLabels = { new: 'New', edit: 'Edit', create: 'Create' };

export function trailFor(pathname, supplied) {
  const path = pathname.replace(/\/$/, '') || '/dashboard';
  if (path === '/dashboard') return [dashboard];
  const route = routes.find((item) => path === item.to || path.startsWith(`${item.to}/`));
  const parts = path.split('/').filter(Boolean);
  const section = route?.section || fallbackGroups[parts[0]];

  if (supplied.length) {
    const crumbs = supplied.filter((item) => item.to !== '/dashboard' && item.label !== 'Dashboard');
    if (section && crumbs[0]?.label !== section && crumbs[0]?.label !== 'Administration') {
      crumbs.unshift({ label: section });
    }
    if (route && path !== route.to) {
      const parent = crumbs.slice(0, -1).find((item) => item.label === route.label && !item.to);
      if (parent) crumbs[crumbs.indexOf(parent)] = { ...parent, to: route.to };
    }
    return [dashboard, ...crumbs];
  }

  const trail = [dashboard];
  if (section) trail.push({ label: section });
  if (route) {
    trail.push({ label: route.label, to: route.to });
    if (path !== route.to) {
      const leaf = parts.at(-1);
      trail.push({ label: actionLabels[leaf] || 'Details' });
    }
  } else {
    const leaf = parts.at(-1);
    trail.push({ label: /^[\da-f]{8}-[\da-f-]{27}$/i.test(leaf) ? 'Details' : titleCase(leaf) });
  }
  return trail;
}

export default function WorkspaceBreadcrumbs({ children }) {
  const { pathname } = useLocation();
  const [registered, register] = useState(null);
  return (
    <BreadcrumbContext.Provider value={register}>
      {registered?.pathname !== pathname && (
        <div className="mb-4"><Breadcrumb items={trailFor(pathname, [])} /></div>
      )}
      {children}
    </BreadcrumbContext.Provider>
  );
}
