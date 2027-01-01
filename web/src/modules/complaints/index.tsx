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

import { lazy } from 'react';

const ComplaintsFilePage = lazy(() => import('./ComplaintsFilePage.jsx'));
const MyComplaintsPage = lazy(() => import('./MyComplaintsPage.jsx'));
const ComplaintLogPage = lazy(() => import('./ComplaintLogPage.jsx'));
const ComplaintsManagePage = lazy(() => import('./ComplaintsManagePage.jsx'));
const ComplaintPrefsPage = lazy(() => import('./ComplaintPrefsPage.jsx'));

const complaintsModule = {
  id: 'complaints',
  advancedSections: ['complaints-manage/assets', 'preferences-complaints'],
  featurePages: [[/^complaints-manage\/work_orders$/, 'work_orders']],
  prefNavItems: [
    { section: 'preferences-complaints', label: '311 & Code Preferences', permission: 'complaints.settings' },
  ],
  routes: [
    { path: 'preferences-complaints', permission: 'complaints.settings', component: ComplaintPrefsPage },
    { path: 'complaints-file', permission: 'complaints.submit', component: ComplaintsFilePage },
    { path: 'my-complaints/:id?', permission: 'complaints.submit', component: MyComplaintsPage },
    { path: 'complaints-log/:id?', permission: 'complaints.log', component: ComplaintLogPage },
    { path: ['complaints-manage/work_orders', 'complaints-manage/assets'], permission: 'complaints.work_orders', component: ComplaintsManagePage },
    {
      path: ['complaints-manage/:id?', 'complaints-manage/queue', 'complaints-manage/reinspection', 'complaints-manage/intake'],
      permission: 'complaints.manage',
      component: ComplaintsManagePage,
    },
  ],
};

export default complaintsModule;
