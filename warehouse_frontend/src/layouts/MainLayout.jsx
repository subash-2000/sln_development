import React, { useEffect, useRef } from 'react';
import { Outlet } from 'react-router-dom';
import { useAppearance } from '../store/appearance.store';
import ModernNavigation from '../components/navigation/ModernNavigation';
import useListTableHeaders from '../hooks/use-list-table-headers';
import Navbar from '../components/navigation/Navbar';
import { useAuthStore } from '../store/auth.store';
import { useCompanies } from '../modules/companies/hooks/use-companies';
import Loader from '../components/common/Loader';
import WorkspaceBreadcrumbs from '../components/navigation/WorkspaceBreadcrumbs';

/**
 * Main Application Layout
 */
const MainLayout = () => {
  const modern = useAppearance((s) => s.theme === 'modern');
  const railVisible = useAppearance((s) => s.railVisible);
  const { companyContext, setContext } = useAuthStore();
  const { data: companiesData, isLoading } = useCompanies({ page_size: 10 });
  const companies = companiesData?.items || [];

  // Initialize tenant context if not set
  useEffect(() => {
    if (!companyContext && companies.length > 0) {
      setContext(companies[0].id, null);
    }
  }, [companies, companyContext, setContext]);

  const initializing = isLoading || (!companyContext && companies.length > 0);
  const workspace = useRef(null);
  useListTableHeaders(workspace, !initializing);

  if (initializing) {
    return <Loader fullPage message="Initializing workspace..." />;
  }

  return (
    <div className={modern ? 'modern-wms flex min-h-screen bg-gray-50' : 'min-h-screen bg-gray-50 flex flex-col'}>
      {modern && <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@500;600;700;800&display=swap" />}
      {modern && railVisible && <ModernNavigation.Rail />}
      <div className={modern ? 'modern-workspace flex min-w-0 flex-1 flex-col' : 'contents'}>
        <Navbar modern={modern} />
        <main ref={workspace} className="flex min-w-0 flex-1 flex-col overflow-y-auto px-4 pb-4 pt-3 md:px-6 md:pb-6 lg:px-8 lg:pb-8">
          <div className="max-w-[1600px] w-full min-w-0 mx-auto flex-1 flex flex-col">
            <WorkspaceBreadcrumbs><Outlet /></WorkspaceBreadcrumbs>
          </div>
        </main>
      </div>
    </div>
  );
};

export default MainLayout;
