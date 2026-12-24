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

import { cleanup } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { periodPayload } from '../SpotPeriodsPanel.jsx';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); sessionStorage.clear(); });

describe('periodPayload', () => {
  it('turns dollars into cents and gives new questions unique keys', () => {
    const body = periodPayload({
      name: 'Show', price: '12.50', hold_minutes: '5', map_ids: [1],
      fields: [
        { key: '', label: 'Boat color', type: 'text', options: '', required: true },
        { key: '', label: 'Boat color', type: 'select', options: 'Red, Blue ,', required: false },
      ],
    });
    expect(body.price_cents).toBe(1250);
    expect(body.fields.map((f) => f.key)).toEqual(['boat_color', 'boat_color_2']);
    expect(body.fields[1].options).toEqual(['Red', 'Blue']);
  });

  it('sends when sales close, or a blank for a season that sells until it ends', () => {
    const form = { name: 'Show', price: '12.50', hold_minutes: '5', map_ids: [1], fields: [] };
    expect(periodPayload({ ...form, sales_close_at: '2031-06-30T17:00' }).sales_close_at).toBe('2031-06-30T17:00');
    expect(periodPayload(form).sales_close_at).toBe('');
  });
});
