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

import { describe, expect, it } from 'vitest';
import { CORE_ROUTES } from '../shell/coreRoutes.js';
import { resolveRoute } from '../shell/resolveRoute.js';

const open = (...permissions) => resolveRoute('license-fees', CORE_ROUTES, { id: 1, role: 'non_admin_staff', permissions });

describe('License & Other Fees', () => {
  it.each(['licensing.manage', 'billing.manage'])('opens with %s', (permission) => {
    expect(open(permission).activeSection).toBe('license-fees');
  });

  it('does not open for staff who only manage city settings', () => {
    expect(open('settings.manage')).toBeNull();
  });
});
