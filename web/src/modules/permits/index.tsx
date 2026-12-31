/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 */

import React from 'react';

const PermitApplyPage = React.lazy(() => import('./PermitApplyPage.jsx'));
const MyPermitsPage = React.lazy(() => import('./MyPermitsPage.jsx'));
const PermitsReviewPage = React.lazy(() => import('./PermitsReviewPage.jsx'));
const PermitCatalogAdminPage = React.lazy(() => import('./PermitCatalogAdminPage.jsx'));
const PermitsReportsPage = React.lazy(() => import('./PermitsReportsPage.jsx'));
const PropertyProfilePage = React.lazy(() => import('./PropertyProfilePage.jsx'));
const FieldInspectorPage = React.lazy(() => import('./FieldInspectorPage.jsx'));

const permitsModule = {
  id: 'permits',
  advancedSections: ['field-inspector', 'properties', 'permits-reports', 'preferences-permits'],
  featurePages: [[/^permits-reports$/, 'reports'], [/^properties$/, 'property_360']],
  prefNavItems: [
    { section: 'preferences-permits', label: 'Permit Preferences', permission: 'permits.manage' },
  ],
  routes: [
    // The application form as staff use it for someone else: under the queue, so that the Staff menu stays.
    { path: 'permits-review/new', permission: 'permits.manage', component: PermitApplyPage, props: { fromQueue: true } },
    { path: 'permits-apply', permission: ['permits.submit', 'permits.manage'], component: PermitApplyPage },
    { path: 'permit-apply', movedTo: 'permits-apply' },
    { path: 'my-permits/:id?/:tab?', permission: ['permits.submit', 'permits.manage'], component: MyPermitsPage },
    { path: 'permits-review/:id?/:tab?', permission: 'permits.manage', component: PermitsReviewPage },
    { path: 'permits-reports', permission: 'permits.manage', component: PermitsReportsPage },
    { path: 'field-inspector/:tab?/:id?', permission: 'permits.manage', component: FieldInspectorPage },
    { path: 'properties', permission: 'permits.manage', component: PropertyProfilePage },
    { path: 'preferences-permits/:tab?', permission: 'permits.manage', component: PermitCatalogAdminPage },
    { path: 'permits-catalog-admin/*', movedTo: 'preferences-permits/*' },
  ],
};

export default permitsModule;
