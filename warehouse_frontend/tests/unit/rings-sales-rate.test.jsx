import { describe, it, expect, beforeEach, vi } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import React from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import RingsSalesPage from '../../src/modules/rings/pages/RingsSalesPage';
import { ringsApi } from '../../src/modules/rings/api/rings.api';
import { useAuthStore } from '../../src/store/auth.store';

vi.mock('../../src/modules/vendors/hooks/use-vendors', () => ({
  useVendors: () => ({ data: { items: [] } }),
}));

describe('RingsSalesPage inline rate edit', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    useAuthStore.setState({
      user: { id: 'u1', is_superuser: true },
      permissions: ['*'],
    });
  });

  it('allows editing and saving the Rate field directly in the list view', async () => {
    const row = {
      id: 'doc-1',
      line_id: 'line-1',
      product_id: 'prod-1',
      document_number: 'ROT-1',
      workflow: 'JOB_WORK',
      vendor_id: 'vendor-1',
      vendor_name: 'Aashita',
      customer_id: 'cust-1',
      customer_name: 'SKF India',
      product_sku: 'IM6004',
      supplier_document_number: 'DC-1',
      challan_date: '2026-12-06',
      transporter_name: 'SP Roadlines',
      pallet_count: 1,
      quantity: 10,
      unit_rate: 19.14,
      basic_value: 191.4,
      igst_amount: null,
      invoice_value: 191.4,
      packing_weight: 1,
      per_ring_weight: 0.1,
      line_gross_weight: 2,
      gross_weight: 2,
      dispatch_date: '2026-12-06',
      sales_tax_invoice_number: '09090909090',
      sales_tax_tracking_id: null,
      sales_tax_invoice_date: null,
      sales_tax_tracking_status: 'PENDING',
      sales_tax_invoice_remarks: null,
    };

    const salesSpy = vi.spyOn(ringsApi, 'sales').mockResolvedValue([row]);
    const updateRateSpy = vi.spyOn(ringsApi, 'updateSalesLineRate').mockResolvedValue({
      ...row,
      unit_rate: 25,
      basic_value: 250,
      invoice_value: 250,
    });

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <RingsSalesPage />
        </MemoryRouter>
      </QueryClientProvider>
    );

    const editBtn = await screen.findByRole('button', { name: /Edit rate/i }, { timeout: 4000 });
    fireEvent.click(editBtn);

    const rateInput = screen.getByLabelText('Rate');
    fireEvent.change(rateInput, { target: { value: '25' } });
    expect(screen.getAllByText('250.00').length).toBeGreaterThanOrEqual(1);

    fireEvent.click(screen.getByRole('button', { name: /Save rate/i }));

    await waitFor(() => {
      expect(updateRateSpy).toHaveBeenCalledWith('doc-1', 'line-1', '25');
    });
    expect(salesSpy).toHaveBeenCalled();
  });
});
