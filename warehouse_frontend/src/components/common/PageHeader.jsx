import Button from '../ui/Button';
import Breadcrumb from '../navigation/Breadcrumb';
import { useContext, useLayoutEffect } from 'react';
import { useLocation } from 'react-router-dom';
import { BreadcrumbContext } from '../navigation/BreadcrumbContext';
import { trailFor } from '../navigation/WorkspaceBreadcrumbs';

const PageHeader = ({ title, breadcrumbs, actions, children }) => {
  const actionContent = actions || children;
  const register = useContext(BreadcrumbContext);
  const { pathname } = useLocation();
  useLayoutEffect(() => {
    if (!register) return;
    const entry = { pathname };
    register(entry);
    return () => register((previous) => previous === entry ? null : previous);
  }, [register, pathname]);

  return (
    <div className="wms-page-heading flex flex-col justify-between gap-3 md:flex-row md:items-center">
      <div className="space-y-1">
        {(register || breadcrumbs) && <Breadcrumb items={register ? trailFor(pathname, breadcrumbs || []) : breadcrumbs} />}
        {title && <h1 className="wms-page-title sr-only">{title}</h1>}
      </div>
      {actionContent ? <div className="flex flex-wrap items-center gap-2 md:justify-end">{actionContent}</div> : null}
    </div>
  );
};

export default PageHeader;
export { Button };
