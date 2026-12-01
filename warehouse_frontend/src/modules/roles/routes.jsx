import React, { lazy } from 'react';

const RoleListPage = lazy(() => import('./pages/RoleListPage'));
const PermissionListPage = lazy(() => import('./pages/PermissionListPage'));
const RoleEditorPage = lazy(() => import('./pages/RoleEditorPage'));

export const roleRoutes = [{
  path: 'roles',
  children: [
    { index: true, element: <RoleListPage /> },
    { path: 'new', element: <RoleEditorPage mode="create" /> },
    { path: 'permissions', element: <PermissionListPage /> },
    { path: ':id', element: <RoleEditorPage mode="view" /> },
    { path: ':id/edit', element: <RoleEditorPage mode="edit" /> },
  ],
}];
