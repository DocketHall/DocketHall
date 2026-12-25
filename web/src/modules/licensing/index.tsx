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

const ContractorsManagePage = React.lazy(() => import('../permits/ContractorsManagePage.jsx'));
const ComplianceProgramsPage = React.lazy(() => import('../permits/ComplianceProgramsPage.jsx'));
const RenewalsPage = React.lazy(() => import('../permits/RenewalsPage.jsx'));

const licensingModule = {
  id: 'licensing',
  advancedSections: ['compliance-programs', 'renewals'],
  featurePages: [
    [/^contractors(\/|$)/, 'contractors'],
    [/^my-account\/contractor$/, 'contractors'],
    [/^compliance-programs(\/|$)/, 'compliance_programs'],
  ],
  prefNavItems: [],
  routes: [
    {
      match: (hash: string) => {
        if (hash === 'contractors') return {};
        const m = hash.match(/^contractors\/([^/?#]+)$/);
        return m ? { initialTab: m[1] } : null;
      },
      permission: 'licensing.manage',
      component: ContractorsManagePage,
    },
    {
      match: (hash: string) => {
        if (hash === 'compliance-programs') return {};
        const m = hash.match(/^compliance-programs\/([^/?#]+)$/);
        return m ? { initialTab: m[1] } : null;
      },
      permission: 'licensing.manage',
      component: ComplianceProgramsPage,
    },
    {
      match: (hash: string) => (hash === 'renewals' ? {} : null),
      permission: 'licensing.manage',
      component: RenewalsPage,
    },
  ],
};

export default licensingModule;
