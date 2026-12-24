import React, { useRef, useState } from 'react';
import { FileUp, Upload, X } from 'lucide-react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import PageHeader from '../../../components/common/PageHeader';
import Card from '../../../components/ui/Card';
import Button from '../../../components/ui/Button';
import DataTable from '../../../components/tables/DataTable';
import StatusBadge from '../../../components/ui/StatusBadge';
import apiClient from '../../../services/api/client';
import { unwrapData, unwrapList } from '../../../services/api/unwrap';

import { usePermission } from '../../../components/navigation/section-access';
import { useInlineInvoice } from '../hooks/use-inline-invoice';
import { InvoiceCell, InvoiceEditActions, InvoiceRemarkDialog } from '../components/InlineInvoice';
import { formatCurrency, formatDate } from '../../../utils/formatters';

const field = 'w-full bg-white border border-gray-200 rounded-lg px-4 py-2 text-sm focus:ring-2 focus:ring-primary-500 focus:border-transparent outline-none';
const label = 'block text-sm font-medium text-gray-700 space-y-1.5';
const normalizeInvoiceNo = (val) => String(val ?? '').trim().replace(/\s+/g, '').toUpperCase();

const emptyForm = () => ({
  delivery_challan_id: '', invoice_number: '', invoice_date: '',
  invoice_amount: '', tax_amount: '0', remarks: '',
  packing_weight: '', gross_weight: '', eway_bill_number: '', ackn_copies_status: '',
  product_prices: {},
});

