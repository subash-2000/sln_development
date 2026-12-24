import { describe, it, expect, beforeEach, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import React from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import RingsPickCreatePage from '../../src/modules/rings/pages/RingsPickCreatePage';

vi.mock('../../src/modules/warehouses/hooks/use-warehouses', () => ({
  useWarehouses: () => ({ data: { items: [] } }),
}));
vi.mock('../../src/modules/vendors/hooks/use-vendors', () => ({
  useVendors: () => ({ data: { items: [] } }),
}));
vi.mock('../../src/modules/customers/hooks/use-customers', () => ({
  useCustomers: () => ({ data: { items: [] } }),
}));
vi.mock('../../src/modules/rings/hooks/use-rings', () => ({
  useRingsDocument: () => ({ data: null, isLoading: false, error: null }),
  useCreateRingsPick: () => ({ mutateAsync: vi.fn(), isPending: false }),
  useUpdateRingsPick: () => ({ mutateAsync: vi.fn(), isPending: false }),
  useRingsStock: () => ({ data: [], isLoading: false }),
}));

describe('RingsPickCreatePage line Supplier Tax Invoice', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('places Supplier Tax Invoice after Heat Number and applies to all lines when requested', async () => {
    const queryClient = new QueryClient();
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <RingsPickCreatePage />
        </MemoryRouter>
      </QueryClientProvider>
    );

    const headers = screen.getAllByRole('columnheader').map((h) => h.textContent.trim());
    const heatIdx = headers.indexOf('Heat Number');
    const taxIdx = headers.indexOf('Supplier Tax Invoice');
    expect(heatIdx).toBeGreaterThan(-1);
    expect(taxIdx).toBe(heatIdx + 1);
    expect(screen.queryByPlaceholderText(/syncs to Supplier Tax Invoices/i)).not.toBeInTheDocument();

    // Add second line
    fireEvent.click(screen.getByRole('button', { name: /Add line/i }));
    const line1Input = screen.getByLabelText('Line 1 Supplier Tax Invoice');
    const line2Input = screen.getByLabelText('Line 2 Supplier Tax Invoice');

    fireEvent.change(line1Input, { target: { value: 'AE-2627-999' } });
    expect(line2Input).toHaveValue('');

    // Apply from line 1 to all lines
    const applyAllButtons = screen.getAllByRole('button', { name: 'Apply all' });
    fireEvent.click(applyAllButtons[0]);
    expect(line2Input).toHaveValue('AE-2627-999');
  });
});
