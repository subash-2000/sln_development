import React, { useCallback, useEffect } from 'react';
import { useListState } from '../../../hooks/use-list-state';
import { useStock } from '../hooks/use-inventory';
import ListPage from '../../../components/tables/ListPage';
import { useVendors } from '../../vendors/hooks/use-vendors';
import { useAuthStore } from '../../../store/auth.store';
import InventoryMasterExportMenu from '../components/InventoryMasterExportMenu';
import StockListToolbar from '../components/StockListToolbar';
import { inventoryApi } from '../api/inventory.api';
import StatusBadge from '../../../components/ui/StatusBadge';
import { Eye } from 'lucide-react';
import { Link } from 'react-router-dom';

const StockListPage = () => {
  const initialColumns = [
    { key: 'product_name', label: 'Product / SKU', sortable: true, render: (name, row) => (
      <span>{row.batch_number
        ? <Link className="font-semibold text-primary-700 hover:underline" to={`/inventory/lots/${encodeURIComponent(row.batch_number)}`}>{name || row.sku}</Link>
        : name || row.sku}
        {row.sku && name && row.sku !== name && <span className="text-gray-500"> / {row.sku}</span>}</span>
    ) },
    { key: 'challan_number', label: 'Challan Number', widthClass: 'w-28' },
    { key: 'vendor_name', label: 'Supplier' },
    { key: 'warehouse_name', label: 'Warehouse / Location', render: (name, row) => (
      <span>{name}{row.location_name && <span className="text-gray-500">{name && ' / '}{row.location_name}</span>}</span>
    ) },
    { key: 'quantity_on_hand', label: 'Total Qty', type: 'quantity', widthClass: 'w-28' },
    { key: 'quantity_available', label: 'Available Qty', type: 'quantity', widthClass: 'w-28', className: 'text-emerald-700' },
    { key: 'quantity_reserved', label: 'Reserved Qty', type: 'quantity', widthClass: 'w-28' },
    { key: 'uom_code', label: 'Unit', widthClass: 'w-20' },
    { key: 'age_label', label: 'Age', widthClass: 'w-24' },
    {
      key: 'age_status',
      label: 'Stock status',
      widthClass: 'w-28',
      render: (value) => <StatusBadge status={value} className="whitespace-nowrap" />,
    },
    { key: 'last_movement_at', label: 'Updated', type: 'datetime' },
  ];

  const list = useListState({
    initialColumns
  });

  const vendorId = useAuthStore((s) => s.vendorContext) || '';
  const productId = list.filters.product_id || '';

  const handleProductChange = useCallback(
    (id) => {
      list.setFilters(id ? { product_id: id } : {});
    },
    [list.setFilters]
  );

  const { data: vendorsData } = useVendors({ page_size: 200 });
  const { data, isLoading, isFetching, error, refetch } = useStock({ ...list.params, by_challan: true });

  useEffect(() => {
    inventoryApi.warmInventoryMasterExport('ALL');
  }, []);

  useEffect(() => {
    const vendor = (vendorsData?.items || []).find((v) => v.id === vendorId);
    const code = vendor?.code?.toUpperCase();
    if (code && ['AASHITA', 'MANU', 'NHB'].includes(code)) {
      inventoryApi.warmInventoryMasterExport(code);
    }
  }, [vendorId, vendorsData]);

  return (
    <ListPage
      title="Current Stock"
      description="On-hand, available and reserved quantities across all warehouses."
      breadcrumbs={[
        { label: 'Dashboard', to: '/dashboard' }, 
        { label: 'Inventory' }, 
        { label: 'Stock' }
      ]}
      canCreate={false}
      singleLine
      metrics={(rows) => [
        ['SKUs on this page', new Set(rows.map((row) => row.sku).filter(Boolean)).size],
        ['Available stock on this page', rows.reduce((sum, row) => sum + Number(row.quantity_available || 0), 0)],
        ['Reserved stock on this page', rows.reduce((sum, row) => sum + Number(row.quantity_reserved || 0), 0)],
        ['Low stock on this page', rows.filter((row) => Number(row.quantity_available) <= 100).length],
      ]}
      headerActions={<InventoryMasterExportMenu vendorId={vendorId} vendors={vendorsData?.items || []} onImported={refetch} />}
      customToolbar={(pills) => (
        <StockListToolbar
          searchPlaceholder="Search challan or reference..."
          searchValue={list.searchInput}
          onSearchChange={list.setSearchInput}
          productId={productId}
          onProductChange={handleProductChange}
          columns={list.columns}
          onToggleColumn={list.toggleColumn}
          onRefresh={refetch}
          quickFilterControl={pills}
        />
      )}
      quickFilters={[
        { value: 'ALL', label: 'All Stock' },
        { value: 'AVAILABLE', label: 'Available' },
        { value: 'RESERVED', label: 'Reserved' },
        { value: 'LOW_STOCK', label: 'Low Stock' },
      ]}
      quickFilterValue={list.status}
      onQuickFilterChange={list.setStatus}
      columns={list.columns}
      onToggleColumn={list.toggleColumn}
      rows={data?.items || []}
      isLoading={isLoading}
      isFetching={isFetching}
      error={error}
      onRetry={refetch}
      sorting={{ key: list.sortBy, order: list.sortOrder }}
      onSort={list.handleSort}
      hasActiveFilters={list.hasActiveFilters || Boolean(productId)}
      emptyTitle="No stock records found"
      pagination={{
        currentPage: list.page,
        pageSize: list.pageSize,
        totalRecords: data?.pagination?.total || 0,
        onPageChange: list.setPage,
        onPageSizeChange: list.setPageSize,
      }}
      actions={(row) => row.batch_number && <Link aria-label="View lot details"
        className="rounded-lg p-1.5 text-primary-600 hover:bg-primary-100"
        to={`/inventory/lots/${encodeURIComponent(row.batch_number)}`}><Eye size={15} /></Link>}
    />
  );
};

export default StockListPage;
