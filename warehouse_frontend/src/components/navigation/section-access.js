import { useAuthStore } from '../../store/auth.store';

const visibility = {
  '/rings/inward': ['logistics.inward', 'inventory.read'],
  '/rings/picks': ['logistics.outward', 'inventory.read'],
  '/rings/dispatch': ['logistics.outward', 'inventory.read'],
  '/logistics/dispatch': ['logistics.outward', 'logistics.transport'],
  '/rings/stock': ['inventory.read', 'logistics.inward'],
  '/finance/billing': ['billing.read'],
  '/billing': ['billing.read'],
  '/invoicing': ['invoice.read'],
  '/finance/einvoice': ['invoice.read'],
  '/finance/invoicing/gst-reports': ['reports.financial', 'invoice.read'],
  '/finance/credit-debit': ['invoice.read'],
  '/finance/sales-tax-invoices': ['invoice.read'],
};

export function usePermission(code) {
  return useAuthStore((state) => state.hasPermission(code));
}

export function useVisibleMenu(menu) {
  const permissions = useAuthStore((state) => state.permissions);
  const isSuperuser = useAuthStore((state) => state.user?.is_superuser);

  function filterItems(items) {
    return items.flatMap((item) => {
      if (item.items) {
        const children = filterItems(item.items);
        return children.length ? [{ ...item, items: children }] : [];
      }
      const required = visibility[item.path];
      return !required || isSuperuser || permissions.includes('*') ||
        required.some((code) => permissions.includes(code)) ? [item] : [];
    });
  }

  return filterItems(menu);
}
