import React, { useState, useMemo } from 'react';
import { 
  Boxes, 
  Search, 
  Download, 
  ChevronDown,
  RotateCcw, 
  Eye, 
  Warehouse, 
  Layers, 
  CheckCircle2, 
  AlertTriangle,
  Calendar
} from 'lucide-react';
import PageHeader from '../../../components/common/PageHeader';
import Card from '../../../components/ui/Card';
import Button from '../../../components/ui/Button';
import Dropdown from '../../../components/ui/Dropdown';
import Loader from '../../../components/common/Loader';
import { useDailyStockReports, useOutwardReports } from '../hooks/use-reports';
import { exportReportToCsv, reportsApi } from '../api/reports.api';
import { exportDailyStockDetailsToExcel, exportDailyStockReportToExcel } from '../utils/excel-export';
import DailyStockReportViewModal from '../components/DailyStockReportViewModal';

import { usePermission } from '../../../components/navigation/section-access';
import { useVendors } from '../../vendors/hooks/use-vendors';

const toLocalDateStr = (d) => {
  const year = d.getFullYear();
  const month = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
};

const getPeriodDateRange = (periodId, now = new Date()) => {
  const today = toLocalDateStr(now);
  if (periodId === 'DAILY') {
    return { dateMode: 'SINGLE', singleDate: today, dateFrom: today, dateTo: today };
  }
  if (periodId === 'WEEKLY') {
    const start = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    const diffToMonday = (start.getDay() + 6) % 7;
    start.setDate(start.getDate() - diffToMonday);
    return { dateMode: 'RANGE', singleDate: today, dateFrom: toLocalDateStr(start), dateTo: today };
  }
  if (periodId === 'MONTHLY') {
    const start = new Date(now.getFullYear(), now.getMonth(), 1);
    return { dateMode: 'RANGE', singleDate: today, dateFrom: toLocalDateStr(start), dateTo: today };
  }
  if (periodId === 'YEARLY') {
    const start = new Date(now.getFullYear(), 0, 1);
    return { dateMode: 'RANGE', singleDate: today, dateFrom: toLocalDateStr(start), dateTo: today };
  }
  return { dateMode: 'RANGE', singleDate: today, dateFrom: '', dateTo: '' };
};

