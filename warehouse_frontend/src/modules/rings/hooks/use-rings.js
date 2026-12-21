import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ringsApi } from '../api/rings.api';

export const useRingsDocuments = (params) =>
  useQuery({
    queryKey: ['rings-documents', params],
    queryFn: () => ringsApi.listDocuments(params),
    placeholderData: (previous) => previous,
  });

export const useRingsSupplierTypes = (vendorId) =>
  useQuery({
    queryKey: ['rings-supplier-types', vendorId],
    queryFn: () => ringsApi.supplierTypes(vendorId),
    enabled: !!vendorId,
  });

export const useCreateRingsInward = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ringsApi.createInward,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['rings-documents'] });
      queryClient.invalidateQueries({ queryKey: ['rings-stock'] });
    },
  });
};

export const useUpdateRingsInward = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }) => ringsApi.updateInward(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['rings-documents'] });
      queryClient.invalidateQueries({ queryKey: ['rings-document'] });
      queryClient.invalidateQueries({ queryKey: ['rings-stock'] });
    },
  });
};

export const useDeleteRingsInward = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ringsApi.deleteInward,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['rings-documents'] });
      queryClient.invalidateQueries({ queryKey: ['rings-stock'] });
      queryClient.invalidateQueries({ queryKey: ['rings-day-close'] });
      queryClient.invalidateQueries({ queryKey: ['inventory'] });
      queryClient.invalidateQueries({ queryKey: ['reports'] });
    },
  });
};

export const useCreateRingsPick = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ringsApi.createPick,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['rings-documents'] });
      queryClient.invalidateQueries({ queryKey: ['rings-stock'] });
    },
  });
};

export const useUpdateRingsPick = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }) => ringsApi.updatePick(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['rings-documents'] });
      queryClient.invalidateQueries({ queryKey: ['rings-stock'] });
    },
  });
};

export const useDeleteRingsPick = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ringsApi.deletePick,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['rings-documents'] });
      queryClient.invalidateQueries({ queryKey: ['rings-stock'] });
      queryClient.invalidateQueries({ queryKey: ['rings-sales'] });
    },
  });
};

export const useRingsDocument = (id) =>
  useQuery({
    queryKey: ['rings-document', id],
    queryFn: () => ringsApi.getDocument(id),
    enabled: !!id,
  });

export const useDispatchRingsPick = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }) => ringsApi.dispatchPick(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['rings-documents'] });
      queryClient.invalidateQueries({ queryKey: ['rings-stock'] });
      queryClient.invalidateQueries({ queryKey: ['rings-sales'] });
    },
  });
};

export const useRingsStock = (params, enabled = true) =>
  useQuery({
    queryKey: ['rings-stock', params],
    queryFn: () => ringsApi.stock(params),
    enabled,
  });

export const useRingsDayClose = (params, enabled = true) =>
  useQuery({
    queryKey: ['rings-day-close', params],
    queryFn: () => ringsApi.dayClose(params),
    enabled,
  });

export const useRingsSales = (params) =>
  useQuery({
    queryKey: ['rings-sales', params],
    queryFn: () => ringsApi.sales(params),
  });

export const useUpdateRingsSalesRate = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ docId, lineId, unitRate }) =>
      ringsApi.updateSalesLineRate(docId, lineId, unitRate),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['rings-sales'] });
      queryClient.invalidateQueries({ queryKey: ['sales-tax-tracking'] });
      queryClient.invalidateQueries({ queryKey: ['rings-documents'] });
      queryClient.invalidateQueries({ queryKey: ['rings-document'] });
    },
  });
};
