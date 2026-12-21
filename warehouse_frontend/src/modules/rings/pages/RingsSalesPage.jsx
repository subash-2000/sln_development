import React, { useMemo, useState } from 'react';
import { Check, Pencil, X } from 'lucide-react';
import PageHeader from '../../../components/common/PageHeader';
import Button from '../../../components/ui/Button';
import Card from '../../../components/ui/Card';
import { useInlineInvoice } from '../../billing/hooks/use-inline-invoice';
import { InvoiceCell, InvoiceEditActions, InvoiceRemarkDialog } from '../../billing/components/InlineInvoice';
import { useVendors } from '../../vendors/hooks/use-vendors';
import { ringsApi } from '../api/rings.api';
import { useRingsSales, useUpdateRingsSalesRate } from '../hooks/use-rings';

const thBase =
  'px-4 py-3 text-[11px] font-bold text-gray-700 uppercase tracking-wider whitespace-nowrap bg-gray-100/90 border-b border-gray-200 select-none';
const thLeft = `${thBase} text-left`;
const thRight = `${thBase} text-right`;
const thCenter = `${thBase} text-center`;

const tdBase = 'px-4 py-2.5 text-xs text-gray-800 whitespace-nowrap border-b border-gray-100';
const tdLeft = `${tdBase} text-left`;
const tdRight = `${tdBase} text-right font-mono tabular-nums`;
const tdCenter = `${tdBase} text-center`;

const formatCurrency = (val) => {
  if (val == null || val === '') return '—';
  const n = Number(val);
  return Number.isFinite(n)
    ? n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    : String(val);
};

const formatQty = (val) => {
  if (val == null || val === '') return '—';
  const n = Number(val);
  return Number.isFinite(n)
    ? n.toLocaleString('en-IN', { maximumFractionDigits: 3 })
    : String(val);
};

const formatRate = (val) => {
  if (val == null || val === '') return '—';
  const n = Number(val);
  return Number.isFinite(n)
    ? n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 4 })
    : String(val);
};

const formatWeight = (val) => {
  if (val == null || val === '') return '—';
  const n = Number(val);
  return Number.isFinite(n) ? n.toFixed(3) : String(val);
};

import { usePermission } from '../../../components/navigation/section-access';

