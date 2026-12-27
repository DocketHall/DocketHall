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

import { vi } from 'vitest';
import { CONTACT_NEEDED } from '../core/contactLimits.js';

/** The next form sent is refused as `require_contact` in api/app/field_errors.py does. */
export function refuseWithoutContact(emailField, phoneField) {
  const answer = globalThis.fetch;
  let refused = false;
  vi.stubGlobal('fetch', vi.fn((url, init) => {
    if (refused || (init?.method || 'GET') === 'GET') return answer(url, init);
    refused = true;
    const detail = [{ loc: ['body', emailField], msg: CONTACT_NEEDED, type: 'value_error' }, { loc: ['body', phoneField], msg: '', type: 'value_error' }];
    return Promise.resolve(new Response(JSON.stringify({ detail }), { status: 400, headers: { 'Content-Type': 'application/json' } }));
  }));
}
