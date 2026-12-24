import { describe, it, expect, beforeEach, vi } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import React from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import SalesTaxTrackingPage from '../../src/modules/billing/pages/SalesTaxTrackingPage';
import apiClient from '../../src/services/api/client';
import { useAuthStore } from '../../src/store/auth.store';

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <SalesTaxTrackingPage />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe('SalesTaxTrackingPage upload invoice verification', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    useAuthStore.setState({
      user: { id: 'u1', is_superuser: true },
      permissions: ['*'],
    });
  });

  it('auto-fills invoice number from upload when no invoice number was entered in picking', async () => {
    vi.spyOn(apiClient, 'get').mockResolvedValue({
      data: [
        {
          id: null,
          delivery_challan_id: 'dc-empty',
          delivery_challan_number: 'RDC-001',
          dispatch_number: 'ROT-001',
          dispatch_date: '2026-12-23',
          supplier_name: 'Aashita',
          customer_name: 'SKF',
          invoice_number: null,
          tracking_status: 'PENDING',
          products: {},
        },
      ],
      pagination: { total: 1 },
    });
    vi.spyOn(apiClient, 'post').mockResolvedValue({
      data: {
        invoice_number: 'AE-2627-777',
        invoice_date: '2026-12-23',
        invoice_amount: '5000.00',
        tax_amount: '900.00',
        price_rows: [],
      },
    });

    const { container } = renderPage();
    fireEvent.click(await screen.findByRole('button', { name: 'Capture Invoice' }));

    const fileInput = container.querySelector('input[type="file"]');
    fireEvent.change(fileInput, {
      target: { files: [new File(['pdf'], 'inv.pdf', { type: 'application/pdf' })] },
    });

    await waitFor(() => {
      expect(screen.getByText(/Captured invoice number/i)).toBeInTheDocument();
    });
    expect(screen.getByLabelText(/Tax Invoice Number/i)).toHaveValue('AE-2627-777');
  });

  it('verifies matching invoice and flags mismatch against entered picking invoice', async () => {
    vi.spyOn(apiClient, 'get').mockResolvedValue({
      data: [
        {
          id: null,
          delivery_challan_id: 'dc-1',
          delivery_challan_number: 'RDC-002',
          dispatch_number: 'ROT-002',
          dispatch_date: '2026-12-23',
          supplier_name: 'Aashita',
          customer_name: 'SKF',
          invoice_number: '09090909090',
          tracking_status: 'PENDING',
          products: {},
        },
      ],
      pagination: { total: 1 },
    });

    const postSpy = vi.spyOn(apiClient, 'post')
      .mockResolvedValueOnce({
        data: {
          invoice_number: 'AE-2627-605',
          invoice_date: '2026-12-23',
          invoice_amount: '8000.00',
          tax_amount: '1440.00',
          price_rows: [],
        },
      })
      .mockResolvedValueOnce({
        data: {
          invoice_number: '09090909090',
          invoice_date: '2026-12-23',
          invoice_amount: '9000.00',
          tax_amount: '1620.00',
          price_rows: [],
        },
      });

    const { container } = renderPage();
    fireEvent.click(await screen.findByRole('button', { name: 'Capture Invoice' }));

    const fileInput = container.querySelector('input[type="file"]');
    fireEvent.change(fileInput, {
      target: { files: [new File(['pdf'], 'wrong.pdf', { type: 'application/pdf' })] },
    });

    await waitFor(() => {
      expect(screen.getByText(/Invoice Number Mismatch/i)).toBeInTheDocument();
    });
    expect(screen.getByRole('button', { name: 'Save Invoice Details' })).toBeDisabled();
    expect(screen.getByLabelText(/Tax Invoice Number/i)).toHaveValue('09090909090');

    // Now upload matching file
    fireEvent.change(fileInput, {
      target: { files: [new File(['pdf'], 'right.pdf', { type: 'application/pdf' })] },
    });

    await waitFor(() => {
      expect(screen.getByText(/Verified: Uploaded invoice number/i)).toBeInTheDocument();
    });
    expect(screen.getByRole('button', { name: 'Save Invoice Details' })).not.toBeDisabled();
    expect(postSpy).toHaveBeenCalledTimes(2);
  });
});
