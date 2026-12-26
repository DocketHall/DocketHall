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
  menuEntries: { 'permits-catalog-admin': 'preferences-permits' },
  advancedSections: ['field-inspector', 'properties', 'permits-reports', 'preferences-permits'],
  featurePages: [[/^permits-reports$/, 'reports'], [/^properties$/, 'property_360']],
  prefNavItems: [
    { section: 'preferences-permits', label: 'Permit Preferences', permission: 'permits.manage' },
  ],
  routes: [
    {
      // The application form as staff use it for someone else: under the queue, so that the Staff menu stays.
      match: (hash: string) => (hash === 'permits-review/new' ? { fromQueue: true } : null),
      permission: 'permits.manage',
      component: PermitApplyPage,
    },
    {
      match: (hash: string) => {
        const [path, qs] = hash.split('?');
        if (path !== 'permits-apply' && path !== 'permit-apply') return null;
        const p = new URLSearchParams(qs || '');
        return {
          initialTypeId: p.get('type') ? Number(p.get('type')) : null,
          initialUseId: p.get('use') ? Number(p.get('use')) : null,
        };
      },
      permission: ['permits.submit', 'permits.manage'],
      component: PermitApplyPage,
    },
    {
      match: (hash: string) => {
        if (hash === 'my-permits') return {};
        const m = hash.match(/^my-permits\/(\d+)(?:\/[a-z]+)?$/);
        return m ? { initialId: Number(m[1]) } : null;
      },
      permission: ['permits.submit', 'permits.manage'],
      component: MyPermitsPage,
    },
    {
      match: (hash: string) => {
        if (hash === 'permits-review') return {};
        const m = hash.match(/^permits-review\/(\d+)(?:\/[a-z]+)?$/);
        return m ? { initialId: Number(m[1]) } : null;
      },
      permission: 'permits.manage',
      component: PermitsReviewPage,
    },
    {
      match: (hash: string) => (hash === 'permits-reports' ? {} : null),
      permission: 'permits.manage',
      component: PermitsReportsPage,
    },
    {
      match: (hash: string) => {
        if (hash === 'field-inspector') return {};
        const m = hash.match(/^field-inspector\/([a-z]+)(?:\/(\d+))?$/);
        return m ? { initialTab: m[1], initialInspectionId: m[2] ? Number(m[2]) : null } : null;
      },
      permission: 'permits.manage',
      component: FieldInspectorPage,
    },
    {
      match: (hash: string) => {
        const [path, qs] = hash.split('?');
        if (path !== 'properties') return null;
        const p = new URLSearchParams(qs || '');
        return { initialParcel: p.get('parcel') || '', initialAddress: p.get('address') || '' };
      },
      permission: 'permits.manage',
      component: PropertyProfilePage,
    },
    {
      match: (hash: string) => {
        if (hash === 'preferences-permits' || hash === 'permits-catalog-admin') return {};
        const m = hash.match(/^(?:preferences-permits|permits-catalog-admin)\/([^/?#]+)$/);
        return m ? { initialTab: m[1] } : null;
      },
      permission: 'permits.manage',
      component: PermitCatalogAdminPage,
    },
  ],
};

export default permitsModule;
