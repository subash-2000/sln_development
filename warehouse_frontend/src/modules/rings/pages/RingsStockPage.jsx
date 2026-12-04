import React, { useState } from 'react';
import PageHeader from '../../../components/common/PageHeader';
import Card from '../../../components/ui/Card';
import Input from '../../../components/ui/Input';
import { useRingsDayClose, useRingsStock } from '../hooks/use-rings';

const today = () => new Date().toISOString().slice(0, 10);

const RingsStockPage = () => {
  const [asOf, setAsOf] = useState(today());
  const { data: stock, isLoading, error, refetch } = useRingsStock();
  const { data: closing, isFetching: isClosingFetching, error: closingError, refetch: refetchClosing } =
    useRingsDayClose({ as_of: asOf }, !!asOf);
  const rows = Array.isArray(stock) ? stock : [];
  const closeRows = Array.isArray(closing) ? closing : [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Stock Closing"
        description="Balances by supplier and product type. Closing = opening + inward − outward."
        breadcrumbs={[{ label: 'Dashboard', to: '/dashboard' }, { label: 'Operations' }, { label: 'Stock Closing' }]}
      />
      <Card>
        <Card.Body>
          {error && (
            <p className="text-sm text-red-600 mb-3">
              {error.message} <button type="button" className="underline" onClick={() => refetch()}>Retry</button>
            </p>
          )}
          <p className="text-sm font-medium mb-2">Current stock</p>
          {isLoading ? (
            <p className="text-sm text-gray-500">Loading…</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead data-sticky-list-header>
                  <tr className="text-left text-gray-500 border-b">
                    <th className="py-2">Supplier</th>
                    <th>Type</th>
                    <th>On hand</th>
                    <th>Available</th>
                    <th>Ring wt</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row) => (
                    <tr key={`${row.vendor_id}-${row.product_id}-${row.heat_number}`} className="border-b border-gray-50">
                      <td className="py-2">{row.vendor_name}</td>
                      <td>{row.product_sku}</td>
                      <td>{row.quantity_on_hand}</td>
                      <td>{row.quantity_available}</td>
                      <td>{row.per_ring_weight}</td>
                    </tr>
                  ))}
                  {rows.length === 0 && (
                    <tr><td colSpan={5} className="py-6 text-center text-gray-400">No stock yet</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          )}
        </Card.Body>
      </Card>
      <Card>
        <Card.Body className="space-y-3">
          <div className="flex items-end gap-4">
            <div className="w-48">
              <Input label="Day-wise closing date" type="date" value={asOf} onChange={(e) => setAsOf(e.target.value)} />
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead data-sticky-list-header>
                <tr className="text-left text-gray-500 border-b">
                  <th className="py-2">Supplier</th>
                  <th>Type</th>
                  <th>Opening</th>
                  <th>Inward</th>
                  <th>Outward</th>
                  <th>Closing</th>
                </tr>
              </thead>
              <tbody>
                {closeRows.map((row) => (
                  <tr key={`${row.vendor_id}-${row.product_id}-${row.heat_number}`} className="border-b border-gray-50">
                    <td className="py-2">{row.vendor_name}</td>
                    <td>{row.product_sku}</td>
                    <td>{row.opening_qty}</td>
                    <td>{row.inward_qty}</td>
                    <td>{row.outward_qty}</td>
                    <td>{row.closing_qty}</td>
                  </tr>
                ))}
                {closeRows.length === 0 && !closingError && (
                  <tr><td colSpan={6} className="py-6 text-center text-gray-500">
                    {!asOf ? 'Select a closing date' : isClosingFetching ? 'Loading closing balances…' : 'No stock or movements on this date'}
                  </td></tr>
                )}
              </tbody>
            </table>
          </div>
          {closingError && (
            <p role="alert" className="text-sm text-red-600">
              Could not load closing balances. <button type="button" className="underline" onClick={() => refetchClosing()}>Retry</button>
            </p>
          )}
        </Card.Body>
      </Card>
    </div>
  );
};

export default RingsStockPage;
