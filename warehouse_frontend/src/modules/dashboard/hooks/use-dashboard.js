import { useQuery } from '@tanstack/react-query';
import { useAuthStore } from '../../../store/auth.store';
import { dashboardApi } from '../api/dashboard.api';

/** Poll dashboard metrics so the home page stays near real-time. */
export const useDashboardSummary = (options = {}) => {
  const company = useAuthStore((state) => state.companyContext);
  const viewerId = useAuthStore((state) => state.user?.id);
  const { refetchInterval = 30_000, ...rest } = options;
  return useQuery({
    queryKey: ['dashboard', 'summary', viewerId, company],
    queryFn: () => dashboardApi.summary(),
    refetchInterval,
    refetchOnWindowFocus: true,
    ...rest,
  });
};
