import apiClient from '../../../services/api/client';
import { ENDPOINTS } from '../../../services/api/endpoints';
import { unwrapData } from '../../../services/api/unwrap';

export const dashboardApi = {
  options: async () => unwrapData(await apiClient.get(ENDPOINTS.DASHBOARD.OPERATIONS + '/options')),
  operations: async (days, filters) => unwrapData(await apiClient.get(ENDPOINTS.DASHBOARD.OPERATIONS, { params: { days, ...filters } })),
  summary: async () => unwrapData(await apiClient.get(ENDPOINTS.DASHBOARD.SUMMARY)),
};
