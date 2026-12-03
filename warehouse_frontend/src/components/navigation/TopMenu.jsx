import React, { useState, useRef, useEffect } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import { 
  LayoutDashboard, 
  Users, 
  Building2, 
  GitBranch, 
  Truck, 
  Package, 
  Warehouse, 
  MapPin,
  Layers,
  Box,
  BarChart3, 
  Settings,
  Boxes,
  Shield,
  ShieldCheck,
  UserCircle,
  Store,
  History,
  BookOpen,
  Database,
  Receipt,
  FileSpreadsheet,
  RotateCcw,
  ClipboardList,
  FileText,
  FileCheck2,
  ArrowDownLeft,
  ArrowUpRight,
  ChevronDown,
  ChevronRight
} from 'lucide-react';
import { clsx } from 'clsx';

import { useVisibleMenu } from './section-access';

export const menuItems = [
  { icon: LayoutDashboard, label: 'Dashboard', path: '/dashboard' },
  { 
    label: 'Masters', 
    items: [
      { 
        label: 'Entity Management', 
        items: [
          { icon: Building2, label: 'Companies', description: 'Manage legal entities and GSTINs', path: '/companies' },
          { icon: GitBranch, label: 'Branches', description: 'Manage company sites', path: '/branches' },
        ]
      },
      { 
        label: 'Business Partners', 
        items: [
          { icon: Users, label: 'Suppliers', description: 'Manage vendors and packaging', path: '/suppliers' },
          { icon: UserCircle, label: 'Customers', description: 'Manage customer accounts', path: '/customers' },
          { icon: FileSpreadsheet, label: 'Supplier Pricing Master', description: 'Set supplier service rates', path: '/finance/customer-pricing' },
          { icon: Store, label: 'Buyers', description: 'Manage buyers and supplier links', path: '/buyers' },
          { icon: Truck, label: 'Transport', description: 'Manage carriers and vehicles', path: '/transport' },
        ]
      },
      { 
        label: 'Inventory Items', 
        items: [
          { icon: Package, label: 'Products', description: 'Manage SKUs, weights and HSN codes', path: '/products' },
          { icon: LayoutDashboard, label: 'Product Categories', description: 'Organize the product catalog', path: '/products/categories' },
          { icon: Database, label: 'Units of Measure', description: 'Manage stock units', path: '/products/uom' },
        ]
      },
    ]
  },
  { 
    label: 'Warehouse', 
    items: [
      { 
        label: 'Storage Structure', 
        items: [
          { icon: Warehouse, label: 'Warehouses', description: 'Manage storage facilities', path: '/warehouses' },
          { icon: MapPin, label: 'Zones & Locations', description: 'Organize warehouse locations', path: '/locations' },
          { icon: Layers, label: 'Racks', description: 'Manage storage racks', path: '/racks' },
          { icon: Box, label: 'Bins', description: 'Manage bin locations', path: '/bins' },
        ]
      },
      {
        label: 'Return Mgmt',
        items: [
          { icon: RotateCcw, label: 'Returns & Rejections', description: 'Track returned and rejected stock', path: '/rejection-returns' },
        ]
      }
    ]
  },
  { 
    label: 'Inventory', 
    items: [
      { 
        label: 'Stock Views', 
        items: [
          { icon: Boxes, label: 'Current Stock', path: '/inventory/stock' },
        ]
      },
      { 
        label: 'Movement', 
        items: [
          { icon: History, label: 'Transactions', path: '/inventory/transactions' },
          { icon: BookOpen, label: 'Stock Ledger', path: '/inventory/ledger' },
        ]
      },
    ]
  },
  {
    label: 'Operations',
    items: [
      {
        label: 'Warehouse',
        items: [
          { icon: ArrowDownLeft, label: 'Inward', path: '/rings/inward' },
          { icon: ClipboardList, label: 'Picking List', path: '/rings/picks' },
          { icon: FileText, label: 'Dispatch / Challan', path: '/rings/dispatch' },
          { icon: Truck, label: 'Dispatch Control', path: '/logistics/dispatch' },
          { icon: Boxes, label: 'Stock Closing', path: '/rings/stock' },
        ]
      },
    ]
  },
  {
    label: 'Finance',
    items: [
      { 
        label: 'BILLING & TAX', 
        items: [
          { icon: Receipt, label: 'Billing Documents', path: '/finance/billing' },
          { icon: FileCheck2, label: 'E-Invoice & E-Way Bill', path: '/finance/einvoice' },
          { icon: FileText, label: 'GST Reports', path: '/finance/invoicing/gst-reports' },
          { icon: Receipt, label: 'Credit & Debit Notes', path: '/finance/credit-debit' },
          { icon: FileText, label: 'Sales Tax Invoice Tracking', path: '/finance/sales-tax-invoices' },
        ]
      },
    ]
  },
  {
    label: 'System',
    items: [
      { 
        label: 'Monitoring', 
        items: [
          { icon: BarChart3, label: 'Analytics Reports', path: '/reports' },
          { icon: History, label: 'Audit Trail', path: '/audit' },
          { icon: Database, label: 'Data Migration', path: '/migration' },
        ]
      },
      { 
        label: 'Administration', 
        items: [
          { icon: Users, label: 'User Management', path: '/users' },
          { icon: Shield, label: 'Role Definitions', path: '/roles' },
          { icon: ShieldCheck, label: 'Access Control', path: '/roles/permissions' },
          { icon: Settings, label: 'System Settings', path: '/settings' },
        ]
      },
    ]
  },
  {
    label: 'Reports',
    items: [
      {
        label: 'Logistics & Movement',
        items: [
          { icon: Truck, label: 'Vehicle Reports', description: 'Review incoming and outgoing trips', path: '/reports/vehicles' },
          { icon: ArrowDownLeft, label: 'Inward Reports', description: 'Review incoming stock and GRNs', path: '/reports/inward' },
          { icon: ArrowUpRight, label: 'Outward Reports', description: 'Review stock dispatches', path: '/reports/outward' },
        ]
      },
      {
        label: 'Stock & Finance',
        items: [
          { icon: Boxes, label: 'Daily Stock Reports', description: 'Review stock balances and movements', path: '/reports/daily-stock' },
          { icon: Building2, label: 'Supplier Reports', description: 'Review stock by supplier', path: '/reports/supplier-wise' },
          { icon: BarChart3, label: 'Sales Report', description: 'Review challans and supplier invoices', path: '/rings/sales' },
          { icon: FileSpreadsheet, label: 'Invoice Reports', description: 'Review invoices and tax totals', path: '/reports/invoices' },
        ]
      }
    ]
  },
];

