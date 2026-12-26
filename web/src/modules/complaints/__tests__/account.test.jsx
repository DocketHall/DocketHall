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
import account from '../account.jsx';

describe('what 311 & Code Enforcement adds to My Account', () => {
  it('calls its count code complaints, as 311 requests are not counted there', () => {
    const [tile] = account.tiles({ counts: { open_complaints: 1, total_complaints: 2 } });
    expect(tile).toMatchObject({ label: 'Open Code Complaints', value: 1, detail: '2 total', to: 'my-complaints' });
    expect(account.manages).toBe('code complaints');
  });
});
