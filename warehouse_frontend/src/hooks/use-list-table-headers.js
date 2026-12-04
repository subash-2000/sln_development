import { useEffect } from 'react';

export default function useListTableHeaders(workspaceRef, enabled) {
  useEffect(() => {
    const workspace = workspaceRef.current;
    const navbar = document.querySelector('[data-workspace-navbar]');
    if (!enabled || !workspace || !navbar) return;

    function updateHeight() {
      workspace.style.setProperty('--workspace-navbar-height', `${navbar.offsetHeight}px`);
    }

    const observer = new ResizeObserver(updateHeight);
    observer.observe(navbar);
    updateHeight();
    return () => {
      observer.disconnect();
      workspace.style.removeProperty('--workspace-navbar-height');
    };
  }, [workspaceRef, enabled]);
}