const RingsSalesPage = () => {
  const canEditInvoice = usePermission('invoice.create');
  const canEditOutward = usePermission('logistics.outward');
  const canEditPick = usePermission('operations.pick.edit');
  const canEditRate = canEditInvoice || canEditOutward || canEditPick;
  const invoiceEditor = useInlineInvoice();
  const remarkEditor = useInlineInvoice({ remarkOnly: true });
  const updateSalesRate = useUpdateRingsSalesRate();
  const [rateDraft, setRateDraft] = useState(null);
  const [rateValidationError, setRateValidationError] = useState('');
  const editInvoice = (row, rowKey) => invoiceEditor.start(row.sales_tax_tracking_id, row.id, {
    invoice_number: row.sales_tax_invoice_number,
    invoice_date: row.sales_tax_invoice_date,
    ...(row.sales_tax_tracking_id ? {} : { invoice_amount: row.sales_tax_invoice_amount ?? row.invoice_value ?? '0' }),
    eway_bill_number: row.sales_tax_eway_bill_number,
    ackn_copies_status: row.sales_tax_ackn_copies_status,
  }, rowKey);
  const startRateEdit = (row, rowKey) => {
    if (!row?.id || !row?.line_id) return;
    updateSalesRate.reset();
    setRateValidationError('');
    setRateDraft({
      rowKey,
      docId: row.id,
      lineId: row.line_id,
      value: row.unit_rate == null ? '' : String(row.unit_rate),
    });
  };
  const cancelRateEdit = () => {
    updateSalesRate.reset();
    setRateValidationError('');
    setRateDraft(null);
  };
  const saveRateEdit = async () => {
    if (!rateDraft) return;
    const raw = String(rateDraft.value ?? '').trim();
    const numeric = Number(raw);
    if (raw === '' || !Number.isFinite(numeric) || numeric < 0) {
      setRateValidationError('Enter a valid non-negative rate.');
      return;
    }
    setRateValidationError('');
    try {
      await updateSalesRate.mutateAsync({
        docId: rateDraft.docId,
        lineId: rateDraft.lineId,
        unitRate: raw,
      });
      setRateDraft(null);
    } catch {
      // Displayed via updateSalesRate.error alert
    }
  };
  const canExport = usePermission('operations.export');
  const [vendorId, setVendorId] = useState('');
  const [customerId, setCustomerId] = useState('');
  const [workflow, setWorkflow] = useState('');
  const filters = useMemo(
    () => ({
      vendor_id: vendorId || undefined,
      customer_id: customerId || undefined,
      workflow: workflow || undefined,
    }),
    [vendorId, customerId, workflow]
  );
  const buyerQuery = useMemo(
    () => ({
      vendor_id: vendorId || undefined,
      workflow: workflow || undefined,
    }),
    [vendorId, workflow]
  );
  const { data, isLoading, error, refetch } = useRingsSales(filters);
  const { data: buyerSalesData } = useRingsSales(buyerQuery);
  const { data: vendorsData } = useVendors({ page_size: 200 });
  const rows = Array.isArray(data) ? data : [];
  const buyers = useMemo(() => {
    const map = new Map();
    (Array.isArray(buyerSalesData) ? buyerSalesData : []).forEach((row) => {
      if (row.customer_id && row.customer_name) {
        map.set(row.customer_id, row.customer_name);
      }
    });
    return [...map.entries()]
      .map(([id, name]) => ({ id, name }))
      .sort((a, b) => a.name.localeCompare(b.name));
  }, [buyerSalesData]);
  const vendors = useMemo(() => {
    return (vendorsData?.items || []).slice().sort((a, b) =>
      (a.name || a.code || '').localeCompare(b.name || b.code || '', undefined, { numeric: true, sensitivity: 'base' })
    );
  }, [vendorsData]);
  const selectClass =
    'bg-white border border-gray-200 rounded-md px-3 py-1.5 text-xs font-medium focus:ring-2 focus:ring-primary-500 outline-none text-gray-700 shadow-2xs';

  const totals = useMemo(() => {
    return rows.reduce(
      (acc, r) => {
        acc.pallets += Number(r.pallet_count || 0);
        acc.qty += Number(r.quantity || 0);
        acc.basicValue += Number(r.basic_value || 0);
        acc.invValue += Number(r.invoice_value ?? 0);
        acc.taxAmount += Number(r.igst_amount ?? 0);
        acc.grossWeight += Number(r.line_gross_weight || r.gross_weight || 0);
        return acc;
      },
      { pallets: 0, qty: 0, basicValue: 0, invValue: 0, taxAmount: 0, grossWeight: 0 }
    );
  }, [rows]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Sales Statement"
        breadcrumbs={[{ label: 'Dashboard', to: '/dashboard' }, { label: 'Reports', to: '/reports' }, { label: 'Sales Report' }]}
        actions={canExport && (
          <>
            <Button
              type="button"
              variant="secondary"
              onClick={() =>
                ringsApi
                  .downloadChallansXlsx({
                    vendor_id: vendorId || undefined,
                    customer_id: customerId || undefined,
                  })
                  .catch((err) => window.alert(err.message || 'Failed to download challan Excel'))
              }
            >
              Download SLN challans Excel
            </Button>
            <Button type="button" disabled={isLoading || rows.length === 0 || !!invoiceEditor.draft || !!remarkEditor.draft || !!rateDraft} onClick={async () => {
              try {
                const { exportRingsSalesToExcel } = await import('../../reports/utils/excel-export');
                await exportRingsSalesToExcel(rows, totals);
              } catch (err) {
                window.alert(err.message || 'Failed to download sales Excel');
              }
            }}>
              Download sales Excel
            </Button>
          </>
        )}
      />
      <Card>
        {(invoiceEditor.save.error || rateValidationError || updateSalesRate.error) && (
          <p role="alert" className="p-3 text-sm text-red-600">
            {rateValidationError ||
              updateSalesRate.error?.response?.data?.message ||
              updateSalesRate.error?.message ||
              invoiceEditor.save.error?.response?.data?.message ||
              invoiceEditor.save.error?.message}
          </p>
        )}
        <Card.Body className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-4 pb-2 border-b border-gray-100">
            <div className="flex flex-wrap items-center gap-3">
              <span className="text-xs font-semibold text-gray-500 uppercase tracking-wider">Filters:</span>
              <select className={selectClass} value={vendorId} onChange={(e) => setVendorId(e.target.value)}>
                <option value="">All suppliers</option>
                {vendors.map((v) => (
                  <option key={v.id} value={v.id}>{v.name}</option>
                ))}
              </select>
              <select className={selectClass} value={customerId} onChange={(e) => setCustomerId(e.target.value)}>
                <option value="">All buyers</option>
                {buyers.map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>
              <select className={selectClass} value={workflow} onChange={(e) => setWorkflow(e.target.value)}>
                <option value="">All workflows</option>
                <option value="JOB_WORK">Job Work</option>
                <option value="DIRECT_INVOICE">Direct Invoice</option>
              </select>
            </div>
            <div className="text-xs text-gray-500 font-medium">
              Showing <span className="font-semibold text-gray-800">{rows.length}</span> record{rows.length !== 1 ? 's' : ''}
            </div>
          </div>
          {error && (
            <p className="text-sm text-red-600">
              {error.message} <button type="button" className="underline font-medium hover:text-red-700" onClick={() => refetch()}>Retry</button>
            </p>
          )}
          {isLoading ? (
            <div className="py-12 text-center text-sm text-gray-500">Loading sales records…</div>
          ) : (
            <div className="overflow-x-auto border border-gray-200 rounded-lg shadow-2xs bg-white">
              <table className="w-full text-xs min-w-[2000px] border-collapse">
                <thead data-sticky-list-header className="bg-gray-100 shadow-2xs">
                  <tr>
                    <th className={`${thLeft} min-w-[150px]`}>TYPES</th>
                    <th className={`${thLeft} min-w-[180px]`}>Supplier Challan / Invoice Number</th>
                    <th className={`${thLeft} min-w-[110px]`}>Challan Date</th>
                    <th className={`${thLeft} min-w-[160px]`}>Transporter</th>
                    <th className={`${thLeft} min-w-[220px]`}>Buyer Name</th>
                    <th className={`${thLeft} min-w-[160px]`}>Tax Invoice Number</th>
                    <th className={`${thLeft} min-w-[110px]`}>Tax Invoice Date</th>
                    <th className={`${thCenter} min-w-[100px]`}>Tracking</th>
                    <th className={`${thRight} min-w-[80px]`}>Pallets</th>
                    <th className={`${thRight} min-w-[110px]`}>QTY</th>
                    <th className={`${thRight} min-w-[140px]`}>Rate (₹)</th>
                    <th className={`${thRight} min-w-[120px]`}>Basic Value (₹)</th>
                    <th className={`${thRight} min-w-[90px]`}>Tax (₹)</th>
                    <th className={`${thRight} min-w-[120px]`}>Inv Value (₹)</th>
                    <th className={`${thLeft} min-w-[110px]`}>Dispatch Date</th>
                    <th className={`${thLeft} min-w-[120px]`}>PO NO</th>
                    <th className={`${thRight} min-w-[110px]`}>RING WT (kg)</th>
                    <th className={`${thRight} min-w-[110px]`}>Packing Wt (kg)</th>
                    <th className={`${thRight} min-w-[110px]`}>Gross Wt (kg)</th>
                    <th className={thLeft}>E-Way Bill Number</th>
                    <th className={thLeft}>ACKN Copies Status</th>
                    <th className={thLeft}>Remark</th>
                    <th className={`${thCenter} min-w-[110px]`}>Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100">
                  {rows.map((row, idx) => {
                    const rowKey = `${row.id}-${idx}`;
                    const isEditingRate = rateDraft?.rowKey === rowKey;
                    const rawDraftRate = isEditingRate ? String(rateDraft.value ?? '').trim() : '';
                    const parsedDraftRate =
                      isEditingRate &&
                      rawDraftRate !== '' &&
                      Number.isFinite(Number(rawDraftRate)) &&
                      Number(rawDraftRate) >= 0
                        ? Number(rawDraftRate)
                        : null;
                    const displayBasicValue =
                      parsedDraftRate !== null
                        ? Number((Number(row.quantity || 0) * parsedDraftRate).toFixed(2))
                        : row.basic_value;
                    const displayInvValue =
                      parsedDraftRate !== null
                        ? Number(((displayBasicValue || 0) + Number(row.igst_amount || 0)).toFixed(2))
                        : row.invoice_value;
                    return (
                    <tr key={rowKey} className="hover:bg-primary-50/40 transition-colors odd:bg-white even:bg-gray-50/30">
                      <td className={`${tdLeft} font-semibold text-gray-900`}>{row.product_sku || '—'}</td>
                      <td className={`${tdLeft} font-mono`}>{row.supplier_document_number || '—'}</td>
                      <td className={tdLeft}>{row.challan_date || '—'}</td>
                      <td className={tdLeft}>{row.transporter_name || '—'}</td>
                      <td className={`${tdLeft} font-medium text-gray-900`}>{row.customer_name || '—'}</td>
                      <td className={`${tdLeft} font-mono`}><InvoiceCell editor={invoiceEditor} rowKey={rowKey} name="invoice_number" label="Tax Invoice Number" type="text">{row.sales_tax_invoice_number || '—'}</InvoiceCell></td>
                      <td className={tdLeft}><InvoiceCell editor={invoiceEditor} rowKey={rowKey} name="invoice_date" label="Tax Invoice Date" type="date">{row.sales_tax_invoice_date || '—'}</InvoiceCell></td>
                      <td className={tdCenter}>{row.sales_tax_tracking_status}</td>
                      <td className={tdRight}>{row.pallet_count ?? 0}</td>
                      <td className={`${tdRight} font-semibold text-gray-900`}>{formatQty(row.quantity)}</td>
                      <td className={tdRight}>
                        {isEditingRate ? (
                          <div className="inline-flex items-center justify-end gap-1">
                            <input
                              autoFocus
                              aria-label="Rate"
                              type="number"
                              min="0"
                              step="0.0001"
                              disabled={updateSalesRate.isPending}
                              value={rateDraft.value}
                              onChange={(e) => {
                                setRateValidationError('');
                                setRateDraft((curr) => (curr ? { ...curr, value: e.target.value } : curr));
                              }}
                              onKeyDown={(e) => {
                                if (e.key === 'Enter') {
                                  e.preventDefault();
                                  if (!updateSalesRate.isPending) saveRateEdit();
                                } else if (e.key === 'Escape') {
                                  e.preventDefault();
                                  if (!updateSalesRate.isPending) cancelRateEdit();
                                }
                              }}
                              className="w-24 rounded border border-primary-400 bg-white px-2 py-1 text-right text-xs font-mono tabular-nums focus:outline-none focus:ring-2 focus:ring-primary-500"
                            />
                            <button
                              type="button"
                              aria-label="Save rate"
                              title="Save rate"
                              disabled={updateSalesRate.isPending}
                              onClick={saveRateEdit}
                              className="inline-flex items-center justify-center rounded bg-primary-600 p-1 text-white hover:bg-primary-700 disabled:opacity-50"
                            >
                              <Check className="h-3.5 w-3.5" />
                            </button>
                            <button
                              type="button"
                              aria-label="Cancel rate edit"
                              title="Cancel"
                              disabled={updateSalesRate.isPending}
                              onClick={cancelRateEdit}
                              className="inline-flex items-center justify-center rounded border border-gray-300 bg-white p-1 text-gray-600 hover:bg-gray-100 disabled:opacity-50"
                            >
                              <X className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        ) : canEditRate && row.id && row.line_id ? (
                          <button
                            type="button"
                            title="Click to edit rate"
                            aria-label={`Edit rate (${formatRate(row.unit_rate)})`}
                            disabled={!!invoiceEditor.draft || !!remarkEditor.draft || !!rateDraft || updateSalesRate.isPending}
                            onClick={() => startRateEdit(row, rowKey)}
                            className="group inline-flex items-center justify-end gap-1 rounded px-1.5 py-0.5 text-right font-mono tabular-nums text-primary-700 hover:bg-primary-50 hover:text-primary-800 disabled:cursor-not-allowed disabled:text-gray-500 disabled:hover:bg-transparent"
                          >
                            <span>{formatRate(row.unit_rate)}</span>
                            <Pencil className="h-3 w-3 opacity-60 group-hover:opacity-100" />
                          </button>
                        ) : (
                          formatRate(row.unit_rate)
                        )}
                      </td>
                      <td className={tdRight}>{formatCurrency(displayBasicValue)}</td>
                      <td className={tdRight}>{formatCurrency(row.igst_amount)}</td>
                      <td className={`${tdRight} font-semibold text-gray-900`}>{formatCurrency(displayInvValue)}</td>
                      <td className={tdLeft}>{row.dispatch_date || '—'}</td>
                      <td className={`${tdLeft} font-mono`}>{row.po_number || '—'}</td>
                      <td className={tdRight}>{formatWeight(row.per_ring_weight)}</td>
                      <td className={tdRight}>{formatWeight(row.packing_weight)}</td>
                      <td className={tdRight}>{formatWeight(row.line_gross_weight || row.gross_weight)}</td>
                      <td className={tdLeft}><InvoiceCell editor={invoiceEditor} rowKey={rowKey} name="eway_bill_number" label="E-Way Bill Number" type="text">{row.sales_tax_eway_bill_number || '—'}</InvoiceCell></td>
                      <td className={tdLeft}><InvoiceCell editor={invoiceEditor} rowKey={rowKey} name="ackn_copies_status" label="ACKN Copies Status" type="text">{row.sales_tax_ackn_copies_status || '—'}</InvoiceCell></td>
                      <td className={tdLeft}>
                        {canEditInvoice && row.vendor_id ? (
                          <button
                            type="button"
                            className="block max-w-64 truncate rounded text-left text-primary-700 hover:underline disabled:text-gray-500"
                            aria-label={row.sales_tax_invoice_remarks ? 'Edit remark' : 'Add remark'}
                            title={row.sales_tax_invoice_remarks || 'Add remark'}
                            disabled={!!invoiceEditor.draft || !!rateDraft}
                            onClick={() => remarkEditor.start(row.sales_tax_tracking_id, row.id, { remarks: row.sales_tax_invoice_remarks })}
                          >
                            {row.sales_tax_invoice_remarks || 'Add remark'}
                          </button>
                        ) : row.sales_tax_invoice_remarks || '?'}
                      </td>
                      <td className={tdCenter}>
                        {canEditInvoice && row.vendor_id && (invoiceEditor.draft?.rowKey === rowKey
                          ? <InvoiceEditActions editor={invoiceEditor} />
                          : <Button size="sm" variant="secondary" isDisabled={!!invoiceEditor.draft || !!rateDraft} onClick={() => editInvoice(row, rowKey)}>Edit Invoice</Button>)}
                        {canExport && row.workflow === 'JOB_WORK' ? (
                          <button
                            type="button"
                            className="inline-flex items-center gap-1 px-2.5 py-1 text-[11px] font-medium text-primary-700 bg-primary-50 hover:bg-primary-100 hover:text-primary-800 border border-primary-200/60 rounded transition-colors shadow-2xs"
                            onClick={() => ringsApi.downloadChallanXlsx(row.id).catch((e) => window.alert(e.message || 'Failed to download challan Excel'))}
                          >
                            Challan Excel
                          </button>
                        ) : (
                          <span className="text-gray-300">—</span>
                        )}
                      </td>
                    </tr>
                    );
                  })}
                  {rows.length === 0 && (
                    <tr>
                      <td colSpan={23} className="py-12 text-center text-sm text-gray-400 font-medium">
                        No posted dispatches found matching current filters.
                      </td>
                    </tr>
                  )}
                </tbody>
                {rows.length > 0 && (
                  <tfoot className="bg-gray-100/90 font-bold text-gray-900 border-t-2 border-gray-300">
                    <tr>
                      <td colSpan={5} className={`${tdLeft} font-bold text-gray-900 uppercase tracking-wider`}>
                        Total ({rows.length} {rows.length === 1 ? 'record' : 'records'})
                      </td>
                      <td colSpan={3} className={tdCenter}>—</td>
                      <td className={tdRight}>{totals.pallets}</td>
                      <td className={`${tdRight} text-primary-900`}>{formatQty(totals.qty)}</td>
                      <td className={tdRight}>—</td>
                      <td className={tdRight}>₹ {formatCurrency(totals.basicValue)}</td>
                      <td className={tdRight}>₹ {formatCurrency(totals.taxAmount)}</td>
                      <td className={`${tdRight} text-primary-900`}>₹ {formatCurrency(totals.invValue)}</td>
                      <td colSpan={4} className={tdCenter}>—</td>
                      <td className={tdRight}>{formatWeight(totals.grossWeight)} kg</td>
                      <td colSpan={4} className={tdCenter}></td>
                    </tr>
                  </tfoot>
                )}
              </table>
            </div>
          )}
        </Card.Body>
      </Card>
      <InvoiceRemarkDialog remarkEditor={remarkEditor} />
    </div>
  );
};

export default RingsSalesPage;
