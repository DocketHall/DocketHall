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

const FormsManagePage = lazy(() => import('./FormsManagePage.jsx'));

const formsModule = {
  id: 'forms',
  prefNavItems: [],
  routes: [
    {
      match: (hash) => {
        if (hash === 'forms-manage') return {};
        const sub = hash.match(/^forms-manage\/(\d+)\/(submissions)$/);
        if (sub) return { initialTab: 'list', initialFormId: Number(sub[1]), initialView: sub[2] };
        const idm = hash.match(/^forms-manage\/(\d+)$/);
        if (idm) return { initialTab: 'create', initialFormId: Number(idm[1]) };
        const m = hash.match(/^forms-manage\/([^/?#]+)$/);
        return m ? { initialTab: m[1] } : null;
      },
      permission: 'forms.manage',
      component: FormsManagePage,
    },
  ],
};

export default formsModule;
