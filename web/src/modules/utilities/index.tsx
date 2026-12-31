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

import UtilityBillingWorkspace from './UtilityBillingWorkspace.jsx';

const utilitiesModule = {
  id: 'utilities',
  // The page opens on this tab when the address names none.
  advancedSections: ['utilities-manage/delinquency', 'utilities-manage/rates'],
  prefNavItems: [],
  routes: [
    { path: 'utilities-manage/:tab?', permission: 'utilities.manage', component: UtilityBillingWorkspace, section: 'utilities-manage/batch' },
  ],
};

export default utilitiesModule;
