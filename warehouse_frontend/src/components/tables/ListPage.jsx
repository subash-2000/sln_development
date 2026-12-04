import { Link } from 'react-router-dom';
import { Activity, CheckCircle2, Download, Layers, Plus, Upload } from 'lucide-react';
import PageHeader from '../common/PageHeader';
import Button from '../ui/Button';
import Card from '../ui/Card';
import ListToolbar from './ListToolbar';
import QuickFilters from './QuickFilters';
import DataTable from './DataTable';
import FilterPanel from './FilterPanel';
import ColumnSelector from './ColumnSelector';
import VendorFilter from './VendorFilter';

const ListPage = ({
  title,
  description,
  breadcrumbs,
  createTo,
  createLabel,
  canCreate = true,
  searchPlaceholder,
  searchWidthClass,
  searchValue,
  onSearchChange,
  onRefresh,
  onExport,
  onImport,
  toolbarExtra,
  headerActions,
  metrics,
  inlineFilters,
  customToolbar,
  companyControl,
  supplierControl,
  showCompanyFilter = false,
  showSupplierFilter = true,
  quickFilters,
  quickFilterValue,
  onQuickFilterChange,
  filterContent, // For FilterPanel children
  onApplyFilters,
  onClearFilters,
  hasActiveFilters,
  columns,
  singleLine,
  onToggleColumn,
  rows,
  actions, // Row actions (function returning RowActions component)
  isLoading,
  isFetching,
  error,
  onRetry,
  pagination,
  sorting,
  onSort,
  emptyTitle,
  onRowClick,
  selectable,
  selectedIds,
  onToggleRow,
  onTogglePage,
}) => {
  const inlineStatus = !customToolbar && quickFilters?.length === 3 &&
    ['All', 'Active', 'Inactive'].every((label) => quickFilters.some((option) => option.label === label));
  const records = rows || [];
  const total = pagination?.totalRecords ?? records.length;
  const allLoaded = records.length === total && (!quickFilterValue || quickFilterValue === 'ALL');
  const visibleFilterOptions = quickFilters?.map((option) => ({
    ...option,
    label: allLoaded && ['ALL', 'ACTIVE', 'INACTIVE', 'DRAFT', 'POSTED'].includes(option.value)
      ? `${option.label} (${option.value === 'ALL' ? total : records.filter((row) => row.status === option.value).length})`
      : option.label,
  }));
  const cards = metrics?.(records, total) ?? [
    ['Matching records', total],
    ['Rows on this page', records.length],
    ['Current page', pagination?.currentPage ?? 1],
    ['Selected rows', selectedIds?.length ?? 0],
  ];
  const icons = [Layers, CheckCircle2, Activity, Layers];
  const pills = quickFilters?.length && !inlineStatus ? (
    <QuickFilters options={visibleFilterOptions} value={quickFilterValue} onChange={onQuickFilterChange} />
  ) : null;
  return (
    <div className="wms-list flex-1 flex flex-col space-y-4">
      <PageHeader
        title={title}
        breadcrumbs={breadcrumbs}
        actions={
          (headerActions || onImport || onExport || (canCreate && createTo)) ? (
            <>
              {headerActions}
              {onImport && <Button variant="secondary" leftIcon={<Upload size={16} />} onClick={onImport}>Import</Button>}
              {onExport && <Button variant="secondary" leftIcon={<Download size={16} />} onClick={onExport}>Export</Button>}
              {canCreate && createTo && <Link to={createTo}>
                <Button leftIcon={<Plus size={18} />}>{createLabel}</Button>
              </Link>}
            </>
          ) : null
        }
      />

      <div className="wms-list-metrics grid grid-cols-2 gap-3 lg:grid-cols-4">
        {cards.map(([label, value], index) => {
          const Icon = icons[index];
          return <Card key={label} className="wms-list-metric flex min-w-0 items-center gap-3 border border-gray-200 p-3 shadow-xs">
            <span className="shrink-0 rounded-lg bg-primary-50 p-2 text-primary-700"><Icon size={17} /></span>
            <div className="min-w-0">
              <div className="text-xs font-medium text-gray-600">{label}</div>
              <div className="break-words text-lg font-semibold text-gray-900">{isLoading ? '—' : typeof value === 'number' ? value.toLocaleString('en-IN') : value}</div>
            </div>
          </Card>;
        })}
      </div>

      <Card className="wms-list-toolbar overflow-visible">
        <Card.Body className="p-3">
          {(typeof customToolbar === 'function' ? customToolbar(pills) : customToolbar) || (
            <ListToolbar
              searchPlaceholder={searchPlaceholder}
              searchWidthClass={searchWidthClass}
              searchValue={searchValue}
              onSearchChange={onSearchChange}
              onRefresh={onRefresh}
              companyControl={
                supplierControl || companyControl || (showSupplierFilter ? <VendorFilter /> : null)
              }
              filterControl={
                <>
                {inlineFilters}
                {pills}
                {inlineStatus && (
                  <select
                    aria-label="Status"
                    className="h-9 rounded-lg border border-gray-200 bg-gray-50 px-3 text-sm text-gray-900 focus:ring-2 focus:ring-primary-500"
                    value={quickFilterValue ?? quickFilters[0].value}
                    onChange={(event) => onQuickFilterChange(quickFilters[event.target.selectedIndex].value)}
                  >
                    {visibleFilterOptions.map(({ value, label }) => (
                      <option key={value} value={value}>{value === 'ALL' ? label.replace(/^All/, 'All statuses') : label}</option>
                    ))}
                  </select>
                )}
                {filterContent && (
                  <FilterPanel
                    onApply={onApplyFilters}
                    onClear={onClearFilters}
                    hasActiveFilters={hasActiveFilters}
                  >
                    {filterContent}
                  </FilterPanel>
                )}
                </>
              }
              columnControl={
                columns && onToggleColumn && (
                  <ColumnSelector columns={columns} onToggleColumn={onToggleColumn} />
                )
              }
              extraActions={toolbarExtra}
            />
          )}
          {customToolbar && typeof customToolbar !== 'function' && pills}
        </Card.Body>
      </Card>

      <DataTable
        className="flex-1"
        singleLine={singleLine}
        columns={columns}
        data={rows}
        actions={actions}
        isLoading={isLoading}
        isFetching={isFetching}
        error={error}
        onRetry={onRetry}
        pagination={pagination}
        sorting={sorting}
        onSort={onSort}
        onRowClick={onRowClick}
        emptyTitle={emptyTitle}
        hasFilters={hasActiveFilters || Boolean(searchValue)}
        onClearFilters={onClearFilters}
        emptyActionLabel={createLabel}
        onEmptyAction={createTo ? () => window.location.assign(createTo) : undefined}
        selectable={selectable}
        selectedIds={selectedIds}
        onToggleRow={onToggleRow}
        onTogglePage={onTogglePage}
      />
    </div>
  );
};

export default ListPage;