export default function SalesTaxTrackingPage() {
  const canEdit = usePermission('invoice.create');
  const canExport = usePermission('finance.export');
  const editor = useInlineInvoice();
  const remarkEditor = useInlineInvoice({ remarkOnly: true });
  const editingRemark = !!remarkEditor.draft;
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState('');
  const invoiceInputRef = useRef(null);
  const queryClient = useQueryClient();
  const [show, setShow] = useState(false);
  const [form, setForm] = useState(emptyForm);
  const formRef = useRef(form);
  formRef.current = form;
  const [scanCheck, setScanCheck] = useState(null);
  const [selectedDispatch, setSelectedDispatch] = useState(null);
  const { data, isLoading, error } = useQuery({
    queryKey: ['sales-tax-tracking'],
    queryFn: async () => unwrapList(await apiClient.get('/sales-tax-invoices', { params: { page_size: 200 } })),
  });
  const openTracking = (dispatch) => {
    setSelectedDispatch(dispatch);
    setScanCheck(null);
    setForm({
      ...emptyForm(), delivery_challan_id: dispatch.delivery_challan_id, remarks: dispatch.remarks ?? '',
      invoice_number: dispatch.invoice_number ?? '',
      product_prices: dispatch.product_prices || {},
      ...(dispatch.id ? {
        invoice_number: dispatch.invoice_number, invoice_date: dispatch.invoice_date,
        invoice_amount: dispatch.invoice_amount, tax_amount: dispatch.tax_amount,
        packing_weight: dispatch.packing_weight ?? '',
        gross_weight: dispatch.gross_weight ?? '', eway_bill_number: dispatch.eway_bill_number ?? '',
        ackn_copies_status: dispatch.ackn_copies_status ?? '',
      } : {}),
    });
    create.reset();
    scan.reset();
    setShow(true);
  };
  const create = useMutation({
    mutationFn: async (payload) => {
      const details = {
        invoice_number: payload.invoice_number.trim(),
        invoice_date: payload.invoice_date,
        invoice_amount: payload.invoice_amount,
        tax_amount: payload.tax_amount || '0',
        packing_weight: payload.packing_weight || null,
        gross_weight: payload.gross_weight || null,
        eway_bill_number: payload.eway_bill_number.trim() || null,
        ackn_copies_status: payload.ackn_copies_status.trim() || null,
        remarks: payload.remarks.trim() || null,
        product_prices: Object.fromEntries(Object.entries(payload.product_prices).filter(([, price]) =>
          price.unit_rate !== '' || price.basic_value !== ''
        )),
      };
      return selectedDispatch.id
        ? unwrapData(await apiClient.patch(`/sales-tax-invoices/${selectedDispatch.id}/details`, details))
        : unwrapData(await apiClient.post('/sales-tax-invoices', {
        delivery_challan_id: payload.delivery_challan_id,
        ...details,
      }));
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['sales-tax-tracking'] });
      queryClient.invalidateQueries({ queryKey: ['rings-sales'] });
      queryClient.invalidateQueries({ queryKey: ['rings-documents'] });
      queryClient.invalidateQueries({ queryKey: ['rings-document'] });
      setShow(false);
      setScanCheck(null);
      setSelectedDispatch(null);
      setForm(emptyForm());
    },
  });
  const scan = useMutation({
    mutationFn: async (file) => {
      const upload = new FormData();
      upload.append('file', file);
      return unwrapData(await apiClient.post('/sales-tax-invoices/scan', upload, {
        headers: { 'Content-Type': 'multipart/form-data' },
        timeout: 120000,
      }));
    },
    onSuccess: ({ price_rows = [], ...details }) => {
      const scanned = Object.fromEntries(Object.entries(details).map(([key, value]) => [key, value == null ? '' : String(value)]));
      const normalize = (value) => String(value).toUpperCase().replace(/[^A-Z0-9]+/g, ' ').trim();
      const productPrices = {};
      const products = Object.entries(selectedDispatch?.products || {}).map(([id, sku]) => [id, normalize(sku)]);
      const pricesByProduct = new Map();
      for (const row of price_rows) {
        const description = ` ${normalize(row.description)} `;
        const matches = products.filter(([, sku]) => sku && description.includes(` ${sku} `));
        if (matches.length !== 1) continue;
        const [id] = matches[0];
        const prices = pricesByProduct.get(id) || [];
        prices.push(row);
        pricesByProduct.set(id, prices);
      }
      for (const [id, prices] of pricesByProduct) {
        if (prices.length !== 1) continue;
        const [{ unit_rate, basic_value }] = prices;
        productPrices[id] = { unit_rate, basic_value };
      }

      const entered = String(formRef.current?.invoice_number || '').trim();
      const scannedInv = String(scanned.invoice_number || '').trim();
      const { invoice_number: _scannedInvField, ...otherScannedFields } = scanned;
      const lineInvoices = Array.isArray(selectedDispatch?.line_invoice_numbers)
        ? selectedDispatch.line_invoice_numbers
        : [];
      const matchesEntered =
        (entered && normalizeInvoiceNo(entered) === normalizeInvoiceNo(scannedInv)) ||
        lineInvoices.some((inv) => normalizeInvoiceNo(inv) === normalizeInvoiceNo(scannedInv));

      if (!entered) {
        setForm((current) => ({ ...current, ...scanned, product_prices: productPrices }));
        setScanCheck({
          status: 'captured',
          scanned: scannedInv,
          scannedFields: scanned,
          productPrices,
        });
        return;
      }

      if (matchesEntered) {
        setForm((current) => ({
          ...current,
          ...otherScannedFields,
          invoice_number: current.invoice_number,
          product_prices: productPrices,
        }));
        setScanCheck({
          status: 'matched',
          entered,
          scanned: scannedInv,
          scannedFields: scanned,
          productPrices,
        });
        return;
      }

      setScanCheck({
        status: 'mismatch',
        entered,
        scanned: scannedInv,
        scannedFields: scanned,
        productPrices,
      });
    },
  });
  const columns = [
    { key: 'dispatch_date', label: 'Dispatch Date', type: 'date' },
    { key: 'dispatch_number', label: 'Dispatch No.' },
    { key: 'delivery_challan_number', label: 'Delivery Challan' },
    { key: 'supplier_name', label: 'Supplier' },
    { key: 'customer_name', label: 'Dispatched To' },
    { key: 'vehicle_number', label: 'Vehicle No.' },
    { key: 'invoice_number', label: 'Supplier Tax Invoice' },
    { key: 'invoice_date', label: 'Invoice Date', type: 'date' },
    { key: 'invoice_amount', label: 'Invoice Amount', type: 'currency' },
    { key: 'tax_amount', label: 'Tax', type: 'currency' },
    { key: 'packing_weight', label: 'Packaging Weight (kg)' },
    { key: 'gross_weight', label: 'Gross Weight (kg)' },
    { key: 'eway_bill_number', label: 'E-Way Bill Number' },
    { key: 'remarks', label: 'Remark' },
    { key: 'ackn_copies_status', label: 'ACKN Copies Status' },
    { key: 'tracking_status', label: 'Status', render: (value) => <StatusBadge status={value} /> },
  ];
  const editableTypes = {
    invoice_number: 'text', invoice_date: 'date', invoice_amount: 'number',
    tax_amount: 'number', packing_weight: 'number', gross_weight: 'number',
    eway_bill_number: 'text', ackn_copies_status: 'text', remarks: 'text',
  };
  const startEdit = (row) => editor.start(row.id, row.delivery_challan_id,
    Object.fromEntries(Object.keys(editableTypes).map(key => [key, row[key]])));
  const tableColumns = columns.map(column => {
    const type = editableTypes[column.key];
    if (!type) return column;
    if (column.key === 'remarks' && canEdit) {
      return {
        ...column,
        render: (value, row) => (
          <InvoiceCell editor={editor} rowKey={row.delivery_challan_id} name="remarks" label="Remark">
            <button
              type="button"
              className="block max-w-64 truncate rounded text-left text-primary-700 hover:underline disabled:text-gray-500"
              aria-label={value ? 'Edit remark' : 'Add remark'}
              title={value || 'Add remark'}
              disabled={!!editor.draft}
              onClick={() => remarkEditor.start(row.id, row.delivery_challan_id, { remarks: value })}
            >
              {value || 'Add remark'}
            </button>
          </InvoiceCell>
        ),
      };
    }
    return {
      ...column,
      render: (value, row) => (
        <InvoiceCell editor={editor} rowKey={row.delivery_challan_id} name={column.key} label={column.label} type={type}>
          {value == null || value === '' ? '-' : column.type === 'date' ? formatDate(value)
            : column.type === 'currency' ? formatCurrency(value) : value}
        </InvoiceCell>
      ),
    };
  });
  const exportExcel = async () => {
    setExporting(true);
    setExportError('');
    try {
      const rows = [];
      let page = 1;
      while (true) {
        const result = unwrapList(await apiClient.get('/sales-tax-invoices', { params: { page, page_size: 200 } }));
        const items = result?.items || [];
        rows.push(...items);
        if (items.length < 200 || rows.length >= (result?.pagination?.total ?? Infinity)) break;
        page += 1;
      }
      const { exportSupplierTaxInvoicesToExcel } = await import('../../reports/utils/excel-export');
      await exportSupplierTaxInvoicesToExcel([...columns, { key: 'price_details', label: 'Invoice Product Prices' }], rows.map(row => ({
        ...row,
        price_details: Object.entries(row.product_prices || {}).map(([id, price]) =>
          `${row.products?.[id] || id}: ${price.unit_rate} / ${price.basic_value}`
        ).join('\n'),
      })));
    } catch (err) {
      setExportError(err.response?.data?.message || err.message);
    } finally {
      setExporting(false);
    }
  };
  const set = (key) => (event) => setForm((current) => ({ ...current, [key]: event.target.value }));
  const handleInvoiceNumberChange = (event) => {
    const val = event.target.value;
    setForm((current) => ({ ...current, invoice_number: val }));
    if (scanCheck?.scanned) {
      const trimmed = val.trim();
      if (trimmed && normalizeInvoiceNo(trimmed) === normalizeInvoiceNo(scanCheck.scanned)) {
        const { invoice_number: _ignored, ...otherFields } = scanCheck.scannedFields || {};
        setForm((current) => ({
          ...current,
          ...otherFields,
          invoice_number: val,
          product_prices: scanCheck.productPrices || current.product_prices,
        }));
        setScanCheck((curr) => (curr ? { ...curr, status: 'matched', entered: trimmed } : curr));
      } else if (scanCheck.status === 'matched') {
        setScanCheck((curr) => (curr ? { ...curr, status: 'mismatch', entered: trimmed } : curr));
      }
    }
  };
  const applyScannedMismatch = (useScannedNumber) => {
    if (!scanCheck || scanCheck.status !== 'mismatch') return;
    const { scannedFields = {}, productPrices = {}, entered, scanned } = scanCheck;
    const { invoice_number: _scannedNo, ...otherFields } = scannedFields;
    setForm((current) => ({
      ...current,
      ...otherFields,
      invoice_number: useScannedNumber ? scanned : current.invoice_number,
      product_prices: productPrices,
    }));
    setScanCheck(
      useScannedNumber
        ? { status: 'captured', scanned, scannedFields, productPrices }
        : { status: 'kept', entered, scanned, scannedFields, productPrices }
    );
  };
  const setPrice = (id, key, value) => setForm(current => ({
    ...current,
    product_prices: {
      ...current.product_prices,
      [id]: { unit_rate: '', basic_value: '', ...current.product_prices[id], [key]: value },
    },
  }));

  return (
    <div className="space-y-6">
      <PageHeader
        title="Supplier Tax Invoice Tracking"
        actions={canExport && <Button onClick={exportExcel} isLoading={exporting} isDisabled={!!editor.draft || editingRemark || show || !data?.items?.length}>Export Excel</Button>}
        description="Posted dispatches and the supplier tax invoices received against them."
        breadcrumbs={[{ label: 'Dashboard', to: '/dashboard' }, { label: 'Finance' }, { label: 'Supplier Tax Invoices' }]}
      />
      {(exportError || editor.save.error) && (
        <p role="alert" className="text-sm text-red-600">
          {exportError || editor.save.error?.response?.data?.message || editor.save.error?.message}
        </p>
      )}
      <DataTable
        singleLine
        columns={tableColumns}
        data={data?.items || []}
        isLoading={isLoading}
        error={error}
        emptyTitle="No posted dispatches found"
        emptyDescription="Posted outward dispatches will automatically appear here."
        actions={canEdit ? (row) => editor.draft?.rowKey === row.delivery_challan_id ? (
          <InvoiceEditActions editor={editor} />
        ) : row.id ? (
          <span className="inline-flex gap-1">
            <Button size="sm" variant="secondary" isDisabled={!!editor.draft} onClick={() => startEdit(row)}>Edit Details</Button>
            <Button size="sm" variant="secondary" isDisabled={!!editor.draft} onClick={() => openTracking(row)}>Upload Invoice</Button>
          </span>
        ) : (
          <Button size="sm" isDisabled={!!editor.draft} onClick={() => openTracking(row)}>Capture Invoice</Button>
        ) : undefined}
      />
      <InvoiceRemarkDialog remarkEditor={remarkEditor} />
      {show && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" role="dialog" aria-modal="true">
          <Card className="w-full max-w-4xl max-h-[90vh] overflow-y-auto shadow-xl">
            <Card.Header className="sticky top-0 z-10 flex items-center justify-between bg-white">
              <div>
                <Card.Title>{selectedDispatch?.id ? 'Edit Supplier Invoice Details' : 'Capture Supplier Tax Invoice'}</Card.Title>
                <p className="mt-1 text-sm text-gray-500">
                  {selectedDispatch?.supplier_name} · {selectedDispatch?.delivery_challan_number}
                </p>
              </div>
              <button type="button" aria-label="Close" disabled={scan.isPending || create.isPending} onClick={() => setShow(false)}><X className="h-5 w-5 text-gray-500" /></button>
            </Card.Header>
            <Card.Body>
              <form onSubmit={(event) => { event.preventDefault(); if (!scan.isPending && !create.isPending) create.mutate(form); }} className="grid grid-cols-1 md:grid-cols-3 gap-5">
                <div className="flex justify-end md:col-span-3">
                  <input ref={invoiceInputRef} type="file" accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg" className="hidden" disabled={scan.isPending || create.isPending}
                    onChange={(event) => {
                      const file = event.target.files?.[0];
                      event.target.value = '';
                      if (file) scan.mutate(file);
                    }} />
                  <Button type="button" size="sm" variant="secondary"
                    leftIcon={<Upload size={16} />} isLoading={scan.isPending}
                    isDisabled={create.isPending} onClick={() => invoiceInputRef.current?.click()}>
                    {scan.isPending ? 'Reading…' : 'Upload Invoice (PDF / Image)'}
                  </Button>
                </div>
                {scan.isPending && <p role="status" className="md:col-span-3 text-sm text-gray-600">Reading invoice…</p>}
                {scanCheck?.status === 'matched' && (
                  <div role="status" className="md:col-span-3 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
                    Verified: Uploaded invoice number (<strong>{scanCheck.scanned}</strong>) matches the entered Supplier Tax Invoice. Review the captured values before saving.
                  </div>
                )}
                {scanCheck?.status === 'captured' && (
                  <div role="status" className="md:col-span-3 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
                    Captured invoice number <strong>{scanCheck.scanned}</strong> and details from the uploaded file. Review and fill any missing fields before saving.
                  </div>
                )}
                {scanCheck?.status === 'kept' && (
                  <div role="status" className="md:col-span-3 rounded-lg border border-blue-200 bg-blue-50 px-3 py-2 text-sm text-blue-800">
                    Kept entered invoice number (<strong>{scanCheck.entered}</strong>) and filled other details from uploaded file ({scanCheck.scanned}).
                  </div>
                )}
                {scanCheck?.status === 'mismatch' && (
                  <div role="alert" className="md:col-span-3 space-y-2 rounded-lg border border-red-200 bg-red-50 px-3.5 py-3 text-sm text-red-800">
                    <p className="font-semibold">
                      Invoice Number Mismatch: Entered Supplier Tax Invoice is <code>{scanCheck.entered}</code>, but the uploaded file shows <code>{scanCheck.scanned}</code>.
                    </p>
                    <p className="text-xs text-red-700">
                      Please upload the matching invoice file, or choose whether to update the invoice number from the uploaded file or keep your entered number.
                    </p>
                    <div className="flex flex-wrap gap-2 pt-1">
                      <Button type="button" size="sm" onClick={() => applyScannedMismatch(true)}>
                        Use Uploaded ({scanCheck.scanned}) &amp; Fill Details
                      </Button>
                      <Button type="button" size="sm" variant="secondary" onClick={() => applyScannedMismatch(false)}>
                        Keep Entered ({scanCheck.entered}) &amp; Fill Details
                      </Button>
                    </div>
                  </div>
                )}
                {scan.error && <p role="alert" className="md:col-span-3 text-sm text-red-600">{scan.error.response?.data?.message || scan.error.message}</p>}
                <label className={label}>Dispatch Number<input readOnly className={`${field} bg-gray-50`} value={selectedDispatch?.dispatch_number || ''} /></label>
                <label className={label}>Delivery Challan<input readOnly className={`${field} bg-gray-50`} value={selectedDispatch?.delivery_challan_number || ''} /></label>
                <label className={label}>Supplier<input readOnly className={`${field} bg-gray-50`} value={selectedDispatch?.supplier_name || ''} /></label>
                <label className={label}>
                  <span className="flex items-center justify-between gap-2">
                    <span>Tax Invoice Number *</span>
                    {scanCheck?.status === 'matched' && <span className="text-[11px] font-semibold text-emerald-700">Matched</span>}
                    {scanCheck?.status === 'mismatch' && <span className="text-[11px] font-semibold text-red-600">Mismatch</span>}
                  </span>
                  <input required maxLength={100} className={field} value={form.invoice_number} onChange={handleInvoiceNumberChange} />
                </label>
                <label className={label}>Invoice Date *<input required type="date" className={field} value={form.invoice_date} onChange={set('invoice_date')} /></label>
                <label className={label}>Invoice Amount *<input required type="number" min="0" step="0.01" className={field} value={form.invoice_amount} onChange={set('invoice_amount')} /></label>
                <label className={label}>Tax Amount<input type="number" min="0" step="0.01" className={field} value={form.tax_amount} onChange={set('tax_amount')} /></label>
                <label className={label}>Packaging Weight (kg)<input type="number" min="0" step="0.001" className={field} value={form.packing_weight} onChange={set('packing_weight')} /></label>
                <label className={label}>Gross Weight (kg)<input type="number" min="0" step="0.001" className={field} value={form.gross_weight} onChange={set('gross_weight')} /></label>
                <label className={label}>E-Way Bill Number<input maxLength={100} className={field} value={form.eway_bill_number} onChange={set('eway_bill_number')} /></label>
                <label className={label}>ACKN Copies Status (Manual)<input maxLength={100} className={field} value={form.ackn_copies_status} onChange={set('ackn_copies_status')} /></label>
                <label className={`${label} md:col-span-3`}>Remarks<textarea className={`${field} min-h-20 resize-y`} value={form.remarks} onChange={set('remarks')} /></label>
                {!!Object.keys(selectedDispatch?.products || {}).length && (
                  <fieldset className="space-y-3 md:col-span-3">
                    <legend className="text-sm font-semibold text-gray-900">Invoice Product Prices</legend>
                    <p className="text-xs text-gray-600">Review the scanned rate and taxable amount for each SKU. Enter any missing values directly from the invoice.</p>
                    {Object.entries(selectedDispatch.products).map(([id, sku]) => {
                      const price = form.product_prices[id] || {};
                      return (
                        <div key={id} className="grid items-end gap-3 sm:grid-cols-3">
                          <span className="py-2 text-sm font-medium">{sku}</span>
                          <label className={label}>Invoice Rate
                            <input aria-label={`${sku} invoice rate`} className={field} type="number" min="0" step="0.000001"
                              required={!!price.basic_value} value={price.unit_rate ?? ''}
                              onChange={e => setPrice(id, 'unit_rate', e.target.value)} />
                          </label>
                          <label className={label}>Taxable Amount
                            <input aria-label={`${sku} invoice taxable amount`} className={field} type="number" min="0" step="0.01"
                              required={!!price.unit_rate} value={price.basic_value ?? ''}
                              onChange={e => setPrice(id, 'basic_value', e.target.value)} />
                          </label>
                        </div>
                      );
                    })}
                  </fieldset>
                )}
                {create.error && <div className="md:col-span-3 text-sm text-red-600">{create.error.response?.data?.message || create.error.message}</div>}
                <div className="md:col-span-3 flex justify-end gap-3 border-t border-gray-100 pt-4">
                  <Button type="button" variant="secondary" isDisabled={scan.isPending || create.isPending} onClick={() => setShow(false)}>Cancel</Button>
                  <Button type="submit" isDisabled={scan.isPending || scanCheck?.status === 'mismatch'} isLoading={create.isPending} leftIcon={<FileUp size={16} />}>Save Invoice Details</Button>
                </div>
              </form>
            </Card.Body>
          </Card>
        </div>
      )}
    </div>
  );
}