const DailyStockReportPage = () => {
  const canExport = usePermission('reports.export');
  const today = toLocalDateStr(new Date());
  const [searchTerm, setSearchTerm] = useState('');
  const [selectedWarehouse, setSelectedWarehouse] = useState('');
  const [supplierId, setSupplierId] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('');
  const [stockFilter, setStockFilter] = useState('ALL'); // ALL, AVAILABLE_ONLY, LOW_STOCK
  const [period, setPeriod] = useState('DAILY'); // DAILY, WEEKLY, MONTHLY, YEARLY, CUSTOM, ALL
  const [dateMode, setDateMode] = useState('SINGLE'); // SINGLE, RANGE
  const [singleDate, setSingleDate] = useState(today);
  const [dateFrom, setDateFrom] = useState(today);
  const [dateTo, setDateTo] = useState(today);
  const [viewItem, setViewItem] = useState(null);
  const [exportingDetails, setExportingDetails] = useState(false);
  const { data: vendorData } = useVendors({ page_size: 200 });
  const suppliers = vendorData?.items || [];
  const supplierName = suppliers.find((supplier) => supplier.id === supplierId)?.name;
  const supplierSuffix = supplierName ? `_${supplierName.replace(/[^a-zA-Z0-9_-]/g, '_')}` : '';

  const queryParams = useMemo(() => {
    const params = { page_size: 200 };
    if (searchTerm) params.search = searchTerm;
    if (supplierId) params.vendor_id = supplierId;
    if (dateFrom) params.date_from = dateFrom;
    if (dateTo) params.date_to = dateTo;
    if (period) params.period = period;
    return params;
  }, [searchTerm, supplierId, dateFrom, dateTo, period]);

  const { data: reportsData, isLoading, isPlaceholderData } = useDailyStockReports(queryParams);
  const items = isPlaceholderData ? [] : (reportsData?.items || []);
  const outwardParams = useMemo(() => ({
    page_size: 200,
    date_from: dateFrom || undefined,
    date_to: dateTo || undefined,
    vendor_id: supplierId || undefined,
    search: searchTerm || undefined,
  }), [dateFrom, dateTo, supplierId, searchTerm]);
  const { data: outwardData, isLoading: isOutwardLoading, isPlaceholderData: isOutwardPlaceholder } = useOutwardReports(outwardParams);
  const outwardItems = isOutwardPlaceholder ? [] : (outwardData?.items || []);

  const warehouseOptions = useMemo(() => {
    return Array.from(new Set(items.map((i) => i.warehouse_name).filter(Boolean))).sort();
  }, [items]);

  const categoryOptions = useMemo(() => {
    return Array.from(new Set(items.map((i) => i.category_name).filter(Boolean))).sort();
  }, [items]);

  const filterStockRows = useMemo(() => (rows) => {
    return rows.filter((item) => {
      if (selectedWarehouse && item.warehouse_name !== selectedWarehouse) return false;
      if (selectedCategory && item.category_name !== selectedCategory) return false;
      if (stockFilter === 'AVAILABLE_ONLY' && Number(item.quantity_available || 0) <= 0) return false;
      if (stockFilter === 'LOW_STOCK' && Number(item.quantity_available || 0) > 100) return false;

      if (searchTerm) {
        const term = searchTerm.toLowerCase();
        const matchesSku = (item.product_code || '').toLowerCase().includes(term);
        const matchesName = (item.product_name || '').toLowerCase().includes(term);
        const matchesBatch = (item.batch_number || '').toLowerCase().includes(term);
        const matchesVendor = (item.vendor_name || '').toLowerCase().includes(term);
        const matchesWarehouse = (item.warehouse_name || '').toLowerCase().includes(term);
        const matchesLocation = (item.location_code || '').toLowerCase().includes(term);
        const matchesChallan = (item.challan_number || '').toLowerCase().includes(term);
        if (!matchesSku && !matchesName && !matchesBatch && !matchesVendor && !matchesWarehouse && !matchesLocation && !matchesChallan) return false;
      }
      return true;
    });
  }, [selectedWarehouse, selectedCategory, stockFilter, searchTerm]);
  const filteredItems = filterStockRows(items);

  const exportMatchingStock = async (writeReport) => {
    if (exportingDetails) return;
    setExportingDetails(true);
    try {
      const rows = [];
      let page = 1;
      let totalPages;
      do {
        const result = await reportsApi.getDailyStockReports({ ...queryParams, page });
        rows.push(...result.items);
        totalPages = result.pagination.total_pages;
        page += 1;
      } while (page <= totalPages);
      const matchingRows = filterStockRows(rows);
      if (matchingRows.length) await writeReport(matchingRows);
    } catch (error) {
      window.alert(error.message || 'Could not download the stock report.');
    } finally {
      setExportingDetails(false);
    }
  };

  const handleExportDetails = () =>
    exportMatchingStock((rows) => exportDailyStockDetailsToExcel(rows, supplierSuffix));

  // Aggregate KPIs
  const totalSkus = filteredItems.length;
  const totalOnHand = filteredItems.reduce((sum, i) => sum + (Number(i.quantity_on_hand) || 0), 0);
  const totalReserved = filteredItems.reduce((sum, i) => sum + (Number(i.quantity_reserved) || 0), 0);
  const totalAvailable = filteredItems.reduce((sum, i) => sum + (Number(i.quantity_available) || 0), 0);

  const handlePeriodSelect = (nextPeriod) => {
    const range = getPeriodDateRange(nextPeriod);
    setPeriod(nextPeriod);
    setDateMode(range.dateMode);
    setSingleDate(range.singleDate);
    setDateFrom(range.dateFrom);
    setDateTo(range.dateTo);
  };

  const handleDateModeChange = (mode) => {
    setDateMode(mode);
    if (mode === 'SINGLE') {
      const target = singleDate || dateTo || dateFrom || today;
      setSingleDate(target);
      setDateFrom(target);
      setDateTo(target);
      setPeriod(target === today ? 'DAILY' : 'CUSTOM');
    } else {
      setPeriod((prev) => (prev === 'DAILY' || prev === 'ALL' ? 'CUSTOM' : prev));
    }
  };

  const handleSingleDateChange = (val) => {
    setSingleDate(val);
    setDateFrom(val);
    setDateTo(val);
    setPeriod(val === today ? 'DAILY' : val ? 'CUSTOM' : 'ALL');
  };

  const handleFromDateChange = (val) => {
    setDateFrom(val);
    if (val && dateTo && val > dateTo) {
      setDateTo(val);
    }
    setPeriod(val || dateTo ? 'CUSTOM' : 'ALL');
  };

  const handleToDateChange = (val) => {
    setDateTo(val);
    if (val && dateFrom && val < dateFrom) {
      setDateFrom(val);
    }
    setPeriod(dateFrom || val ? 'CUSTOM' : 'ALL');
  };

  const handleResetFilters = () => {
    setSearchTerm('');
    setSelectedWarehouse('');
    setSupplierId('');
    setSelectedCategory('');
    setStockFilter('ALL');
    handlePeriodSelect('DAILY');
  };

  const handleExportExcel = () =>
    exportMatchingStock((rows) => exportDailyStockReportToExcel(rows, {
      period,
      date_from: dateFrom || undefined,
      date_to: dateTo || undefined,
      vendor_id: supplierId,
      vendor_name: supplierName,
      warehouse_name: selectedWarehouse,
      category_name: selectedCategory,
      stock_filter: stockFilter,
      search: searchTerm,
    }));

  const handleExportCsv = () => exportMatchingStock((matchingRows) => {
    const headers = [
      'Product SKU',
      'Product Name',
      'Category',
      'Supplier',
      'Warehouse',
      'Location / Bin',
      'Batch / Lot',
      'Quantity On Hand',
      'Received Qty',
      'Outward / Dispatched Qty',
      'Quantity Reserved',
      'Quantity Available',
      'UOM',
    ];

    const rows = matchingRows.map((item) => [
      item.product_code || '',
      item.product_name || '',
      item.category_name || '',
      item.vendor_name || '',
      item.warehouse_name || '',
      item.location_code || '',
      item.batch_number || '',
      item.quantity_on_hand || '',
      item.received_qty || '',
      item.dispatched_qty || '',
      item.quantity_reserved || '',
      item.quantity_available || '',
      item.uom_code || 'PCS',
    ]);

    const dateStr = new Date().toISOString().split('T')[0];
    exportReportToCsv(headers, rows, `daily_stock_report${supplierSuffix}_${dateStr}.csv`);
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Daily Stock Reports"
        description="Comprehensive view of on-hand inventory balances, reservations, and storage bin positions"
        breadcrumbs={[
          { label: 'Dashboard', to: '/dashboard' },
          { label: 'Reports', to: '/reports' },
          { label: 'Daily Stock Reports' },
        ]}
        actions={canExport &&
          <Dropdown trigger={
            <Button aria-haspopup="menu" isDisabled={isLoading || isPlaceholderData} isLoading={exportingDetails}
              leftIcon={<Download size={16} />} rightIcon={<ChevronDown size={14} />}
              className="bg-emerald-600 hover:bg-emerald-700">
              Export
            </Button>
          }>
            <Dropdown.Item onClick={() => filteredItems.length && handleExportExcel()}>Excel (Summary Sheet)</Dropdown.Item>
            <Dropdown.Item onClick={handleExportDetails}>Excel (Stock Details)</Dropdown.Item>
            <Dropdown.Item onClick={() => filteredItems.length && handleExportCsv()}>CSV</Dropdown.Item>
          </Dropdown>
        }
      />

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <Card className="p-4 border-l-4 border-l-blue-500 shadow-xs">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs font-medium text-gray-500">Tracked SKUs</p>
              <h3 className="text-2xl font-bold text-gray-900 mt-1">{totalSkus}</h3>
            </div>
            <div className="w-10 h-10 rounded-xl bg-blue-50 text-blue-600 flex items-center justify-center">
              <Boxes size={20} />
            </div>
          </div>
        </Card>

        <Card className="p-4 border-l-4 border-l-indigo-500 shadow-xs">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs font-medium text-gray-500">Total On Hand</p>
              <h3 className="text-2xl font-bold text-gray-900 mt-1">{totalOnHand.toLocaleString()}</h3>
            </div>
            <div className="w-10 h-10 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center">
              <Warehouse size={20} />
            </div>
          </div>
        </Card>

        <Card className="p-4 border-l-4 border-l-amber-500 shadow-xs">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs font-medium text-gray-500">Reserved For Orders</p>
              <h3 className="text-2xl font-bold text-amber-600 mt-1">{totalReserved.toLocaleString()}</h3>
            </div>
            <div className="w-10 h-10 rounded-xl bg-amber-50 text-amber-600 flex items-center justify-center">
              <AlertTriangle size={20} />
            </div>
          </div>
        </Card>

        <Card className="p-4 border-l-4 border-l-emerald-500 shadow-xs">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs font-medium text-gray-500">Available For Dispatch</p>
              <h3 className="text-2xl font-bold text-emerald-600 mt-1">{totalAvailable.toLocaleString()}</h3>
            </div>
            <div className="w-10 h-10 rounded-xl bg-emerald-50 text-emerald-600 flex items-center justify-center">
              <CheckCircle2 size={20} />
            </div>
          </div>
        </Card>
      </div>

      {/* Period Selection & Date Range Bar */}
      <div className="flex flex-col gap-3 bg-white p-3.5 rounded-xl border border-gray-200 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Calendar size={18} className="text-gray-500" />
            <span className="text-xs font-semibold text-gray-700 uppercase tracking-wider">Analysis Period:</span>
          </div>
          <div className="flex flex-wrap items-center gap-1.5 p-1 bg-gray-100 rounded-lg">
            {[
              { id: 'DAILY', label: 'Daily (Day-wise)' },
              { id: 'WEEKLY', label: 'Weekly Summary' },
              { id: 'MONTHLY', label: 'Monthly' },
              { id: 'YEARLY', label: 'Yearly' },
              { id: 'ALL', label: 'All Dates' },
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => handlePeriodSelect(tab.id)}
                className={`px-3 py-1.5 text-xs font-medium rounded-md transition-all ${
                  period === tab.id
                    ? 'bg-white text-emerald-700 shadow-xs font-semibold'
                    : 'text-gray-600 hover:text-gray-900'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-2.5 border-t border-gray-100">
          <div className="flex items-center gap-2">
            <span className="text-xs font-semibold text-gray-600 uppercase tracking-wider">Date Filter:</span>
            <div className="inline-flex items-center gap-1 p-0.5 bg-gray-100 rounded-lg">
              <button
                type="button"
                onClick={() => handleDateModeChange('SINGLE')}
                className={`px-2.5 py-1 text-xs font-medium rounded-md transition-all ${
                  dateMode === 'SINGLE'
                    ? 'bg-white text-primary-700 shadow-xs font-semibold'
                    : 'text-gray-600 hover:text-gray-900'
                }`}
              >
                Single Date
              </button>
              <button
                type="button"
                onClick={() => handleDateModeChange('RANGE')}
                className={`px-2.5 py-1 text-xs font-medium rounded-md transition-all ${
                  dateMode === 'RANGE'
                    ? 'bg-white text-primary-700 shadow-xs font-semibold'
                    : 'text-gray-600 hover:text-gray-900'
                }`}
              >
                From – To Date
              </button>
            </div>
          </div>

          {dateMode === 'SINGLE' ? (
            <div className="flex flex-wrap items-center gap-2">
              <label className="flex items-center gap-2 text-xs font-medium text-gray-600">
                <span>Date:</span>
                <input
                  type="date"
                  aria-label="Single Date"
                  value={singleDate}
                  onChange={(e) => handleSingleDateChange(e.target.value)}
                  className="px-3 py-1.5 text-xs bg-gray-50 border border-gray-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-primary-500 focus:bg-white"
                />
              </label>
            </div>
          ) : (
            <div className="flex flex-wrap items-center gap-3">
              <label className="flex items-center gap-2 text-xs font-medium text-gray-600">
                <span>From:</span>
                <input
                  type="date"
                  aria-label="From Date"
                  value={dateFrom}
                  max={dateTo || undefined}
                  onChange={(e) => handleFromDateChange(e.target.value)}
                  className="px-3 py-1.5 text-xs bg-gray-50 border border-gray-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-primary-500 focus:bg-white"
                />
              </label>
              <label className="flex items-center gap-2 text-xs font-medium text-gray-600">
                <span>To:</span>
                <input
                  type="date"
                  aria-label="To Date"
                  value={dateTo}
                  min={dateFrom || undefined}
                  onChange={(e) => handleToDateChange(e.target.value)}
                  className="px-3 py-1.5 text-xs bg-gray-50 border border-gray-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-primary-500 focus:bg-white"
                />
              </label>
            </div>
          )}
        </div>
      </div>

      {/* Filters Toolbar */}
      <Card>
        <Card.Body className="p-4">
          <div className="grid grid-cols-1 items-center gap-3 sm:grid-cols-2 xl:grid-cols-[repeat(5,minmax(0,1fr))_auto]">
            <select
              aria-label="Supplier"
              value={supplierId}
              onChange={(event) => setSupplierId(event.target.value)}
              className="w-full rounded-lg border border-gray-200 bg-gray-50 px-3 py-2 text-sm focus:outline-hidden focus:ring-2 focus:ring-primary-500"
            >
              <option value="">All Suppliers</option>
              {suppliers.map((supplier) => (
                <option key={supplier.id} value={supplier.id}>{supplier.name}</option>
              ))}
            </select>
            <div className="relative">
              <Search className="absolute left-3 top-2.5 text-gray-400" size={16} />
              <input
                type="text"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                placeholder="Search SKU, product, batch..."
                className="w-full pl-9 pr-3 py-2 text-sm bg-gray-50 border border-gray-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-primary-500 focus:bg-white"
              />
            </div>

            <div>
              <select
                value={selectedWarehouse}
                onChange={(e) => setSelectedWarehouse(e.target.value)}
                className="w-full px-3 py-2 text-sm bg-gray-50 border border-gray-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-primary-500 focus:bg-white"
              >
                <option value="">All Warehouses</option>
                {warehouseOptions.map((w) => (
                  <option key={w} value={w}>
                    {w}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <select
                value={selectedCategory}
                onChange={(e) => setSelectedCategory(e.target.value)}
                className="w-full px-3 py-2 text-sm bg-gray-50 border border-gray-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-primary-500 focus:bg-white"
              >
                <option value="">All Categories</option>
                {categoryOptions.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <select
                value={stockFilter}
                onChange={(e) => setStockFilter(e.target.value)}
                className="w-full px-3 py-2 text-sm bg-gray-50 border border-gray-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-primary-500 focus:bg-white"
              >
                <option value="ALL">All Stock Levels</option>
                <option value="AVAILABLE_ONLY">Available &gt; 0</option>
                <option value="LOW_STOCK">Low Stock (&le; 100)</option>
              </select>
            </div>

            <div className="flex items-center gap-2">
              <Button
                variant="secondary"
                onClick={handleResetFilters}
                className="flex items-center gap-1.5 shrink-0"
                title="Reset Filters"
              >
                <RotateCcw size={16} />
              </Button>
            </div>
          </div>
        </Card.Body>
      </Card>

      {/* Table */}
      <Card className="overflow-hidden">
        {isLoading || isPlaceholderData ? (
          <div className="p-12 flex justify-center">
            <Loader />
          </div>
        ) : filteredItems.length === 0 ? (
          <div className="p-12 text-center text-gray-500 space-y-2">
            <Boxes size={36} className="mx-auto text-gray-400" />
            <p className="text-base font-semibold text-gray-700">No stock records found</p>
            <p className="text-xs text-gray-400">
              Try adjusting your warehouse or search filters.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-max whitespace-nowrap text-left text-xs">
              <thead data-sticky-list-header className="bg-gray-50 border-b border-gray-200 text-xs font-semibold uppercase tracking-wider text-gray-500">
                <tr>
                  <th className="py-3 px-4">Product SKU</th>
                  <th className="py-3 px-4">Product Name</th>
                  <th className="py-3 px-4">Category</th>
                  <th className="py-3 px-4">Warehouse & Bin</th>
                  <th className="py-3 px-4">Batch / Lot</th>
                  <th className="py-3 px-4 text-right">On Hand</th>
                  <th className="py-3 px-4 text-right">Received</th>
                  <th className="py-3 px-4 text-right">Outward</th>
                  <th className="py-3 px-4 text-right">Reserved</th>
                  <th className="py-3 px-4 text-right">Available</th>
                  <th className="py-3 px-4 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100 bg-white">
                {filteredItems.map((item, idx) => (
                  <tr
                    key={`${item.product_code}-${item.batch_number}-${idx}`}
                    onClick={() => setViewItem(item)}
                    className="hover:bg-amber-50/40 cursor-pointer transition-colors"
                  >
                    <td className="py-3.5 px-4 font-mono font-bold text-gray-900">
                      {item.product_code}
                    </td>
                    <td className="py-3.5 px-4 font-medium text-gray-800">
                      {item.product_name}
                    </td>
                    <td className="py-3.5 px-4 text-xs">
                      <span className="px-2 py-0.5 rounded-full bg-gray-100 text-gray-700 font-medium">
                        {item.category_name || 'Standard'}
                      </span>
                    </td>
                    <td className="py-3.5 px-4">
                      <span className="font-medium text-gray-900">{item.warehouse_name}</span>
                      {item.location_code && <span className="ml-2 text-gray-500">{item.location_code}</span>}
                    </td>
                    <td className="py-3.5 px-4 font-mono text-xs text-gray-600">
                      {item.batch_number || '-'}
                    </td>
                    <td className="py-3.5 px-4 text-right font-mono font-bold text-gray-900">
                      {Number(item.quantity_on_hand).toLocaleString()}
                    </td>
                    <td className="py-3.5 px-4 text-right font-mono font-medium text-blue-700">
                      {Number(item.received_qty || 0).toLocaleString()}
                    </td>
                    <td className="py-3.5 px-4 text-right font-mono font-bold text-rose-600">
                      {Number(item.dispatched_qty || 0).toLocaleString()}
                    </td>
                    <td className="py-3.5 px-4 text-right font-mono text-amber-600 font-medium">
                      {Number(item.quantity_reserved).toLocaleString()}
                    </td>
                    <td className="py-3.5 px-4 text-right font-mono font-bold text-emerald-700">
                      {Number(item.quantity_available).toLocaleString()}
                      <span className="text-xs text-gray-400 font-normal ml-1">
                        {item.uom_code || 'PCS'}
                      </span>
                    </td>
                    <td className="py-3.5 px-4 text-right" onClick={(e) => e.stopPropagation()}>
                      <button
                        type="button"
                        onClick={() => setViewItem(item)}
                        className="p-1.5 rounded-lg text-amber-600 hover:text-amber-800 hover:bg-amber-50 transition-colors"
                        title="View Stock Breakdown"
                      >
                        <Eye size={18} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card className="overflow-hidden">
        <Card.Header>
          <div>
            <h3 className="text-base font-semibold text-gray-900">
              {dateFrom && dateTo && dateFrom === dateTo
                ? dateFrom === today
                  ? "Today's Outward Dispatch Details"
                  : `Outward Dispatch Details (${dateFrom})`
                : dateFrom && dateTo
                  ? `Outward Dispatch Details (${dateFrom} to ${dateTo})`
                  : dateFrom
                    ? `Outward Dispatch Details (From ${dateFrom})`
                    : dateTo
                      ? `Outward Dispatch Details (Up to ${dateTo})`
                      : 'Outward Dispatch Details (All Dates)'}
            </h3>
            <p className="text-xs text-gray-500 mt-1">Posted outward movements included in the selected stock period</p>
          </div>
        </Card.Header>
        {isOutwardLoading || isOutwardPlaceholder ? (
          <div className="p-8 flex justify-center"><Loader /></div>
        ) : outwardItems.length === 0 ? (
          <div className="p-8 text-center text-sm text-gray-500">No outward dispatches posted for the selected date range.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-max whitespace-nowrap text-left text-xs">
              <thead data-sticky-list-header className="bg-gray-50 border-b border-gray-200 text-xs font-semibold uppercase text-gray-500">
                <tr>
                  <th className="py-3 px-4">Outward No.</th><th className="py-3 px-4">Dispatch Date</th>
                  <th className="py-3 px-4">SLN Challan</th><th className="py-3 px-4">Customer</th>
                  <th className="py-3 px-4">Product</th><th className="py-3 px-4 text-right">Dispatched Qty</th>
                  <th className="py-3 px-4">Vehicle</th><th className="py-3 px-4">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100 bg-white">
                {outwardItems.map((row, index) => (
                  <tr key={`${row.dispatch_number}-${row.product_code}-${index}`}>
                    <td className="py-3 px-4 font-mono font-semibold">{row.dispatch_number}</td>
                    <td className="py-3 px-4">{row.dispatch_date}</td>
                    <td className="py-3 px-4 font-mono">{row.sln_challan_number || '-'}</td>
                    <td className="py-3 px-4">{row.customer_name || '-'}</td>
                    <td className="py-3 px-4">{row.product_code} — {row.product_name}</td>
                    <td className="py-3 px-4 text-right font-mono font-bold text-rose-600">{Number(row.dispatched_qty || 0).toLocaleString()} {row.uom_code || ''}</td>
                    <td className="py-3 px-4">{row.vehicle_number || '-'}</td><td className="py-3 px-4">{row.status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* View Detail Modal */}
      <DailyStockReportViewModal
        open={Boolean(viewItem)}
        onClose={() => setViewItem(null)}
        data={viewItem}
      />
    </div>
  );
};

export default DailyStockReportPage;

