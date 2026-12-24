import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import apiClient from '../../../services/api/client';

export function useInlineInvoice({ remarkOnly = false } = {}) {
  const [draft, setDraft] = useState(null);
  const queryClient = useQueryClient();
  const save = useMutation({
    mutationFn: async () => {
      const { id, deliveryChallanId, values } = draft;
      const details = Object.fromEntries(Object.entries(values).map(([key, value]) => [
        key, String(value ?? '').trim() || null,
      ]));
      if (remarkOnly) {
        return apiClient.patch(`/sales-tax-invoices/dispatch/${deliveryChallanId}/remark`, { remarks: details.remarks });
      }
      if ((!id || 'invoice_number' in details) &&
        (!details.invoice_number || !details.invoice_date || details.invoice_amount == null)) {
        throw new Error('Enter the invoice number, date, and amount.');
      }
      if ('tax_amount' in details && details.tax_amount == null) details.tax_amount = '0';
      return id
        ? apiClient.patch(`/sales-tax-invoices/${id}/details`, details)
        : apiClient.post('/sales-tax-invoices', { delivery_challan_id: deliveryChallanId, ...details });
    },
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['sales-tax-tracking'] }),
        queryClient.invalidateQueries({ queryKey: ['rings-sales'] }),
        queryClient.invalidateQueries({ queryKey: ['rings-documents'] }),
        queryClient.invalidateQueries({ queryKey: ['rings-document'] }),
      ]);
      setDraft(null);
    },
  });

  return {
    draft, save,
    start(id, deliveryChallanId, values, rowKey = deliveryChallanId) {
      save.reset();
      setDraft({ id, deliveryChallanId, rowKey, values });
    },
    change(key, value) {
      setDraft(current => ({ ...current, values: { ...current.values, [key]: value } }));
    },
    cancel() {
      save.reset();
      setDraft(null);
    },
  };
}
