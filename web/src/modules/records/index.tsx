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

const RecordsPage = lazy(() => import('./RecordsPage.jsx'));

const recordsModule = {
  id: 'records',
  featurePages: [[/^records-repo\/foia$/, 'foia_requests']],
  prefNavItems: [],
  routes: [
    {
      match: (hash: string) => {
        if (hash === 'records-repo') return {};
        const num = hash.match(/^records-repo\/(\d+)$/);
        if (num) return { initialId: Number(num[1]) };
        const m = hash.match(/^records-repo\/([a-z_]+)$/);
        return m ? { initialTab: m[1] } : null;
      },
      permission: 'records.view',
      component: RecordsPage,
    },
  ],
};

export default recordsModule;