const TopMenu = () => {
  const visibleMenu = useVisibleMenu(menuItems);
  const [activeMenu, setActiveMenu] = useState(null);
  const location = useLocation();

  const handleMouseEnter = (label) => setActiveMenu(label);
  const handleMouseLeave = () => setActiveMenu(null);

  const isItemActive = (item) => {
    if (item.path === location.pathname) return true;
    if (item.items) {
      return item.items.some(sub => {
        if (sub.path === location.pathname) return true;
        if (sub.items) return sub.items.some(deepSub => location.pathname.startsWith(deepSub.path));
        return sub.path && location.pathname.startsWith(sub.path);
      });
    }
    return false;
  };

  return (
    <nav
      aria-label="Main navigation"
      className="main-navigation flex min-h-11 flex-wrap items-center gap-1 whitespace-nowrap xl:flex-nowrap"
      onMouseEnter={() => {
        const focusedSelect = document.activeElement?.closest('select');
        focusedSelect?.blur();
      }}
    >
      {visibleMenu.map((item, index) => (
        <div 
          key={item.label}
          className="relative flex items-center h-full group"
          onMouseEnter={() => handleMouseEnter(item.label)}
          onMouseLeave={handleMouseLeave}
        >
          {item.items ? (
            <div className={clsx(
              "flex items-center px-3 py-1.5 rounded-lg text-sm font-medium transition-colors cursor-default",
              isItemActive(item) 
                ? "text-primary-700 bg-primary-50/50" 
                : "text-gray-600 group-hover:text-gray-900 group-hover:bg-gray-50"
            )}>
              <span>{item.label}</span>
              <ChevronDown size={14} className={clsx("ml-1.5 transition-transform duration-200", activeMenu === item.label && "rotate-180")} />
            </div>
          ) : (
            <NavLink
              to={item.path}
              className={({ isActive }) => clsx(
                "flex items-center px-3 py-1.5 rounded-lg text-sm font-medium transition-colors",
                isActive 
                  ? "text-primary-700 bg-primary-50/50" 
                  : "text-gray-600 hover:text-gray-900 hover:bg-gray-50"
              )}
            >
              {item.icon && <item.icon size={16} className="mr-2" />}
              <span>{item.label}</span>
            </NavLink>
          )}

          {/* Mega Dropdown Structure */}
          {item.items && activeMenu === item.label && (
            <div className={clsx(
              "absolute top-full mt-0 pt-1 z-50 animate-in fade-in slide-in-from-top-1 duration-150",
              index > visibleMenu.length - 2 ? "right-0" : "left-0"
            )}>
              <div className="bg-white border border-gray-100 rounded-xl shadow-xl p-2.5 flex gap-2 min-w-[280px] max-w-[calc(100vw-2rem)]">
                {item.items.map((group) => (
                  <div key={group.label} className="flex-1 min-w-0 space-y-1.5">
                    <h5 className="px-3 text-[10px] font-bold text-gray-400 uppercase tracking-widest mb-1.5 border-b border-gray-50 pb-1">
                      {group.label}
                    </h5>
                    <div className="space-y-0.5">
                      {group.items.map((subItem) => {
                        const Icon = subItem.icon;
                        const isSubActive = location.pathname === subItem.path;
                        return (
                          <NavLink
                            key={subItem.path}
                            to={subItem.path}
                            onClick={() => setActiveMenu(null)}
                            className={clsx(
                              "flex items-center px-3 py-1.5 text-sm rounded-lg transition-colors",
                              subItem.description && "min-w-52 gap-2",
                              isSubActive 
                                ? "bg-primary-50 text-primary-700 font-semibold" 
                                : "text-gray-600 hover:bg-gray-50 hover:text-gray-900"
                            )}
                          >
                            <Icon size={14} className={clsx("shrink-0", !subItem.description && "mr-2.5", isSubActive ? "text-primary-600" : "text-gray-400")} />
                            <span className="min-w-0">
                              <span className="block truncate">{subItem.label}</span>
                              {subItem.description && (
                                <span className="block truncate text-xs font-normal text-gray-500">{subItem.description}</span>
                              )}
                            </span>
                          </NavLink>
                        );
                      })}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      ))}
    </nav>
  );
};

export default TopMenu;
