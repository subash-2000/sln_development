import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useListState } from '../../../hooks/use-list-state';
import ListPage from '../../../components/tables/ListPage';
import RowActions from '../../../components/tables/RowActions';
import ConfirmDialog from '../../../components/modals/ConfirmDialog';
import { useDeleteRingsInward, useRingsDocuments } from '../hooks/use-rings';

import { usePermission } from '../../../components/navigation/section-access';

const indiaDay = (value) => new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Kolkata' }).format(value);
const dateFilterClass = 'h-9 w-28 min-w-0 rounded-lg border border-gray-200 bg-gray-50 px-2 text-xs';

const RingsInwardPage = () => {
  const canEdit = usePermission('operations.inward.edit');
  const canDelete = usePermission('operations.inward.delete');
  const navigate = useNavigate();
  const [deleteTarget, setDeleteTarget] = useState(null);
  const deleteInward = useDeleteRingsInward();
  const initialColumns = [
    { key: 'document_number', label: 'Reference', sortable: true, widthClass: 'w-40' },
    { key: 'created_at', label: 'Date', type: 'datetime', sortable: true },
    { key: 'vendor_name', label: 'Supplier' },
    { key: 'warehouse_name', label: 'Warehouse' },
    { key: 'supplier_document_number', label: 'Source Doc', widthClass: 'w-40' },
    { key: 'transporter_name', label: 'Transporter' },
    { key: 'packing_weight', label: 'Packing Wt' },
    { key: 'gross_weight', label: 'Gross Wt' },
    { key: 'status', label: 'Status', type: 'status' },
  ];
  const list = useListState({ defaultSortBy: 'created_at', defaultSortOrder: 'desc', initialColumns });
  const { data, isLoading, isFetching, error, refetch } = useRingsDocuments({
    ...list.params,
    document_type: 'INWARD',
  });

  return (
    <>
    <ListPage
      title="Inward Transactions"
      description="Manage material receipts and inbound stock movements."
      breadcrumbs={[
        { label: 'Dashboard', to: '/dashboard' },
        { label: 'Operations' },
        { label: 'Inward' },
      ]}
      createTo="/rings/inward/new"
      createLabel="New Inward"
      canCreate
      singleLine
      searchWidthClass="w-full xl:w-48 2xl:w-60"
      searchPlaceholder="Search by transaction number or reference..."
      searchValue={list.searchInput}
      onSearchChange={list.setSearchInput}
      onRefresh={refetch}
      inlineFilters={
        <div className="flex items-center gap-2" role="group" aria-label="Date range">
          <label className="flex items-center gap-1.5 whitespace-nowrap text-xs font-medium text-gray-700">
            From
            <input type="date" className={dateFilterClass} value={list.filters.date_from || ''}
              max={list.filters.date_to || undefined}
              onChange={(event) => list.setFilters({ ...list.filters, date_from: event.target.value })} />
          </label>
          <label className="flex items-center gap-1.5 whitespace-nowrap text-xs font-medium text-gray-700">
            To
            <input type="date" className={dateFilterClass} value={list.filters.date_to || ''}
              min={list.filters.date_from || undefined}
              onChange={(event) => list.setFilters({ ...list.filters, date_to: event.target.value })} />
          </label>
        </div>
      }
      quickFilters={[
        { value: 'ALL', label: 'All' },
        { value: 'DRAFT', label: 'Draft' },
        { value: 'POSTED', label: 'Completed' },
      ]}
      quickFilterValue={list.status}
      onQuickFilterChange={list.setStatus}
      columns={list.columns}
      onToggleColumn={list.toggleColumn}
      actions={(row) => (
        <RowActions
          actions={[
            { type: 'view', label: 'View Details', onClick: () => navigate(`/rings/inward/${row.id}`) },
            { type: 'edit', label: 'Edit Inward', onClick: () => navigate(`/rings/inward/${row.id}/edit`), hidden: !canEdit || row.status === 'CANCELLED' },
            { type: 'delete', label: 'Delete Inward', onClick: () => setDeleteTarget(row), variant: 'danger', hidden: !canDelete },
          ]}
        />
      )}
      metrics={(rows, total) => [
        ['Matching inwards', total],
        ['Drafts on this page', rows.filter((row) => row.status === 'DRAFT').length],
        ['Completed today on this page', rows.filter((row) => row.status === 'POSTED' && row.created_at && indiaDay(new Date(row.created_at)) === indiaDay(new Date())).length],
        ['Gross weight on this page (kg)', rows.reduce((sum, row) => sum + Number(row.gross_weight || 0), 0)],
      ]}
      rows={data?.items || []}
      isLoading={isLoading}
      isFetching={isFetching}
      error={error}
      onRetry={refetch}
      sorting={{ key: list.sortBy, order: list.sortOrder }}
      onSort={list.handleSort}
      onRowClick={(row) => navigate(`/rings/inward/${row.id}`)}
      emptyTitle="No inward transactions found"
      pagination={{
        currentPage: list.page,
        pageSize: list.pageSize,
        totalRecords: data?.pagination?.total || 0,
        onPageChange: list.setPage,
        onPageSizeChange: list.setPageSize,
      }}
    />
    <ConfirmDialog
      open={!!deleteTarget}
      title="Delete inward transaction?"
      description={
        deleteTarget
          ? `This will permanently delete ${deleteTarget.document_number}, reverse its posted stock, and remove it from inward reports. If its stock was picked or dispatched, delete that dependent outward transaction first.`
          : ''
      }
      confirmLabel="Permanently delete"
      isLoading={deleteInward.isPending}
      onClose={() => setDeleteTarget(null)}
      onConfirm={async () => {
        try {
          await deleteInward.mutateAsync(deleteTarget.id);
          setDeleteTarget(null);
          refetch();
        } catch (err) {
          window.alert(err.response?.data?.message || err.message || 'Failed to delete inward');
        }
      }}
    />
    </>
  );
};

export default RingsInwardPage;
