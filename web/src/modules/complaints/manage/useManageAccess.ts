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

import { useMemo } from 'react';
import { hasPermission } from '../../../core/api.js';
import { useFeature } from '../../../core/features.js';
import type { UserPayload } from '../../../core/types.js';

/** What this person may do with complaints and work orders, and the tabs that leaves. */
export function useManageAccess(me: UserPayload | null | undefined) {
  const workOrdersOn = useFeature('complaints', 'work_orders');
  const managesCases = hasPermission(me, 'complaints.manage');
  const managesOrders = hasPermission(me, 'complaints.work_orders');
  const makesOrders = managesOrders && workOrdersOn;
  const tabs = useMemo(() => [
    ...(managesCases ? ['queue', 'reinspection', 'intake'] : []),
    ...(makesOrders ? ['work_orders'] : []),
    ...(managesOrders ? ['assets'] : []),
  ], [managesCases, managesOrders, makesOrders]);
  return {
    canViewPrivate: hasPermission(me, 'complaints.view_private'),
    canDelete: hasPermission(me, 'complaints.delete'),
    managesCases,
    makesOrders,
    tabs,
    firstTab: tabs[0] || '',
  };
}
