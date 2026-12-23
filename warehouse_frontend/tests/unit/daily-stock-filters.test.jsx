import { describe, it, expect, beforeEach, vi } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import React from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import DailyStockReportPage from '../../src/modules/reports/pages/DailyStockReportPage';
import { reportsApi } from '../../src/modules/reports/api/reports.api';
import { useAuthStore } from '../../src/store/auth.store';

vi.mock('../../src/modules/vendors/hooks/use-vendors', () => ({
  useVendors: () => ({ data: { items: [] } }),
}));

describe('DailyStockReportPage period and date filters', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    useAuthStore.setState({
      user: { id: 'u1', is_superuser: true },
      permissions: ['*'],
    });
  });

  it('triggers API queries for period tabs, single date, and from-to date range', async () => {
    const stockSpy = vi.spyOn(reportsApi, 'getDailyStockReports').mockResolvedValue({
      items: [
        {
          product_code: 'IM6004',
          product_name: 'Ring 6004',
          category_name: 'Rings',
          warehouse_name: 'SLN BLR',
          location_code: 'MAIN',
          vendor_name: 'Aashita',
          batch_number: 'H1',
          quantity_on_hand: 100,
          received_qty: 20,
          dispatched_qty: 10,
          quantity_reserved: 0,
          quantity_available: 100,
          uom_code: 'PCS',
        },
      ],
      pagination: { total: 1, total_pages: 1 },
    });
    const outwardSpy = vi.spyOn(reportsApi, 'getOutwardReports').mockResolvedValue({
      items: [],
      pagination: { total: 0, total_pages: 1 },
    });

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <DailyStockReportPage />
        </MemoryRouter>
      </QueryClientProvider>
    );

    await screen.findByText('IM6004');

    // Switching to Weekly Summary passes period=WEEKLY and Monday..today range
    fireEvent.click(screen.getByRole('button', { name: 'Weekly Summary' }));
    await waitFor(() => {
      expect(stockSpy).toHaveBeenCalledWith(
        expect.objectContaining({ period: 'WEEKLY' })
      );
    });

    // Switching to Single Date mode and picking a single date sends date_from === date_to
    fireEvent.click(screen.getByRole('button', { name: 'Single Date' }));
    const singleInput = screen.getByLabelText('Single Date');
    fireEvent.change(singleInput, { target: { value: '2026-12-08' } });

    await waitFor(() => {
      expect(stockSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          date_from: '2026-12-08',
          date_to: '2026-12-08',
        })
      );
      expect(outwardSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          date_from: '2026-12-08',
          date_to: '2026-12-08',
        })
      );
    });

    // Switching to From - To Date mode and setting a range sends both bounds
    fireEvent.click(screen.getByRole('button', { name: 'From – To Date' }));
    fireEvent.change(screen.getByLabelText('From Date'), { target: { value: '2026-12-04' } });
    fireEvent.change(screen.getByLabelText('To Date'), { target: { value: '2026-12-06' } });

    await waitFor(() => {
      expect(stockSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          date_from: '2026-12-04',
          date_to: '2026-12-06',
        })
      );
    });
  });
});
